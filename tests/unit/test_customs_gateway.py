from __future__ import annotations

import json

import httpx
import pytest

from evalhub.adapters.customs import (
    CustomsGatewayAdapter,
    parse_customs_sse,
    question_text,
)
from evalhub.adapters.http import EndpointPolicy
from evalhub.domain.models import ExecutionStatus, TargetInput, TargetVersion
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


class _Resolver:
    def resolve(self, secret_ref: str) -> str:
        if secret_ref == "env://CUSTOMS_USERNAME":
            return "demo-user"
        if secret_ref == "env://CUSTOMS_PASSWORD":
            return "demo-secret"
        raise KeyError(secret_ref)


def test_stream_keeps_the_answer_and_a_tool_step() -> None:
    body = "\n".join(
        [
            "event: agent_log",
            "data: "
            + json.dumps(
                {
                    "id": "log-1",
                    "content": "写入企业名称",
                    "log_type": "tool",
                    "category": "collection",
                    "detail": {"field": "企业名称", "status": "success", "password": "hidden"},
                },
                ensure_ascii=False,
            ),
            "",
            "event: assistant_message",
            'data: {"message_id":"m1","delta":"暂时"}',
            "",
            "event: assistant_message",
            'data: {"message_id":"m1","full_text":"最终结论"}',
            "",
            "event: final",
            'data: {"case_id":"88","status":"done"}',
            "",
        ]
    )

    from evalhub.adapters.customs import observation_from_turn

    observation = observation_from_turn(parse_customs_sse(body), case_id="7")

    assert observation.status == ExecutionStatus.SUCCEEDED
    assert observation.output == {
        "answer": "最终结论",
        "caseId": "88",
        "source": "customs-run",
        "caseStatus": "done",
    }
    assert observation.trace is not None
    assert observation.trace.external_trace_id == "88"
    assert observation.trace_collected is True
    assert observation.tool_calls[0].tool_name == "企业名称"
    assert "password" not in observation.tool_calls[0].arguments
    assert observation.agent_steps[0].step_type == "TOOL"
    assert observation.agent_steps[-1].step_type == "FINAL"


def test_trace_pairs_tool_logs_and_nests_them_under_their_stage() -> None:
    def frame(name: str, data: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n"

    body = "\n".join(
        [
            frame(
                "stage_start",
                {
                    "stage_id": "s1",
                    "title": "可比公司筛选",
                    "skills": ["筛选"],
                    "detail": {"rows": [1, 2]},
                },
            ),
            frame(
                "agent_log",
                {
                    "id": "a",
                    "content": "准备调用 orbis",
                    "log_type": "tool",
                    "detail": {
                        "tool": "orbis",
                        "field": "公司",
                        "phase": "before_processing",
                        "stage_id": "s1",
                    },
                },
            ),
            frame(
                "agent_log",
                {
                    "id": "b",
                    "content": "orbis 返回 3 家",
                    "log_type": "tool",
                    "detail": {
                        "tool": "orbis",
                        "field": "公司",
                        "phase": "after_processing",
                        "status": "success",
                        "stage_id": "s1",
                    },
                },
            ),
            frame(
                "stage_done", {"stage_id": "s1", "summary": "保留 3 家", "invoked_tools": ["orbis"]}
            ),
            frame("assistant_message", {"message_id": "m", "full_text": "结论"}),
            frame("final", {"case_id": "5", "report_markdown": "# 报告"}),
        ]
    )
    from evalhub.adapters.customs import observation_from_turn

    observation = observation_from_turn(parse_customs_sse(body), case_id="5", question="问题")

    assert len(observation.tool_calls) == 1
    call = observation.tool_calls[0]
    assert call.arguments == {"field": "公司"}
    assert call.result == {"status": "success", "message": "orbis 返回 3 家"}
    assert observation.trace is not None
    spans = {span.name: span for span in observation.trace.spans}
    stage = spans["可比公司筛选"]
    assert spans["orbis"].parent_span_id == stage.span_id
    assert stage.attributes["observationType"] == "CHAIN"
    assert spans["orbis"].attributes["observationType"] == "TOOL"
    assert spans["最终回复"].attributes["observationType"] == "EVENT"
    assert stage.attributes["input"] == {
        "上游": "问题",
        "计划 Skill": ["筛选"],
        "参数": {"rows": [1, 2]},
    }
    assert stage.attributes["output"]["结论"] == "保留 3 家"
    assert spans["海关会话 5"].attributes["input"] == "问题"
    assert all(span.ended_at is not None for span in observation.trace.spans)
    assert observation.output is not None and observation.output["report"] == "# 报告"


def test_planned_skills_are_not_counted_as_successful_calls() -> None:
    def frame(name: str, data: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n"

    def skill(name: str) -> str:
        return frame(
            "agent_log",
            {"content": f"→ 调用 Skill: {name}", "log_type": "tool", "category": "analysis"},
        )

    body = "\n".join(
        [
            frame(
                "stage_start",
                {"stage_id": "profile", "title": "企业画像", "skills": ["a", "b", "c", "d"]},
            ),
            skill("附件预处理"),
            skill("文档解析"),
            skill("外网检索"),
            skill("企业画像生成"),
            frame(
                "stage_done",
                {"stage_id": "profile", "title": "企业画像", "summary": "已生成画像"},
            ),
            frame(
                "stage_start",
                {"stage_id": "draft", "title": "报告草稿", "skills": ["report"]},
            ),
            skill("报告生成"),
            frame(
                "stage_done",
                {"stage_id": "draft", "title": "报告草稿", "summary": "报告草稿已生成"},
            ),
            frame(
                "stage_start",
                {"stage_id": "polish", "title": "报告润色", "skills": ["report"]},
            ),
            skill("报告生成"),
            frame(
                "stage_done",
                {"stage_id": "polish", "title": "报告润色", "summary": "报告生成完成"},
            ),
            frame("assistant_message", {"message_id": "m", "full_text": "结论"}),
            frame("final", {"case_id": "15", "report_markdown": "# 报告"}),
        ]
    )
    from evalhub.adapters.customs import observation_from_turn

    turn = parse_customs_sse(body)
    report = {"report_filename": "报告.md", "report_length": 100}
    turn.snapshot = {"draft": report, "polish": {"report_length": report["report_length"]}}
    observation = observation_from_turn(turn, case_id="15")

    assert [call.tool_name for call in observation.tool_calls] == ["报告生成"]
    assert observation.tool_calls[0].status == "OK"
    assert observation.tool_calls[0].result == {"source": "stage", "conclusion": "报告草稿已生成"}
    assert observation.trace is not None
    names = [span.name for span in observation.trace.spans]
    assert names.count("计划调用 附件预处理") == 1
    assert "沿用 报告生成" in names
    assert "报告生成" in names


def test_a_rewritten_report_counts_as_another_call() -> None:
    def frame(name: str, data: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n"

    def stage(stage_id: str, title: str) -> list[str]:
        return [
            frame("stage_start", {"stage_id": stage_id, "title": title, "skills": ["report"]}),
            frame(
                "agent_log",
                {"content": "→ 调用 Skill: 报告生成", "log_type": "tool", "category": "analysis"},
            ),
            frame("stage_done", {"stage_id": stage_id, "title": title, "summary": title}),
        ]

    body = "\n".join(
        [
            *stage("draft", "报告草稿"),
            *stage("polish", "报告润色"),
            frame("assistant_message", {"message_id": "m", "full_text": "结论"}),
            frame("final", {"case_id": "16"}),
        ]
    )
    from evalhub.adapters.customs import observation_from_turn

    turn = parse_customs_sse(body)
    turn.snapshot = {
        "draft": {"report_filename": "草稿.md", "report_length": 10},
        "polish": {"report_filename": "定稿.md", "report_length": 12},
    }
    observation = observation_from_turn(turn, case_id="16")

    assert [call.tool_name for call in observation.tool_calls] == ["报告生成", "报告生成"]
    conclusions = [call.result["conclusion"] for call in observation.tool_calls if call.result]
    assert conclusions == ["报告草稿", "报告润色"]


def test_error_without_an_answer_is_a_target_failure() -> None:
    body = 'event: error\ndata: {"message":"会话失败"}\n\n'
    observation_turn = parse_customs_sse(body)
    from evalhub.adapters.customs import observation_from_turn

    observation = observation_from_turn(observation_turn, case_id="3")

    assert observation.status == ExecutionStatus.TARGET_FAILED
    assert observation.error is not None
    assert observation.error.code == "CUSTOMS_AGENT_ERROR"
    assert observation.trace_collected is True


def test_stored_history_skips_the_welcome_and_keeps_logs() -> None:
    from evalhub.adapters.customs import first_question, turn_from_messages

    messages = [
        {"id": 1, "role": "assistant", "event_type": "text", "content": "欢迎使用"},
        {"id": 2, "role": "user", "event_type": "text", "content": "分析这家企业"},
        {
            "id": 3,
            "role": "tool",
            "event_type": "agent_log",
            "content": "查询可比公司",
            "meta": {"log_type": "tool", "category": "analysis", "detail": {"tool": "orbis"}},
            "created_at": "2026-12-14T08:00:00Z",
        },
        {"id": 4, "role": "assistant", "event_type": "text", "content": "分析结论"},
    ]

    turn = turn_from_messages(messages, case_id="42")

    assert first_question(messages) == "分析这家企业"
    assert turn.answer == "分析结论"
    assert turn.logs[0]["log_type"] == "tool"
    assert turn.logs[0]["detail"] == {"tool": "orbis"}


def test_the_same_case_can_be_traced_twice() -> None:
    from evalhub.adapters.customs import observation_from_turn, turn_from_messages

    messages = [
        {"id": 2, "role": "user", "event_type": "text", "content": "分析这家企业"},
        {
            "id": 3,
            "role": "tool",
            "event_type": "agent_log",
            "content": "查询可比公司",
            "meta": {"log_type": "tool", "category": "analysis", "detail": {}},
        },
        {"id": 4, "role": "assistant", "event_type": "text", "content": "分析结论"},
    ]

    first = observation_from_turn(turn_from_messages(messages, case_id="42"), case_id="42")
    second = observation_from_turn(turn_from_messages(messages, case_id="42"), case_id="42")

    assert first.trace is not None and second.trace is not None
    first_ids = {span.span_id for span in first.trace.spans}
    second_ids = {span.span_id for span in second.trace.spans}
    assert first_ids.isdisjoint(second_ids)
    assert any(span.attributes.get("logId") == "3" for span in first.trace.spans)


def test_question_uses_the_query_and_not_the_expected_answer() -> None:
    text = question_text(
        TargetInput(query="发给智能体的问题", options={"note": "参考答案不在这里"})
    )
    assert text == "发给智能体的问题"


@pytest.mark.asyncio
async def test_execute_logs_in_and_sends_only_the_question() -> None:
    seen: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode())
        seen.append((request.url.path, payload))
        if request.url.path.endswith("/login"):
            return httpx.Response(200, json={"token": "session-token"})
        if request.url.path.endswith("/cases"):
            return httpx.Response(200, json={"id": 15})
        stream = 'event: assistant_message\ndata: {"message_id":"m","full_text":"后台回答"}\n\n'
        return httpx.Response(200, text=stream)

    adapter = CustomsGatewayAdapter(
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"127.0.0.1"}),
            allow_private_networks=True,
        ),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="customs-gateway",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:8888",
                    "username_secret_ref": "env://CUSTOMS_USERNAME",
                    "password_secret_ref": "env://CUSTOMS_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                    "allowed_hosts": ["127.0.0.1"],
                },
            ),
            target_input=TargetInput(query="可比分析问题"),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.SUCCEEDED
    assert observation.output is not None
    assert observation.output["answer"] == "后台回答"
    assert seen[0][0].endswith("/api/auth/login")
    assert seen[2][1]["user_message"] == "可比分析问题"
    assert "expected" not in seen[2][1]
    assert "demo-secret" not in json.dumps(observation.model_dump(mode="json"), ensure_ascii=False)


@pytest.mark.asyncio
async def test_intake_cases_submit_the_form_and_start_the_analysis() -> None:
    import base64
    import hashlib

    pdf = b"%PDF-1.4 audit"
    seen: list[tuple[str, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.content))
        if request.url.path.endswith("/login"):
            return httpx.Response(200, json={"token": "session-token"})
        if request.url.path.endswith("/cases"):
            return httpx.Response(200, json={"id": 15})
        if request.url.path.endswith("/submit"):
            return httpx.Response(
                200,
                text='event: assistant_message\ndata: {"message_id":"a","full_text":"齐了"}\n\n',
            )
        if request.url.path.endswith("/messages"):
            snapshot = {"s": {"kept": 3}, "scoring": {"keep": 1}, "report_polish": {}}
            return httpx.Response(200, json={"case": {"pipeline_snapshot": snapshot}})
        if request.url.path.endswith("/scoring-board"):
            return httpx.Response(200, json={"total_count": 2, "companies": [{"name": "A"}]})
        if request.url.path.endswith("/report.pdf"):
            return httpx.Response(200, content=b"%PDF-1.7 /Type /Page /Type /Pages")
        return httpx.Response(
            200,
            text=(
                'event: stage_start\ndata: {"stage_id":"s","title":"筛选"}\n\n'
                'event: stage_done\ndata: {"stage_id":"s","summary":"完成"}\n\n'
                'event: assistant_message\ndata: {"message_id":"b","full_text":"分析完成"}\n\n'
                'event: final\ndata: {"case_id":15,"report_markdown":"# 报告"}\n\n'
            ),
        )

    adapter = CustomsGatewayAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"}), allow_private_networks=True),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    options = {
        "companyName": "示例公司",
        "productDescription": "端子",
        "registeredCountry": "中国",
        "businessTypes": ["制造（代工）"],
        "auditReport": {
            "filename": "audit.pdf",
            "contentBase64": base64.b64encode(pdf).decode(),
            "sha256": hashlib.sha256(pdf).hexdigest(),
        },
    }
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="customs-gateway",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:8888",
                    "username_secret_ref": "env://CUSTOMS_USERNAME",
                    "password_secret_ref": "env://CUSTOMS_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                },
            ),
            target_input=TargetInput(query="可比分析", options=options),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert [path for path, _ in seen][2:] == [
        "/api/agent/cases/15/submit",
        "/api/agent/cases/15/chat",
        "/api/agent/cases/15/messages",
        "/api/agent/cases/15/scoring-board",
        "/api/dashboard/cases/15/report.pdf",
    ]
    assert pdf in seen[2][1]
    assert json.loads(seen[3][1])["user_message"] == "开始分析"
    assert observation.output is not None
    assert observation.output["answer"] == "分析完成"
    assert observation.output["report"] == "# 报告"
    assert "pipeline" not in observation.output
    assert observation.environment_snapshot is not None
    state = observation.environment_snapshot.state
    assert state["report"] == "# 报告"
    assert state["pipeline"]["s"] == {"kept": 3}
    assert state["scoringBoard"]["companies"] == [{"name": "A"}]
    assert state["reportPdf"]["available"] is True
    assert state["reportPdf"]["pages"] == 1
    assert state["reportPdf"]["stored"] is False
    assert observation.environment_snapshot_collected is True
    assert observation.trace is not None
    spans = {span.name: span for span in observation.trace.spans}
    assert spans["筛选"].parent_span_id == spans["开始分析"].span_id
    assert spans["筛选"].attributes["output"]["结构化结果"] == {"kept": 3}
    for name in (
        "收集分析结果",
        "读取报告",
        "读取阶段结果",
        "读取定量精筛名单",
        "读取硬性筛选名单",
        "导出报告 PDF",
    ):
        assert name not in spans
    assert spans["提交资料"].attributes["input"]["files"][0]["bytes"] == len(pdf)


async def test_import_reads_history_and_does_not_ask_again() -> None:
    paths: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append((request.method, request.url.path))
        if request.url.path.endswith("/login"):
            return httpx.Response(200, json={"token": "session-token"})
        return httpx.Response(
            200,
            json={
                "messages": [
                    {"role": "user", "event_type": "text", "content": "页面上问的问题"},
                    {
                        "id": 9,
                        "role": "tool",
                        "event_type": "agent_log",
                        "content": "写入企业名称",
                        "meta": {"log_type": "tool", "detail": {"field": "企业名称"}},
                    },
                    {"role": "assistant", "event_type": "text", "content": "页面上的回答"},
                ]
            },
        )

    adapter = CustomsGatewayAdapter(
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"127.0.0.1"}),
            allow_private_networks=True,
        ),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="customs-gateway",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:8888",
                    "username_secret_ref": "env://CUSTOMS_USERNAME",
                    "password_secret_ref": "env://CUSTOMS_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                },
            ),
            target_input=TargetInput(query="页面上问的问题", options={"customsCaseId": 31}),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.SUCCEEDED
    assert observation.output == {
        "answer": "页面上的回答",
        "caseId": "31",
        "source": "customs-import",
    }
    assert observation.trace is not None
    assert observation.trace.external_trace_id == "31"
    assert ("GET", "/api/agent/cases/31/messages") in paths
    assert not any(path.endswith("/chat") for _, path in paths)
