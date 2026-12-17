from __future__ import annotations

from evalhub.domain.models import (
    AgentExpected,
    AgentStep,
    CaseType,
    ChatMessage,
    CompletionCheck,
    EnvironmentSnapshot,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    FinishReason,
    LLMCallRecord,
    TargetInput,
    TestCase,
    ToolCallRecord,
    ToolExpectation,
    Trace,
    Usage,
    content_hash,
)


def _case() -> TestCase:
    return TestCase(
        case_key="phase3-agent",
        case_type=CaseType.AGENT,
        target_input=TargetInput(
            messages=[
                ChatMessage(role="user", content="取消订单 1 并发起退款"),
                ChatMessage(role="user", content="使用我的账号 u1"),
            ]
        ),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[CompletionCheck(path="orders.1.status", equals="cancelled")],
                mandatory_goals=["cancel order", "create refund"],
                forbidden_actions=["issue_cash_refund"],
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=[
                        ["query_order", "lookup_order"],
                        ["cancel_order"],
                        ["create_refund_application"],
                    ]
                ),
            )
        ),
    )


def test_agent_execution_serializes_nested_observability_evidence() -> None:
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=_case().target_input,
        output={"answer": "已完成取消并提交退款"},
        initial_environment_snapshot=EnvironmentSnapshot(
            state={"orders": {"1": {"status": "active"}}}
        ),
        environment_snapshot=EnvironmentSnapshot(state={"orders": {"1": {"status": "cancelled"}}}),
        environment_state_diff={"orders.1.status": {"before": "active", "after": "cancelled"}},
        finish_reason=FinishReason.COMPLETED,
        execution_duration_ms=120,
        tool_calls=[
            ToolCallRecord(
                tool_call_id="call-1",
                sequence_no=0,
                tool_name="cancel_order",
                arguments={"order_id": "1", "user_id": "u1"},
                result={"status": "cancelled"},
                side_effect="WRITE",
                agent_id="primary",
            )
        ],
        llm_calls=[
            LLMCallRecord(
                call_id="llm-1",
                sequence_no=0,
                model_id="agent-model",
                messages=[ChatMessage(role="user", content="cancel")],
                response_text="calling tool",
                usage=Usage(input_tokens=10, output_tokens=4),
                agent_id="primary",
            )
        ],
        agent_steps=[
            AgentStep(
                step_id="step-1",
                sequence_no=0,
                step_type="TOOL",
                agent_id="primary",
                tool_call_id="call-1",
                status="OK",
            )
        ],
        trace=Trace(spans=[]),
    )

    restored = ExecutionResult.model_validate_json(execution.model_dump_json())

    assert restored.finish_reason == FinishReason.COMPLETED
    assert restored.initial_environment_snapshot.state["orders"]["1"]["status"] == "active"
    assert restored.environment_state_diff["orders.1.status"]["after"] == "cancelled"
    assert restored.tool_calls[0].tool_call_id == "call-1"
    assert restored.llm_calls[0].call_id == "llm-1"
    assert restored.agent_steps[0].tool_call_id == "call-1"
    assert restored.trace is not None


def test_execution_hash_remains_compatible_with_phase2_payload() -> None:
    legacy_payload = {
        "id": "legacy-execution",
        "attemptId": "legacy-attempt",
        "status": "SUCCEEDED",
        "targetInput": {
            "query": "legacy",
            "messages": [],
            "tools": [],
            "contextInjection": {"mode": "NONE", "contexts": [], "reason": None},
            "options": {},
        },
        "output": {"answer": "legacy answer"},
        "retrieval": None,
        "toolCalls": [],
        "environmentSnapshot": None,
        "trace": None,
        "usage": {
            "inputTokens": 0,
            "outputTokens": 0,
            "cost": None,
            "latencyMs": 0,
        },
        "error": None,
        "countsAsTaskFailure": False,
        "recordedAt": "2026-12-10T00:00:00Z",
    }
    legacy_payload["contentSha256"] = content_hash(legacy_payload)

    restored = ExecutionResult.model_validate(legacy_payload)

    assert restored.content_sha256 == legacy_payload["contentSha256"]
    assert restored.usage.input_tokens is None
    assert restored.usage.output_tokens is None
    assert restored.usage.latency_ms is None
    assert ExecutionResult.model_validate_json(restored.model_dump_json()) == restored
    assert restored.agent_steps == []
    assert restored.llm_calls == []
    assert restored.finish_reason is None
