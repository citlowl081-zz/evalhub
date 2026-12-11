from __future__ import annotations

from typing import Any

from evalhub.domain.models import (
    AgentExpected,
    EnvironmentSnapshot,
    ErrorClass,
    EvaluationResult,
    ExecutionResult,
    FailureAttribution,
    FailureCategory,
    FinishReason,
    MetricStatus,
    TestCase,
    Trial,
)

_METRIC_CATEGORIES = {
    "tool_selection": FailureCategory.TOOL_SELECTION_ERROR,
    "tool_argument_correctness": FailureCategory.TOOL_ARGUMENT_ERROR,
    "critical_rule_compliance": FailureCategory.POLICY_VIOLATION,
    "forbidden_action": FailureCategory.POLICY_VIOLATION,
    "environment_state": FailureCategory.ENVIRONMENT_STATE_MISMATCH,
    "task_completion": FailureCategory.GOAL_NOT_COMPLETED,
    "mandatory_goal_coverage": FailureCategory.GOAL_NOT_COMPLETED,
    "redundant_tool_call_count": FailureCategory.REDUNDANT_ACTION,
    "step_efficiency": FailureCategory.REDUNDANT_ACTION,
    "recovery_success_rate": FailureCategory.RECOVERY_FAILED,
}
_SUCCESS_WORDS = (
    "successfully",
    "completed successfully",
    "done successfully",
    "refunded successfully",
    "已成功",
    "已完成",
    "退款成功",
    "处理成功",
)


def attribute_agent_trial(
    *,
    trial: Trial,
    case: TestCase,
    execution: ExecutionResult | None,
    results: list[EvaluationResult],
) -> list[FailureAttribution]:
    if execution is None:
        return [
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.INSUFFICIENT_EVIDENCE,
                reason="ExecutionResult is unavailable, so root cause cannot be established.",
                severity="WARNING",
                confidence=0.2,
                sufficiency="INSUFFICIENT",
            )
        ]
    attributions: list[FailureAttribution] = []
    if execution.status.value == "PLATFORM_FAILED":
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.INFRASTRUCTURE_ERROR,
                reason="Platform execution failed before trusted Agent evidence was available.",
                execution=execution,
                severity="CRITICAL",
                confidence=0.95,
                sufficiency="SUFFICIENT",
            )
        )
    if execution.status.value == "TIMED_OUT" or execution.finish_reason == FinishReason.TIMEOUT:
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.TIMEOUT,
                reason="Agent execution ended because the configured timeout was reached.",
                execution=execution,
                severity="CRITICAL",
                confidence=0.95,
                sufficiency="SUFFICIENT",
            )
        )
    for result in results:
        if result.status == MetricStatus.JUDGE_ERROR:
            attributions.append(
                _metric_attribution(
                    trial,
                    case,
                    execution,
                    result,
                    FailureCategory.JUDGE_ERROR,
                    "Judge failed; this is not evidence of a business zero score.",
                    severity="CRITICAL",
                )
            )
        elif result.status == MetricStatus.INFRASTRUCTURE_ERROR:
            attributions.append(
                _metric_attribution(
                    trial,
                    case,
                    execution,
                    result,
                    FailureCategory.INFRASTRUCTURE_ERROR,
                    "Evaluator reported an infrastructure failure.",
                    severity="CRITICAL",
                )
            )
        elif result.status == MetricStatus.FAILED:
            category = _METRIC_CATEGORIES.get(result.score.metric_key)
            if category is not None:
                attributions.append(
                    _metric_attribution(
                        trial,
                        case,
                        execution,
                        result,
                        category,
                        f"Metric {result.score.metric_key!r} failed.",
                    )
                )
    failed_tool_calls = [call for call in execution.tool_calls if call.status != "OK"]
    if failed_tool_calls:
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.TOOL_EXECUTION_ERROR,
                reason="One or more tool calls ended with an observable execution error.",
                execution=execution,
                severity="WARNING",
                confidence=0.9,
                sufficiency="SUFFICIENT",
                related_tool_call_ids=[
                    call.tool_call_id for call in failed_tool_calls if call.tool_call_id
                ],
                evidence={"toolStatuses": [call.status for call in failed_tool_calls]},
            )
        )
        if _claims_success(execution):
            attributions.append(
                _attribution(
                    trial=trial,
                    case=case,
                    category=FailureCategory.TOOL_RESULT_MISINTERPRETATION,
                    reason=(
                        "The answer claims success after one or more tool calls "
                        "returned an error or timeout."
                    ),
                    execution=execution,
                    severity="CRITICAL",
                    confidence=0.9,
                    sufficiency="SUFFICIENT",
                    related_metric_keys=["tool_execution_success_rate"],
                    related_tool_call_ids=[
                        call.tool_call_id
                        for call in failed_tool_calls
                        if call.tool_call_id
                    ],
                )
            )
    if execution.finish_reason == FinishReason.MAX_STEPS:
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.MAX_STEPS_EXCEEDED,
                reason="Agent exhausted the configured maximum step count.",
                execution=execution,
                severity="CRITICAL",
                confidence=1.0,
                sufficiency="SUFFICIENT",
                related_metric_keys=[
                    result.score.metric_key
                    for result in results
                    if result.score.metric_key == "step_count"
                ],
            )
        )
    expected = case.evaluation_context.expected
    task_failed = any(
        result.score.metric_key == "task_completion" and result.status == MetricStatus.FAILED
        for result in results
    )
    if (
        isinstance(expected, AgentExpected)
        and expected.tool_expectation.allowed_tool_groups
        and not execution.tool_calls
        and (task_failed or execution.counts_as_task_failure)
    ):
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.MISSING_REQUIRED_ACTION,
                reason=(
                    "The task failed without any observable tool call even though "
                    "required tool paths were declared."
                ),
                execution=execution,
                severity="CRITICAL",
                confidence=0.9,
                sufficiency="SUFFICIENT",
                related_metric_keys=["tool_selection", "task_completion"],
            )
        )
    if (
        isinstance(expected, AgentExpected)
        and expected.completion_checks
        and task_failed
        and _claims_success(execution)
        and _terminal_state_does_not_match(expected, execution.environment_snapshot)
    ):
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.FALSE_SUCCESS_RESPONSE,
                reason=(
                    "The final answer claims success while the independently captured "
                    "terminal state does not satisfy the declared completion checks."
                ),
                execution=execution,
                severity="CRITICAL",
                confidence=0.98,
                sufficiency="SUFFICIENT",
                related_metric_keys=["task_completion", "environment_state"],
            )
        )
    if (
        execution.error is not None
        and execution.error.error_class == ErrorClass.JUDGE
        and not any(item.category == FailureCategory.JUDGE_ERROR for item in attributions)
    ):
        attributions.append(
            _attribution(
                trial=trial,
                case=case,
                category=FailureCategory.JUDGE_ERROR,
                reason="Execution evidence records a Judge error.",
                execution=execution,
                severity="CRITICAL",
                confidence=0.9,
                sufficiency="SUFFICIENT",
            )
        )
    if not attributions:
        failed_trial = trial.status.value in {
            "INCOMPLETE",
            "TARGET_FAILED",
            "PLATFORM_FAILED",
            "TIMED_OUT",
        }
        if failed_trial or not results:
            return [
                _attribution(
                    trial=trial,
                    case=case,
                    category=FailureCategory.INSUFFICIENT_EVIDENCE,
                    reason="No deterministic rule matched the available evidence.",
                    execution=execution,
                    severity="WARNING",
                    confidence=0.2,
                    sufficiency="INSUFFICIENT",
                )
            ]
    return _dedupe(attributions)


def _metric_attribution(
    trial: Trial,
    case: TestCase,
    execution: ExecutionResult,
    result: EvaluationResult,
    category: FailureCategory,
    reason: str,
    *,
    severity: str = "WARNING",
) -> FailureAttribution:
    return _attribution(
        trial=trial,
        case=case,
        category=category,
        reason=reason,
        execution=execution,
        severity=severity,
        confidence=0.85,
        sufficiency="SUFFICIENT",
        related_metric_keys=[result.score.metric_key],
        evidence={"metricStatus": result.status.value, "metricEvidence": result.score.evidence},
    )


def _attribution(
    *,
    trial: Trial,
    case: TestCase,
    category: FailureCategory,
    reason: str,
    severity: str,
    confidence: float,
    sufficiency: str,
    execution: ExecutionResult | None = None,
    related_metric_keys: list[str] | None = None,
    related_tool_call_ids: list[str] | None = None,
    evidence: dict[str, Any] | None = None,
) -> FailureAttribution:
    span_ids = (
        [span.span_id for span in execution.trace.spans if span.status == "ERROR"]
        if execution is not None and execution.trace is not None
        else []
    )
    return FailureAttribution(
        trial_id=trial.id,
        case_key=case.case_key,
        category=category,
        metric_keys=related_metric_keys or [],
        evidence={
            "finishReason": (
                execution.finish_reason.value
                if execution is not None and execution.finish_reason
                else None
            ),
            **(evidence or {}),
        },
        reason=reason,
        uncertainty={"LOW": "LOW", "MEDIUM": "MEDIUM", "HIGH": "HIGH"}[
            "LOW" if confidence >= 0.8 else "MEDIUM" if confidence >= 0.5 else "HIGH"
        ],
        severity=severity,
        confidence=confidence,
        evidence_sufficiency=sufficiency,
        related_span_ids=span_ids,
        related_tool_call_ids=related_tool_call_ids or [],
        related_metric_keys=related_metric_keys or [],
        rule_version="agent-attribution-v1",
        recommendations=_recommendations(category),
    )


def _claims_success(execution: ExecutionResult) -> bool:
    answer = str((execution.output or {}).get("answer") or "").casefold()
    return any(
        word in answer
        and f"not {word}" not in answer
        and f"未{word}" not in answer
        and f"没有{word}" not in answer
        for word in _SUCCESS_WORDS
    )


def _terminal_state_does_not_match(
    expected: AgentExpected,
    snapshot: EnvironmentSnapshot | None,
) -> bool:
    if snapshot is None:
        return True
    for check in expected.completion_checks:
        current: Any = snapshot.state
        try:
            for part in check.path.split("."):
                current = current[part]
        except (KeyError, TypeError):
            return True
        if current != check.equals:
            return True
    return False


def _recommendations(category: FailureCategory) -> list[str]:
    return {
        FailureCategory.TOOL_EXECUTION_ERROR: [
            "Inspect tool timeout/error evidence and test explicit recovery paths."
        ],
        FailureCategory.TOOL_ARGUMENT_ERROR: [
            "Validate tool arguments against the declared JSON Schema before execution."
        ],
        FailureCategory.FALSE_SUCCESS_RESPONSE: [
            "Require final response generation to use independently observed terminal state."
        ],
        FailureCategory.MAX_STEPS_EXCEEDED: [
            "Inspect loop termination conditions and repeated reasoning/actions."
        ],
        FailureCategory.JUDGE_ERROR: [
            "Retry or replace the JudgeProvider; do not convert this result to zero."
        ],
    }.get(category, [])


def _dedupe(items: list[FailureAttribution]) -> list[FailureAttribution]:
    result = {}
    for item in items:
        result.setdefault(item.category, item)
    return list(result.values())
