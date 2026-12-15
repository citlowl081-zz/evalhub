from __future__ import annotations

from datetime import UTC, datetime, timedelta

from evalhub.application.agent_observability import build_agent_trace_view, sanitize_value
from evalhub.domain.models import (
    AgentStep,
    EnvironmentSnapshot,
    EvaluationResult,
    ExecutionResult,
    ExecutionStatus,
    FinishReason,
    LLMCallRecord,
    MetricStatus,
    MetricValueType,
    Score,
    ScoreValue,
    Span,
    TargetInput,
    ToolCallRecord,
    Trace,
)


def test_trace_view_builds_tree_timeline_links_and_redacts_secrets() -> None:
    started = datetime(2026, 12, 11, tzinfo=UTC)
    root = Span(
        span_id="root",
        span_type="AGENT",
        name="agent",
        started_at=started,
        ended_at=started + timedelta(milliseconds=100),
    )
    tool = Span(
        span_id="tool-span",
        parent_span_id="root",
        span_type="TOOL",
        name="cancel_order",
        started_at=started + timedelta(milliseconds=10),
        ended_at=started + timedelta(milliseconds=50),
        attributes={"authorization": "Bearer secret", "safe": "visible"},
    )
    execution = ExecutionResult(
        id="execution-1",
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="cancel"),
        output={"answer": "done"},
        finish_reason=FinishReason.COMPLETED,
        initial_environment_snapshot=EnvironmentSnapshot(state={"status": "active"}),
        environment_snapshot=EnvironmentSnapshot(state={"status": "cancelled"}),
        environment_state_diff={"status": {"before": "active", "after": "cancelled"}},
        tool_calls=[
            ToolCallRecord(
                tool_call_id="call-1",
                sequence_no=0,
                tool_name="cancel_order",
                arguments={"api_key": "secret", "order_id": "1"},
                result={"status": "cancelled"},
            )
        ],
        llm_calls=[
            LLMCallRecord(
                call_id="llm-1",
                sequence_no=0,
                model_id="model",
                span_id="root",
            )
        ],
        agent_steps=[
            AgentStep(
                sequence_no=0,
                step_type="TOOL",
                span_id="tool-span",
                tool_call_id="call-1",
            )
        ],
        trace=Trace(trace_id="trace-1", spans=[root, tool]),
    )
    result = EvaluationResult(
        evaluation_batch_id="batch-1",
        execution_result_id=execution.id,
        evaluator_version_id="task",
        status=MetricStatus.PASSED,
        score=Score(
            metric_key="task_completion",
            metric_name="task_completion",
            value=ScoreValue(value_type=MetricValueType.BOOLEAN, boolean=True),
            status=MetricStatus.PASSED,
            evidence={"spanIds": ["tool-span"], "toolCallIds": ["call-1"]},
        ),
    )

    view = build_agent_trace_view(execution, [result])

    assert view["trace"]["roots"][0]["spanId"] == "root"
    assert view["trace"]["roots"][0]["children"][0]["spanId"] == "tool-span"
    assert [item["spanId"] for item in view["trace"]["timeline"]] == [
        "root",
        "tool-span",
    ]
    assert view["toolCalls"][0]["arguments"]["api_key"] == "<redacted>"
    assert view["trace"]["roots"][0]["children"][0]["attributes"]["authorization"] == ("<redacted>")
    assert view["scores"][0]["relatedSpanIds"] == ["tool-span"]
    assert view["environment"]["diff"]["status"]["after"] == "cancelled"
    assert view["usage"]["inputTokens"] is None
    assert view["usage"]["outputTokens"] is None
    sanitized = sanitize_value(
        {
            "tokenBudget": 1000,
            "secretRef": "env://TEST_KEY",
            "clientSecret": "hidden",
            "authorizationHeader": "Bearer hidden",
            "arguments": '{"order_id":"1","password":"hidden"}',
        }
    )
    assert sanitized["tokenBudget"] == 1000
    assert sanitized["secretRef"] == "env://TEST_KEY"
    assert sanitized["clientSecret"] == "<redacted>"
    assert sanitized["authorizationHeader"] == "<redacted>"
    assert '"password":"<redacted>"' in sanitized["arguments"]
