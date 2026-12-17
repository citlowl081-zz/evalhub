from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from evalhub.domain.models import (
    CaseStabilityReport,
    EvaluationBatch,
    EvaluationBatchStatus,
    EvaluationResult,
    ExecutionResult,
    ExecutionStatus,
    MetricStatus,
    StabilityReport,
    Trial,
    TrialStatus,
)


@dataclass(frozen=True, slots=True)
class StabilitySample:
    trial_index: int
    valid: bool
    task_succeeded: bool
    tool_call_count: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int | None = None
    error_class: str | None = None


def pass_at_k(*, n: int, c: int, k: int) -> float | None:
    if n < 1 or k < 1 or k > n or c < 0 or c > n:
        return None
    if c == 0:
        return 0.0
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def pass_hat_k(*, n: int, c: int, k: int) -> float | None:
    if n < 1 or k < 1 or k > n or c < 0 or c > n:
        return None
    if c < k:
        return 0.0
    return math.comb(c, k) / math.comb(n, k)


def build_case_stability(
    *,
    case_key: str,
    samples: list[StabilitySample],
    k: int,
) -> CaseStabilityReport:
    ordered = sorted(samples, key=lambda item: item.trial_index)
    valid = [sample for sample in ordered if sample.valid]
    successes = sum(sample.task_succeeded for sample in valid)
    completion = [1.0 if sample.task_succeeded else 0.0 for sample in valid]
    return CaseStabilityReport(
        case_key=case_key,
        total_trials=len(ordered),
        valid_trials=len(valid),
        excluded_trials=len(ordered) - len(valid),
        successes=successes,
        pass_at_k=pass_at_k(n=len(valid), c=successes, k=k),
        pass_hat_k=pass_hat_k(n=len(valid), c=successes, k=k),
        average_task_completion=(statistics.fmean(completion) if completion else None),
        task_completion_stddev=(statistics.pstdev(completion) if len(completion) > 1 else 0.0)
        if completion
        else None,
        tool_call_count_distribution=_distribution(sample.tool_call_count for sample in valid),
        input_token_distribution=_distribution(sample.input_tokens for sample in valid),
        output_token_distribution=_distribution(sample.output_tokens for sample in valid),
        latency_ms_distribution=_distribution(sample.latency_ms for sample in valid),
    )


def build_stability_report(
    *,
    samples_by_case: dict[str, list[StabilitySample]],
    k: int,
) -> StabilityReport:
    cases = [
        build_case_stability(case_key=case_key, samples=samples, k=k)
        for case_key, samples in sorted(samples_by_case.items())
    ]
    all_valid = [
        sample for samples in samples_by_case.values() for sample in samples if sample.valid
    ]
    successful_cases = [case for case in cases if case.valid_trials >= k]
    pass_values = [case.pass_at_k for case in successful_cases if case.pass_at_k is not None]
    pass_hat_values = [case.pass_hat_k for case in successful_cases if case.pass_hat_k is not None]
    completion = [
        case.average_task_completion
        for case in successful_cases
        if case.average_task_completion is not None
    ]
    error_breakdown = Counter(
        sample.error_class
        for samples in samples_by_case.values()
        for sample in samples
        if not sample.valid and sample.error_class
    )
    return StabilityReport(
        k=k,
        cases=cases,
        valid_trials=len(all_valid),
        excluded_trials=sum(len(samples) for samples in samples_by_case.values()) - len(all_valid),
        pass_at_k=statistics.fmean(pass_values) if pass_values else None,
        pass_hat_k=statistics.fmean(pass_hat_values) if pass_hat_values else None,
        average_task_completion=(statistics.fmean(completion) if completion else None),
        task_completion_stddev=(statistics.pstdev(completion) if len(completion) > 1 else 0.0)
        if completion
        else None,
        evidence_sufficient=bool(successful_cases),
        error_breakdown=dict(sorted(error_breakdown.items())),
    )


def build_stability_from_records(
    *,
    trials: list[Trial],
    executions: list[ExecutionResult],
    batches: list[EvaluationBatch],
    results: list[EvaluationResult],
    k: int,
) -> StabilityReport:
    execution_by_id = {execution.id: execution for execution in executions}
    batch_by_trial = {
        batch.trial_id: batch
        for batch in batches
        if batch.kind.value == "MAIN"
    }
    results_by_batch: dict[str, list[EvaluationResult]] = {}
    for result in results:
        results_by_batch.setdefault(result.evaluation_batch_id, []).append(result)
    samples_by_case: dict[str, list[StabilitySample]] = {}
    for trial in trials:
        execution = (
            execution_by_id.get(trial.execution_result_id) if trial.execution_result_id else None
        )
        sample = _trial_sample(
            trial,
            execution,
            batch_by_trial.get(trial.id),
            results_by_batch,
        )
        samples_by_case.setdefault(trial.case_key, []).append(sample)
    return build_stability_report(samples_by_case=samples_by_case, k=k)


def _trial_sample(
    trial: Trial,
    execution: ExecutionResult | None,
    batch: EvaluationBatch | None,
    results_by_batch: dict[str, list[EvaluationResult]],
) -> StabilitySample:
    usage = execution.observed_usage if execution else None
    base = {
        "trial_index": trial.trial_index,
        "tool_call_count": execution.tool_call_count if execution else None,
        "input_tokens": usage.input_tokens if usage else None,
        "output_tokens": usage.output_tokens if usage else None,
        "latency_ms": usage.latency_ms if usage else None,
    }
    if trial.status == TrialStatus.CANCELLED:
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class="CANCELLED",
        )
    if trial.status == TrialStatus.PLATFORM_FAILED or (
        execution is not None and execution.status == ExecutionStatus.PLATFORM_FAILED
    ):
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class="INFRASTRUCTURE_ERROR",
        )
    if execution is None:
        if trial.status in {TrialStatus.TARGET_FAILED, TrialStatus.TIMED_OUT}:
            return StabilitySample(**base, valid=True, task_succeeded=False)
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class="INSUFFICIENT_EVIDENCE",
        )
    if execution.status in {ExecutionStatus.TARGET_FAILED, ExecutionStatus.TIMED_OUT}:
        return StabilitySample(**base, valid=True, task_succeeded=False)
    if execution.status not in {ExecutionStatus.SUCCEEDED, ExecutionStatus.PARTIAL}:
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class=execution.status.value,
        )
    if batch is None:
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class="INSUFFICIENT_EVIDENCE",
        )
    batch_results = results_by_batch.get(batch.id, [])
    task_results = [
        result for result in batch_results if result.score.metric_key == "task_completion"
    ]
    if any(result.status == MetricStatus.FAILED for result in task_results):
        return StabilitySample(**base, valid=True, task_succeeded=False)
    evidence_errors = [
        result
        for result in batch_results
        if result.status
        in {
            MetricStatus.DATA_MISSING,
            MetricStatus.EVALUATOR_ERROR,
            MetricStatus.JUDGE_ERROR,
            MetricStatus.INFRASTRUCTURE_ERROR,
            MetricStatus.CANCELLED,
        }
    ]
    if (
        trial.status == TrialStatus.INCOMPLETE
        or batch.status
        in {
            EvaluationBatchStatus.INCOMPLETE,
            EvaluationBatchStatus.FAILED,
            EvaluationBatchStatus.CANCELLED,
        }
        or evidence_errors
    ):
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class=(
                evidence_errors[0].status.value
                if evidence_errors
                else "INSUFFICIENT_EVIDENCE"
            ),
        )
    if not task_results:
        return StabilitySample(
            **base,
            valid=False,
            task_succeeded=False,
            error_class="INSUFFICIENT_EVIDENCE",
        )
    result = task_results[0]
    if result.status == MetricStatus.PASSED:
        task_succeeded = not any(
            item.status == MetricStatus.FAILED for item in batch_results
        )
        return StabilitySample(
            **base,
            valid=True,
            task_succeeded=task_succeeded,
        )
    if result.status == MetricStatus.FAILED:
        return StabilitySample(**base, valid=True, task_succeeded=False)
    return StabilitySample(
        **base,
        valid=False,
        task_succeeded=False,
        error_class=result.status.value,
    )


def _distribution(values: Iterable[int | None]) -> dict[str, int]:
    counts = Counter(str(value) for value in values if value is not None)
    return dict(sorted(counts.items(), key=lambda item: int(item[0])))
