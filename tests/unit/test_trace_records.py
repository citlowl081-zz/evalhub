from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from evalhub.aggregators.default import DefaultAggregator
from evalhub.application.agent_stability import build_stability_from_records
from evalhub.application.trace_records import (
    group_trace_records,
    matches_trace_query,
    trace_record_detail,
    trace_record_summary,
)
from evalhub.domain.models import (
    ChatMessage,
    EvaluationRun,
    ExecutionResult,
    ExecutionStatus,
    LLMCallRecord,
    MetricStatus,
    RetrievalItem,
    RetrievalObservation,
    RunSummary,
    Span,
    TargetInput,
    ToolCallRecord,
    Trace,
    Trial,
    TrialStatus,
    Usage,
)
from evalhub.evaluators.common import LatencyEvaluator, TokenUsageEvaluator, ToolCallCountEvaluator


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


@pytest.mark.parametrize("mixed", [False, True])
def test_telemetry_only_counts_observed_values(mixed: bool) -> None:
    rows = [_execution(), _execution(tool_calls_collected=False)]
    if mixed:
        rows.extend(
            [
                _execution(tool_calls_collected=True, usage=Usage(input_tokens=0, latency_ms=0)),
                _execution(
                    tool_calls_collected=True,
                    tool_calls=[
                        ToolCallRecord(sequence_no=i, tool_name="lookup") for i in range(2)
                    ],
                    usage=Usage(output_tokens=5, latency_ms=20),
                ),
            ]
        )
    rows = [
        ExecutionResult.model_validate(
            {**row.model_dump(), "contentSha256": "", "status": "TARGET_FAILED"}
        )
        for row in rows
    ]
    rows = [ExecutionResult.model_validate_json(row.model_dump_json()) for row in rows]
    trials = [
        Trial(
            run_id="r",
            case_key="c",
            seed=i,
            trial_index=i,
            status=TrialStatus.TARGET_FAILED,
            execution_result_id=row.id,
        )
        for i, row in enumerate(rows)
    ]
    records = dict(trials=trials, executions=rows, batches=[], results=[])
    report = build_stability_from_records(**records, k=2)
    case = report.cases[0]
    assert report.valid_trials == len(rows)
    assert case.pass_at_k == case.pass_hat_k == 0
    assert case.tool_call_count_distribution == ({"0": 1, "2": 1} if mixed else {})
    assert case.input_token_distribution == ({"0": 1} if mixed else {})
    assert case.output_token_distribution == ({"5": 1} if mixed else {})
    assert case.latency_ms_distribution == ({"0": 1, "20": 1} if mixed else {})
    summary = DefaultAggregator().aggregate(run=EvaluationRun.model_construct(id="r"), **records)
    assert summary.total_input_tokens == (0 if mixed else None)
    assert summary.total_output_tokens == (5 if mixed else None)
    assert summary.average_target_latency_ms == (10 if mixed else None)
    assert summary.p95_target_latency_ms == (20 if mixed else None)
    summary.stability = report
    legacy = summary.model_dump(mode="json")
    legacy.pop("telemetryVersion")
    legacy["totalInputTokens"] = 0
    old = RunSummary.from_storage(legacy)
    assert old.total_input_tokens is None
    assert old.stability.cases[0].tool_call_count_distribution == ({"2": 1} if mixed else {})
    assert RunSummary.from_storage(summary.model_dump(mode="json")) == summary


def test_trace_partial_llm_fallback_is_consistent_with_agent_view() -> None:
    from evalhub.application.agent_observability import build_agent_trace_view

    row = _execution(usage=Usage(input_tokens=0), llm_calls=[
        LLMCallRecord(sequence_no=0, model_id="test", usage=Usage(input_tokens=5, output_tokens=7)),
        LLMCallRecord(sequence_no=1, model_id="test"),
    ])
    trace = trace_record_summary(row.trace, row, "r", "c", 0)
    agent = build_agent_trace_view(row, [])["usage"]
    assert trace["inputTokens"] == agent["inputTokens"] == 0
    assert trace["outputTokens"] == agent["outputTokens"] == 7


def test_trace_preserves_partial_zero_usage() -> None:
    row = _execution(usage=Usage(input_tokens=0, latency_ms=0))
    summary = trace_record_summary(row.trace, row, "r", "c", 0)
    assert summary["inputTokens"] == summary["latencyMs"] == 0
    assert summary["outputTokens"] is None


@pytest.mark.asyncio
async def test_missing_metrics_are_not_real_zeros() -> None:
    zero = _execution(
        usage=Usage(input_tokens=0, output_tokens=0, latency_ms=0), tool_calls_collected=True
    )
    for metric in (LatencyEvaluator(10), TokenUsageEvaluator(10), ToolCallCountEvaluator(1)):
        missing = await metric.evaluate(None, _execution(usage=Usage(input_tokens=2)), None)
        assert missing.status == MetricStatus.DATA_MISSING
        assert (await metric.evaluate(None, zero, None)).status == MetricStatus.PASSED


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
    assert detail["retrieval"] is None


def test_detail_exposes_target_input_output_retrieval_and_messages() -> None:
    execution = _execution(
        target_input=TargetInput(
            query="查询保温杯编码",
            options={"topK": 3, "collection": "default"},
        ),
        output={"answer": "9617.00.19", "citations": [{"chunkId": "chunk-1"}]},
        messages=[ChatMessage(role="assistant", content="9617.00.19")],
        retrieval=RetrievalObservation(
            top_k=3,
            items=[
                RetrievalItem(
                    item_id="chunk-1",
                    document_id="doc-1",
                    document_version="sha256:abc",
                    chunk_id="chunk-1",
                    content="保温杯应归入 9617.00.19",
                    rank=1,
                    score=0.91,
                    metadata={"source": "tariff.md"},
                )
            ],
            initial_items=[],
            fused_items=[],
            reranked_items=[],
            final_context_items=[],
            actual_generation_contexts=[],
        ),
    )

    detail = trace_record_detail(execution.trace, execution, "run-1", "case-1", 0)

    assert detail["input"] == {
        "query": "查询保温杯编码",
        "options": {"topK": 3, "collection": "default"},
    }
    assert detail["output"]["answer"] == "9617.00.19"
    assert detail["messages"][0]["content"] == "9617.00.19"
    assert detail["retrieval"]["items"][0]["chunkId"] == "chunk-1"
    assert detail["retrieval"]["items"][0]["content"] == "保温杯应归入 9617.00.19"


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
