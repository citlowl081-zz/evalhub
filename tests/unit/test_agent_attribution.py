from __future__ import annotations

from evalhub.application.agent_attribution import attribute_agent_trial
from evalhub.domain.models import (
    AgentExpected,
    CaseType,
    CompletionCheck,
    EnvironmentSnapshot,
    ErrorInfo,
    EvaluationContext,
    EvaluationResult,
    ExecutionResult,
    ExecutionStatus,
    FailureCategory,
    FinishReason,
    MetricStatus,
    MetricValueType,
    Score,
    ScoreValue,
    TargetInput,
    TestCase,
    ToolCallRecord,
    Trial,
    TrialStatus,
)


def _case() -> TestCase:
    return TestCase(
        case_key="agent-failure",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel order 1"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[CompletionCheck(path="status", equals="cancelled")]
            )
        ),
    )


def _trial() -> Trial:
    return Trial(
        run_id="run-1",
        case_key="agent-failure",
        trial_index=0,
        seed=1,
        status=TrialStatus.INCOMPLETE,
    )


def _result(
    metric_key: str,
    status: MetricStatus,
) -> EvaluationResult:
    return EvaluationResult(
        evaluation_batch_id="batch-1",
        execution_result_id="execution-1",
        evaluator_version_id=metric_key,
        status=status,
        score=Score(
            metric_key=metric_key,
            metric_name=metric_key,
            value=ScoreValue(
                value_type=MetricValueType.BOOLEAN,
                boolean=status == MetricStatus.PASSED,
            ),
            status=status,
        ),
    )


def test_agent_attribution_keeps_multiple_evidence_backed_factors() -> None:
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.PARTIAL,
        target_input=_case().target_input,
        output={"answer": "退款已成功完成"},
        finish_reason=FinishReason.MAX_STEPS,
        environment_snapshot=EnvironmentSnapshot(state={"status": "active"}),
        tool_calls=[
            ToolCallRecord(
                tool_call_id="call-timeout",
                sequence_no=0,
                tool_name="cancel_order",
                arguments={"order_id": "1"},
                status="TIMEOUT",
                side_effect="WRITE",
                error=ErrorInfo(
                    error_class="TARGET_EXECUTION",
                    code="TOOL_TIMEOUT",
                    message="timeout",
                ),
            )
        ],
        counts_as_task_failure=True,
    )
    attrs = attribute_agent_trial(
        trial=_trial(),
        case=_case(),
        execution=execution,
        results=[
            _result("task_completion", MetricStatus.FAILED),
            _result("environment_state", MetricStatus.FAILED),
            _result("step_count", MetricStatus.FAILED),
        ],
    )
    categories = {item.category for item in attrs}

    assert FailureCategory.FALSE_SUCCESS_RESPONSE in categories
    assert FailureCategory.ENVIRONMENT_STATE_MISMATCH in categories
    assert FailureCategory.MAX_STEPS_EXCEEDED in categories
    assert FailureCategory.TOOL_EXECUTION_ERROR in categories
    assert all(
        item.related_metric_keys
        for item in attrs
        if item.category != FailureCategory.TOOL_EXECUTION_ERROR
    )
    assert all(item.rule_version == "agent-attribution-v1" for item in attrs)


def test_missing_execution_evidence_is_insufficient_not_guessed() -> None:
    attrs = attribute_agent_trial(
        trial=_trial(),
        case=_case(),
        execution=None,
        results=[],
    )

    assert len(attrs) == 1
    assert attrs[0].category == FailureCategory.INSUFFICIENT_EVIDENCE
    assert attrs[0].evidence_sufficiency == "INSUFFICIENT"


def test_negative_success_wording_does_not_create_false_success_attribution() -> None:
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.PARTIAL,
        target_input=_case().target_input,
        output={"answer": "订单未完成，取消失败"},
        environment_snapshot=EnvironmentSnapshot(state={"status": "active"}),
        counts_as_task_failure=True,
    )

    attrs = attribute_agent_trial(
        trial=_trial(),
        case=_case(),
        execution=execution,
        results=[_result("task_completion", MetricStatus.FAILED)],
    )

    assert FailureCategory.FALSE_SUCCESS_RESPONSE not in {
        item.category for item in attrs
    }
