from __future__ import annotations

import math
from collections import defaultdict

from evalhub.application.agent_stability import build_stability_from_records
from evalhub.domain.models import (
    EvaluationBatch,
    EvaluationBatchStatus,
    EvaluationResult,
    EvaluationRun,
    ExecutionResult,
    ExecutionStatus,
    MetricStatus,
    MetricSummary,
    RunSummary,
    ScoreValue,
    Trial,
    TrialStatus,
)

VALID_METRIC_STATUSES = {MetricStatus.PASSED, MetricStatus.FAILED}


class DefaultAggregator:
    def aggregate(
        self,
        *,
        run: EvaluationRun,
        trials: list[Trial],
        executions: list[ExecutionResult],
        batches: list[EvaluationBatch],
        results: list[EvaluationResult],
    ) -> RunSummary:
        execution_by_id = {execution.id: execution for execution in executions}
        active_batches = [
            batch for batch in batches if batch.status != EvaluationBatchStatus.CANCELLED
        ]
        results_by_batch: dict[str, list[EvaluationResult]] = defaultdict(list)
        for result in results:
            results_by_batch[result.evaluation_batch_id].append(result)

        non_cancelled = [trial for trial in trials if trial.status != TrialStatus.CANCELLED]
        target_success_count = 0
        target_failure_count = 0
        task_success_count = 0
        task_failure_count = 0
        cancelled_count = sum(1 for trial in trials if trial.status == TrialStatus.CANCELLED)
        infrastructure_error_count = 0
        evaluator_error_count = 0
        judge_error_count = 0
        incomplete_count = 0
        expected_evaluations = 0
        covered_evaluations = 0
        valid_quality_values: list[float] = []
        metric_values: dict[str, list[float]] = defaultdict(list)
        judge_evaluations = 0
        total_input_tokens = sum(item.usage.input_tokens for item in executions)
        total_output_tokens = sum(item.usage.output_tokens for item in executions)
        target_latencies = [
            item.usage.latency_ms for item in executions if item.usage.latency_ms > 0
        ]
        total_input_tokens += sum(item.usage.input_tokens for item in results)
        total_output_tokens += sum(item.usage.output_tokens for item in results)

        metrics: dict[str, MetricSummary] = {}
        for trial in trials:
            execution = _execution_for_trial(trial, execution_by_id)
            if execution is None:
                if trial.status == TrialStatus.PLATFORM_FAILED:
                    infrastructure_error_count += 1
                if trial.status in {
                    TrialStatus.TARGET_FAILED,
                    TrialStatus.TIMED_OUT,
                }:
                    target_failure_count += 1
                    task_failure_count += 1
                elif trial.status not in {
                    TrialStatus.CANCELLED,
                    TrialStatus.PLATFORM_FAILED,
                }:
                    incomplete_count += 1
                continue
            target_success = execution.status in {
                ExecutionStatus.SUCCEEDED,
                ExecutionStatus.PARTIAL,
            }
            if target_success:
                target_success_count += 1
            elif execution.status == ExecutionStatus.PLATFORM_FAILED:
                infrastructure_error_count += 1
            else:
                target_failure_count += 1
                if trial.status != TrialStatus.CANCELLED:
                    task_failure_count += 1
                continue

            own_batches = [batch for batch in active_batches if batch.trial_id == trial.id]
            if not own_batches:
                if trial.status != TrialStatus.CANCELLED:
                    incomplete_count += 1
                continue
            expected_ids, trial_results = fold_metric_results(own_batches, results_by_batch)
            expected_evaluations += len(expected_ids)
            required_error = False
            valid_failure = False
            valid_success = True
            has_valid_result = False
            all_not_applicable = bool(trial_results)
            for result in trial_results:
                summary = metrics.setdefault(
                    result.score.metric_key,
                    MetricSummary(metric_key=result.score.metric_key),
                )
                _count_status(summary, result.status)
                if result.judge_config_version_id is not None:
                    judge_evaluations += 1
                if result.status == MetricStatus.EVALUATOR_ERROR:
                    evaluator_error_count += 1
                    required_error = True
                elif result.status == MetricStatus.JUDGE_ERROR:
                    judge_error_count += 1
                    required_error = True
                elif result.status == MetricStatus.INFRASTRUCTURE_ERROR:
                    infrastructure_error_count += 1
                    required_error = True
                if result.status != MetricStatus.NOT_APPLICABLE:
                    all_not_applicable = False
                if result.status in {
                    MetricStatus.PASSED,
                    MetricStatus.FAILED,
                    MetricStatus.NOT_APPLICABLE,
                }:
                    covered_evaluations += 1
                if result.status == MetricStatus.FAILED:
                    valid_failure = True
                    valid_success = False
                if result.status in VALID_METRIC_STATUSES:
                    has_valid_result = True
                    value = _score_value(result.score.value)
                    if value is not None:
                        valid_quality_values.append(value)
                        metric_values[result.score.metric_key].append(value)
            if required_error or (not has_valid_result and not all_not_applicable):
                incomplete_count += 1
            elif execution.counts_as_task_failure:
                task_failure_count += 1
            elif all_not_applicable:
                continue
            elif valid_failure:
                task_failure_count += 1
            elif valid_success:
                task_success_count += 1

        for metric_key, values in metric_values.items():
            if values:
                metrics[metric_key].value = sum(values) / len(values)

        e2e_denominator = max(1, len(non_cancelled))
        execution_denominator = max(1, target_success_count + target_failure_count)
        sorted_latencies = sorted(target_latencies)
        main_batches = [batch for batch in batches if batch.kind.value == "MAIN"]
        stability = (
            build_stability_from_records(
                trials=trials,
                executions=executions,
                batches=main_batches,
                results=results,
                k=max(trial.trial_index + 1 for trial in trials),
            )
            if trials and any(result.score.metric_key == "task_completion" for result in results)
            else None
        )
        return RunSummary(
            run_id=run.id,
            total_trials=len(trials),
            target_success_count=target_success_count,
            target_failure_count=target_failure_count,
            task_success_count=task_success_count,
            task_failure_count=task_failure_count,
            cancelled_count=cancelled_count,
            infrastructure_error_count=infrastructure_error_count,
            evaluator_error_count=evaluator_error_count,
            judge_error_count=judge_error_count,
            incomplete_count=incomplete_count,
            conditional_quality_score=(
                sum(valid_quality_values) / len(valid_quality_values)
                if valid_quality_values
                else None
            ),
            execution_success_rate=target_success_count / execution_denominator,
            end_to_end_task_success_rate=task_success_count / e2e_denominator,
            evaluation_coverage=(
                covered_evaluations / expected_evaluations if expected_evaluations else None
            ),
            infrastructure_error_rate=infrastructure_error_count / max(1, len(trials)),
            judge_error_rate=judge_error_count / judge_evaluations if judge_evaluations else None,
            total_input_tokens=total_input_tokens,
            total_output_tokens=total_output_tokens,
            average_target_latency_ms=(
                sum(target_latencies) / len(target_latencies) if target_latencies else None
            ),
            p95_target_latency_ms=(
                sorted_latencies[max(0, math.ceil(len(sorted_latencies) * 0.95) - 1)]
                if sorted_latencies
                else None
            ),
            stability=stability,
            metrics=metrics,
        )


def fold_metric_results(
    batches: list[EvaluationBatch],
    results_by_batch: dict[str, list[EvaluationResult]],
) -> tuple[list[str], list[EvaluationResult]]:
    """Keep the original metric list, and let a later rescore replace that metric."""
    ordered = sorted(batches, key=lambda batch: (batch.created_at, batch.id))
    mains = [batch for batch in ordered if batch.kind.value == "MAIN"]
    expected = list(mains[-1].evaluator_version_ids) if mains else []
    if not expected:
        for batch in ordered:
            for item in batch.evaluator_version_ids:
                if item not in expected:
                    expected.append(item)
    latest: dict[str, EvaluationResult] = {}
    for batch in ordered:
        for result in results_by_batch.get(batch.id, []):
            latest[result.score.metric_key] = result
    return expected, list(latest.values())


def _execution_for_trial(
    trial: Trial,
    execution_by_id: dict[str, ExecutionResult],
) -> ExecutionResult | None:
    if trial.execution_result_id:
        return execution_by_id.get(trial.execution_result_id)
    if trial.active_attempt_id:
        return next(
            (
                execution
                for execution in execution_by_id.values()
                if execution.attempt_id == trial.active_attempt_id
            ),
            None,
        )
    return None


def _count_status(summary: MetricSummary, status: MetricStatus) -> None:
    if status == MetricStatus.PASSED:
        summary.passed_count += 1
        summary.valid_count += 1
    elif status == MetricStatus.FAILED:
        summary.failed_count += 1
        summary.valid_count += 1
    elif status == MetricStatus.NOT_APPLICABLE:
        summary.not_applicable_count += 1
    elif status == MetricStatus.DATA_MISSING:
        summary.data_missing_count += 1
    elif status == MetricStatus.EVALUATOR_ERROR:
        summary.evaluator_error_count += 1
    elif status == MetricStatus.JUDGE_ERROR:
        summary.judge_error_count += 1
    elif status == MetricStatus.INFRASTRUCTURE_ERROR:
        summary.infrastructure_error_count += 1
    elif status == MetricStatus.CANCELLED:
        summary.cancelled_count += 1


def _score_value(value: ScoreValue) -> float | None:
    if value.value_type.value == "NUMERIC":
        return value.numeric
    if value.value_type.value == "BOOLEAN":
        return 1.0 if value.boolean else 0.0
    return None
