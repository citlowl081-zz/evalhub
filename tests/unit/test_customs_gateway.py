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
    assert observation.output == {"answer": "最终结论", "caseId": "88", "source": "customs-run"}
    assert observation.trace is not None
    assert observation.trace.external_trace_id == "88"
    assert observation.trace_collected is True
    assert observation.tool_calls[0].tool_name == "企业名称"
    assert "password" not in observation.tool_calls[0].arguments
    assert observation.agent_steps[0].step_type == "TOOL"
    assert observation.agent_steps[-1].step_type == "FINAL"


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
    assert first.trace.spans[0].attributes["logId"] == "3"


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
        stream = (
            "event: assistant_message\n"
            'data: {"message_id":"m","full_text":"后台回答"}\n\n'
        )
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
