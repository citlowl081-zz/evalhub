from __future__ import annotations

import pytest

from evalhub.application.agent_stability import (
    StabilitySample,
    build_case_stability,
    build_stability_from_records,
    pass_at_k,
    pass_hat_k,
)
from evalhub.domain.models import (
    EvaluationBatch,
    EvaluationBatchStatus,
    EvaluationResult,
    ExecutionResult,
    ExecutionStatus,
    MetricStatus,
    MetricValueType,
    Score,
    ScoreValue,
    TargetInput,
    Trial,
    TrialStatus,
)


def test_pass_at_k_and_pass_hat_k_use_observed_trial_counts() -> None:
    assert pass_at_k(n=10, c=8, k=2) == pytest.approx(44 / 45)
    assert pass_hat_k(n=10, c=8, k=2) == pytest.approx(28 / 45)


@pytest.mark.parametrize(
    ("n", "c", "k"),
    [(3, 2, 4), (0, 0, 1), (2, 3, 1), (2, -1, 1)],
)
def test_stability_metrics_are_not_defined_without_valid_evidence(
    n: int,
    c: int,
    k: int,
) -> None:
    assert pass_at_k(n=n, c=c, k=k) is None
    assert pass_hat_k(n=n, c=c, k=k) is None


def test_case_stability_preserves_actual_distributions() -> None:
    report = build_case_stability(
        case_key="case-1",
        samples=[
            StabilitySample(
                trial_index=0,
                valid=True,
                task_succeeded=True,
                tool_call_count=2,
                input_tokens=10,
                output_tokens=4,
                latency_ms=100,
            ),
            StabilitySample(
                trial_index=1,
                valid=True,
                task_succeeded=False,
                tool_call_count=4,
                input_tokens=12,
                output_tokens=5,
                latency_ms=200,
            ),
        ],
        k=1,
    )

    assert report.valid_trials == 2
    assert report.successes == 1
    assert report.pass_at_k == pytest.approx(0.5)
    assert report.pass_hat_k == pytest.approx(0.5)
    assert report.tool_call_count_distribution == {"2": 1, "4": 1}
    assert report.average_task_completion == pytest.approx(0.5)


def _evaluation_result(
    *,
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


def test_stability_excludes_trial_with_partial_scoring_evidence() -> None:
    trial = Trial(
        id="trial-1",
        run_id="run-1",
        case_key="case-1",
        trial_index=0,
        seed=1,
        status=TrialStatus.INCOMPLETE,
        execution_result_id="execution-1",
        evaluation_batch_id="batch-1",
    )
    execution = ExecutionResult(
        id="execution-1",
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="task"),
    )
    batch = EvaluationBatch(
        id="batch-1",
        execution_result_id=execution.id,
        trial_id=trial.id,
        status=EvaluationBatchStatus.INCOMPLETE,
        evaluator_version_ids=["task_completion", "ragas_faithfulness"],
    )
    results = [
        _evaluation_result(
            metric_key="task_completion",
            status=MetricStatus.PASSED,
        ),
        _evaluation_result(
            metric_key="ragas_faithfulness",
            status=MetricStatus.JUDGE_ERROR,
        ),
    ]

    report = build_stability_from_records(
        trials=[trial],
        executions=[execution],
        batches=[batch],
        results=results,
        k=1,
    )

    assert report.valid_trials == 0
    assert report.evidence_sufficient is False
    assert report.pass_at_k is None
    assert report.error_breakdown == {"JUDGE_ERROR": 1}


def test_failed_process_metric_prevents_task_success_even_if_completion_passes() -> None:
    trial = Trial(
        id="trial-1",
        run_id="run-1",
        case_key="case-1",
        trial_index=0,
        seed=1,
        status=TrialStatus.COMPLETED,
        execution_result_id="execution-1",
        evaluation_batch_id="batch-1",
    )
    execution = ExecutionResult(
        id="execution-1",
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="task"),
    )
    batch = EvaluationBatch(
        id="batch-1",
        execution_result_id=execution.id,
        trial_id=trial.id,
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["task_completion", "critical_rule_compliance"],
    )

    report = build_stability_from_records(
        trials=[trial],
        executions=[execution],
        batches=[batch],
        results=[
            _evaluation_result(
                metric_key="task_completion",
                status=MetricStatus.PASSED,
            ),
            _evaluation_result(
                metric_key="critical_rule_compliance",
                status=MetricStatus.FAILED,
            ),
        ],
        k=1,
    )

    assert report.cases[0].successes == 0
    assert report.pass_at_k == 0.0


def test_confirmed_task_failure_stays_in_denominator_when_trace_is_incomplete() -> None:
    trial = Trial(
        id="trial-1",
        run_id="run-1",
        case_key="case-1",
        trial_index=0,
        seed=1,
        status=TrialStatus.COMPLETED,
        execution_result_id="execution-1",
        evaluation_batch_id="batch-1",
    )
    execution = ExecutionResult(
        id="execution-1",
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="task"),
    )
    batch = EvaluationBatch(
        id="batch-1",
        execution_result_id=execution.id,
        trial_id=trial.id,
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["task_completion", "tool_selection"],
    )
    report = build_stability_from_records(
        trials=[trial],
        executions=[execution],
        batches=[batch],
        results=[
            _evaluation_result(metric_key="task_completion", status=MetricStatus.FAILED),
            _evaluation_result(metric_key="tool_selection", status=MetricStatus.DATA_MISSING),
        ],
        k=1,
    )

    assert report.valid_trials == 1
    assert report.cases[0].successes == 0
    assert report.pass_at_k == 0.0
    assert report.evidence_sufficient is True
