from __future__ import annotations

from datetime import UTC, datetime, timedelta

from evalhub.application.trace_records import (
    group_trace_records,
    matches_trace_query,
    trace_record_detail,
    trace_record_summary,
)
from evalhub.domain.models import (
    ChatMessage,
    ExecutionResult,
    ExecutionStatus,
    LLMCallRecord,
    Span,
    TargetInput,
    ToolCallRecord,
    Trace,
    Usage,
)


def _execution(**updates: object) -> ExecutionResult:
    payload = {
        "attempt_id": "attempt-1",
        "status": ExecutionStatus.SUCCEEDED,
        "target_input": TargetInput(query="查询保温杯编码"),
        "output": {"answer": "9617.00.19"},
        "trace": Trace(trace_id="trace-1", spans=[]),
    }
    payload.update(updates)
    return ExecutionResult(**payload)


def test_summary_uses_root_span_and_keeps_missing_tokens_empty() -> None:
    started = datetime(2026, 12, 14, tzinfo=UTC)
    execution = _execution(
        execution_duration_ms=None,
        trace=Trace(
            trace_id="trace-1",
            external_trace_id="ext-1",
            spans=[
                Span(
                    span_id="child",
                    parent_span_id="root",
                    span_type="TOOL",
                    name="lookup",
                    started_at=started + timedelta(milliseconds=20),
                    ended_at=started + timedelta(milliseconds=80),
                ),
                Span(
                    span_id="root",
                    span_type="AGENT",
                    name="可比分析",
                    started_at=started,
                    ended_at=started + timedelta(milliseconds=80),
                ),
            ],
        ),
    )

    summary = trace_record_summary(execution.trace, execution, "run-1", "case-1", 0)

    assert summary["name"] == "可比分析"
    assert summary["latencyMs"] == 80
    assert summary["inputPreview"] == "查询保温杯编码"
    assert summary["outputPreview"] == "9617.00.19"
    assert summary["observationCount"] == 2
    assert summary["observationCounts"] == {"AGENT": 1, "TOOL": 1}
    assert summary["inputTokens"] is None
    assert summary["outputTokens"] is None
    assert summary["cost"] is None
    assert matches_trace_query(summary, "保温杯")
    assert not matches_trace_query(summary, "不存在")
    assert matches_trace_query({**summary, "pipelineCode": "PL-0007"}, "pl-0007")


def test_detail_attaches_tool_io_and_redacts_secrets() -> None:
    started = datetime(2026, 12, 14, tzinfo=UTC)
    execution = _execution(
        trace=Trace(
            trace_id="trace-1",
            spans=[
                Span(
                    span_id="tool-span",
                    span_type="TOOL",
                    name="lookup",
                    started_at=started,
                    ended_at=started + timedelta(milliseconds=30),
                    attributes={"toolCallId": "call-1", "input": "raw", "api_key": "secret"},
                )
            ],
        ),
        tool_calls=[
            ToolCallRecord(
                tool_call_id="call-1",
                sequence_no=0,
                tool_name="lookup",
                arguments={"password": "hidden", "goodsName": "保温杯"},
                result={"hsCode": "9617.00.19"},
            )
        ],
        llm_calls=[
            LLMCallRecord(
                sequence_no=0,
                model_id="model",
                span_id="missing",
                messages=[ChatMessage(role="user", content="hello")],
                response_text="world",
                usage=Usage(input_tokens=3, output_tokens=4),
            )
        ],
    )

    detail = trace_record_detail(execution.trace, execution, "run-1", "case-1", 0)
    observation = detail["observations"][0]

    assert observation["input"] == "raw"
    assert observation["output"] == {"hsCode": "9617.00.19"}
    assert observation["metadata"]["api_key"] == "<redacted>"
    assert observation["durationMs"] == 30
    assert detail["inputTokens"] == 3
    assert detail["outputTokens"] == 4
    assert detail["cost"] is None


def test_grouping_folds_traces_into_one_row_per_run() -> None:
    def item(run_id: str, at: str, status: str, latency: int | None, trial: int = 0) -> dict:
        return {
            "id": f"{run_id}-{trial}-{at}",
            "runId": run_id,
            "timestamp": at,
            "status": status,
            "latencyMs": latency,
            "trialIndex": trial,
            "pipelineCode": f"PL-{run_id}",
            "observationCounts": {"TOOL": 2},
            "legacy": False,
        }

    rows = group_trace_records(
        [
            item("b", "2", "OK", 100, trial=1),
            item("b", "1", "ERROR", None, trial=0),
            item("a", "0", "OK", 50),
        ],
        lambda run_id: {"runName": f"run {run_id}"},
    )

    assert [row["runId"] for row in rows] == ["b", "a"]
    first = rows[0]
    assert first["runName"] == "run b"
    assert first["pipelineCode"] == "PL-b"
    assert first["defaultTraceId"] == "b-0-1"
    assert [item["id"] for item in first["traces"]] == ["b-0-1", "b-1-2"]
    assert first["traceCount"] == 2
    assert first["failedCount"] == 1
    assert first["avgLatencyMs"] == 100
    assert first["timestamp"] == "2"
    assert first["observationCounts"] == {"TOOL": 4}
