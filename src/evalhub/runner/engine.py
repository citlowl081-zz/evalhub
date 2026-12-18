from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from evalhub.domain.models import (
    ContextInjection,
    EnvironmentSnapshot,
    ErrorClass,
    ErrorInfo,
    EvaluationAttempt,
    EvaluationAttemptStatus,
    EvaluationBatch,
    EvaluationBatchKind,
    EvaluationBatchStatus,
    EvaluationResult,
    EvaluationRun,
    EvaluatorOutput,
    ExecutionResult,
    ExecutionStatus,
    MetricStatus,
    MetricValueType,
    RunStatus,
    TargetInput,
    Trial,
    TrialStatus,
    utc_now,
)
from evalhub.evaluators.base import evaluator_error
from evalhub.protocols.core import (
    Aggregator,
    Collector,
    Environment,
    EvaluationRuntime,
    Evaluator,
    JudgeProvider,
    Repository,
    TargetAdapter,
    TargetExecutionRequest,
    TargetRuntime,
    TrialClaim,
)
from evalhub.repositories.memory import LeaseError


@dataclass(slots=True)
class RunnerConfig:
    worker_id: str = "evalhub-worker"
    lease_seconds: float = 60.0
    poll_interval_seconds: float = 0.05


class EvaluationRunner:
    def __init__(
        self,
        *,
        repository: Repository,
        target_adapter: TargetAdapter,
        evaluators: dict[str, Evaluator],
        collector: Collector,
        aggregator: Aggregator,
        judge_provider: JudgeProvider | None = None,
        environment_factory: Callable[[Any], Environment] | None = None,
        config: RunnerConfig | None = None,
    ) -> None:
        self.repository = repository
        self.target_adapter = target_adapter
        self.evaluators = evaluators
        self.collector = collector
        self.aggregator = aggregator
        self.judge_provider = judge_provider
        self.environment_factory = environment_factory
        self.config = config or RunnerConfig()

    async def run(self, run_id: str, *, max_concurrency: int | None = None) -> EvaluationRun:
        run = self.repository.get_run(run_id)
        if run.status == RunStatus.CANCELLED:
            return run
        run.status = RunStatus.RUNNING
        run.started_at = run.started_at or utc_now()
        self.repository.save_run(run)
        concurrency = max_concurrency or run.spec.max_concurrency
        while True:
            claims = []
            for _ in range(concurrency):
                claim = self.repository.claim_next_trial(
                    run_id=run.id,
                    worker_id=self.config.worker_id,
                    lease_seconds=self.config.lease_seconds,
                )
                if claim is None:
                    break
                claims.append(claim)
            if not claims:
                break
            await asyncio.gather(*(self.execute_claim(claim) for claim in claims))
            current = self.repository.get_run(run.id)
            if current.status == RunStatus.CANCELLED:
                break
        return self._finalize_run(run_id)

    async def run_trial(self, run_id: str, trial_id: str) -> Trial | None:
        claim = self.repository.claim_trial(
            trial_id=trial_id,
            worker_id=self.config.worker_id,
            lease_seconds=self.config.lease_seconds,
        )
        if claim is None:
            return None
        result = await self.execute_claim(claim)
        self.finalize_if_complete(run_id)
        return result

    def finalize_if_complete(self, run_id: str) -> EvaluationRun | None:
        trials = self.repository.list_trials(run_id)
        if any(
            trial.status
            in {
                TrialStatus.PENDING,
                TrialStatus.RUNNING,
                TrialStatus.EVALUATING,
            }
            for trial in trials
        ):
            return None
        return self._finalize_run(run_id)

    async def execute_claim(self, claim: TrialClaim) -> Trial:
        heartbeat = asyncio.create_task(self._heartbeat(claim))
        environment: Environment | None = None
        try:
            if self.repository.get_run(claim.trial.run_id).status == RunStatus.CANCELLED:
                claim.trial.status = TrialStatus.CANCELLED
                self.repository.complete_claim(claim, claim.trial)
                return claim.trial
            case = self._find_case(claim.trial)
            initial_snapshot: EnvironmentSnapshot | None = None
            if case.environment_initialization is not None:
                if self.environment_factory is None:
                    raise RuntimeError("agent case requires an environment_factory")
                environment = self.environment_factory(case.environment_initialization)
                await environment.initialize(
                    {
                        "fixture": case.environment_initialization.fixture,
                        "initialState": case.environment_initialization.initial_state,
                        "faultInjection": case.environment_initialization.fault_injection,
                    }
                )
                initial_snapshot = EnvironmentSnapshot(state=await environment.snapshot())

            target_version = self.repository.get_target(
                self.repository.get_run(claim.trial.run_id).spec.target_version_id
            )
            target_input = self._build_target_input(
                case.target_input,
                target_version,
                case,
            )
            request = TargetExecutionRequest(
                run_id=claim.trial.run_id,
                trial_id=claim.trial.id,
                attempt_id=claim.attempt.id,
                target_version=target_version,
                target_input=target_input,
            )
            runtime = TargetRuntime(
                environment=environment,
                timeout_seconds=self.repository.get_run(claim.trial.run_id).spec.timeout_seconds,
                seed=claim.trial.seed,
            )
            observation = await self._execute_target_with_timeout(request, runtime)
            if environment is not None:
                terminal_snapshot = EnvironmentSnapshot(state=await environment.snapshot())
                observation = observation.model_copy(
                    update={
                        "initial_environment_snapshot": initial_snapshot,
                        "environment_snapshot": terminal_snapshot,
                        "environment_state_diff": _state_diff(
                            initial_snapshot.state if initial_snapshot else {},
                            terminal_snapshot.state,
                        ),
                        "environment_snapshot_collected": True,
                    }
                )
            if observation.tool_calls and observation.tool_calls_collected is None:
                observation = observation.model_copy(update={"tool_calls_collected": True})
            if observation.trace is not None:
                observation = observation.model_copy(update={"trace_collected": True})
            run = self.repository.get_run(claim.trial.run_id)
            if (
                observation.error is not None
                and observation.error.retryable
                and claim.attempt.attempt_no < run.spec.max_attempts
            ):
                self.repository.retry_claim(
                    claim,
                    ErrorInfo(
                        error_class=observation.error.error_class,
                        code="RETRY_SCHEDULED",
                        message=observation.error.message,
                    ),
                )
                return claim.trial
            execution = self.collector.collect(
                attempt_id=claim.attempt.id,
                target_input=target_input,
                observation=observation,
            )
            self.repository.commit_execution(claim, execution)

            if self.repository.get_run(claim.trial.run_id).status == RunStatus.CANCELLED:
                final_trial = claim.trial.model_copy()
                final_trial.status = TrialStatus.CANCELLED
                final_trial.execution_result_id = execution.id
                self.repository.complete_claim(claim, final_trial)
                return final_trial

            if not is_scorable(execution):
                final_trial = self._finalize_trial_from_execution(claim.trial, execution)
                self.repository.complete_claim(claim, final_trial)
                return final_trial

            batch, results = await self._evaluate_execution(
                trial=claim.trial,
                execution=execution,
            )
            final_trial = claim.trial.model_copy()
            final_trial.evaluation_batch_id = batch.id
            final_trial.execution_result_id = execution.id
            if any(
                result.status
                in {
                    MetricStatus.DATA_MISSING,
                    MetricStatus.EVALUATOR_ERROR,
                    MetricStatus.JUDGE_ERROR,
                    MetricStatus.INFRASTRUCTURE_ERROR,
                }
                for result in results
            ):
                final_trial.status = TrialStatus.INCOMPLETE
            else:
                final_trial.status = TrialStatus.COMPLETED
            self.repository.complete_claim(claim, final_trial)
            return final_trial
        except asyncio.CancelledError:
            claim.trial.status = TrialStatus.CANCELLED
            self.repository.complete_claim(claim, claim.trial)
            raise
        except LeaseError:
            # The recovery worker owns cleanup after a lease is lost. Retrying
            # the stale claim here would raise a second LeaseError.
            return next(
                (
                    item
                    for item in self.repository.list_trials(claim.trial.run_id)
                    if item.id == claim.trial.id
                ),
                claim.trial,
            )
        except Exception as exc:
            error = ErrorInfo(
                error_class=ErrorClass.PLATFORM_INFRA,
                code="RUNNER_ERROR",
                message=str(exc),
                retryable=True,
            )
            run = self.repository.get_run(claim.trial.run_id)
            if claim.attempt.attempt_no < run.spec.max_attempts:
                self.repository.retry_claim(claim, error)
                return claim.trial
            claim.trial.status = TrialStatus.PLATFORM_FAILED
            claim.trial.error = error
            self.repository.complete_claim(claim, claim.trial)
            return claim.trial
        finally:
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)
            if environment is not None:
                await environment.destroy()

    async def rescore_execution(
        self,
        *,
        run_id: str,
        execution_result_id: str,
        evaluator_version_ids: list[str] | None = None,
        supersedes_batch_id: str | None = None,
        judge_config_version_ids: list[str] | None = None,
    ) -> tuple[EvaluationBatch, list[EvaluationResult]]:
        run = self.repository.get_run(run_id)
        execution = self.repository.get_execution(execution_result_id)
        if not is_scorable(execution):
            raise ValueError(f"执行失败（{execution.status.value}）的结果不能评分")
        trial = next(
            trial
            for trial in self.repository.list_trials(run.id)
            if trial.execution_result_id == execution.id
        )
        batch, results = await self._evaluate_execution(
            trial=trial,
            execution=execution,
            evaluator_version_ids=evaluator_version_ids,
            supersedes_batch_id=supersedes_batch_id,
            kind=EvaluationBatchKind.RESCORE,
            judge_config_version_ids=judge_config_version_ids,
        )
        self._adopt_latest_scores(trial)
        return batch, results

    async def evaluate_existing_trial(
        self,
        *,
        run_id: str,
        trial_id: str,
    ) -> Trial:
        run = self.repository.get_run(run_id)
        trial = next(item for item in self.repository.list_trials(run_id) if item.id == trial_id)
        if trial.execution_result_id is None:
            raise ValueError("trial has no ExecutionResult to score")
        execution = self.repository.get_execution(trial.execution_result_id)
        if not is_scorable(execution):
            trial = self._finalize_trial_from_execution(trial, execution)
            self.repository.save_trial(trial)
            self.finalize_if_complete(run_id)
            return trial
        existing = [
            batch
            for batch in self.repository.list_batches(execution.id)
            if batch.kind == EvaluationBatchKind.MAIN
        ]
        if existing:
            existing_results = self.repository.list_results(existing[0].id)
            if existing_results:
                trial.evaluation_batch_id = existing[0].id
                trial.status = _trial_status_for_results(existing_results)
                self.repository.save_trial(trial)
                self.finalize_if_complete(run_id)
                return trial
            batch_to_resume = existing[0]
        else:
            batch_to_resume = None
        batch, results = await self._evaluate_execution(
            trial=trial,
            execution=execution,
            evaluator_version_ids=run.spec.evaluator_version_ids,
            kind=EvaluationBatchKind.MAIN,
            existing_batch=batch_to_resume,
        )
        trial.evaluation_batch_id = batch.id
        trial.status = _trial_status_for_results(results)
        self.repository.save_trial(trial)
        self.finalize_if_complete(run_id)
        return trial

    async def _execute_target_with_timeout(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ):
        from evalhub.domain.models import ErrorInfo, TargetObservation

        try:
            return await asyncio.wait_for(
                self.target_adapter.execute(request, runtime),
                timeout=runtime.timeout_seconds,
            )
        except TimeoutError:
            return TargetObservation(
                status=ExecutionStatus.TIMED_OUT,
                error=ErrorInfo(
                    error_class=ErrorClass.TARGET_EXECUTION,
                    code="TARGET_TIMEOUT",
                    message="target execution exceeded timeout",
                    retryable=False,
                ),
                counts_as_task_failure=True,
            )

    async def _evaluate_execution(
        self,
        *,
        trial: Trial,
        execution: ExecutionResult,
        evaluator_version_ids: list[str] | None = None,
        supersedes_batch_id: str | None = None,
        kind: EvaluationBatchKind = EvaluationBatchKind.MAIN,
        existing_batch: EvaluationBatch | None = None,
        judge_config_version_ids: list[str] | None = None,
    ) -> tuple[EvaluationBatch, list[EvaluationResult]]:
        run = self.repository.get_run(trial.run_id)
        benchmark = self.repository.get_benchmark(run.spec.benchmark_version_id)
        case = self._find_case(trial)
        selected_ids = list(dict.fromkeys(evaluator_version_ids or run.spec.evaluator_version_ids))
        judge_ids = judge_config_version_ids or run.spec.judge_config_version_ids
        batch = existing_batch or EvaluationBatch(
            execution_result_id=execution.id,
            trial_id=trial.id,
            status=EvaluationBatchStatus.INCOMPLETE,
            kind=kind,
            evaluator_version_ids=selected_ids,
            judge_config_version_ids=judge_ids,
            supersedes_batch_id=supersedes_batch_id,
        )
        if existing_batch is None:
            batch = self.repository.start_evaluation_batch(batch)
        results: list[EvaluationResult] = []
        existing_results = self.repository.list_results(batch.id)
        results_by_evaluator = {result.evaluator_version_id: result for result in existing_results}
        for evaluator_id in selected_ids:
            if evaluator_id in results_by_evaluator:
                results.append(results_by_evaluator[evaluator_id])
                continue
            evaluator = self.evaluators.get(evaluator_id)
            if evaluator is None:
                output = evaluator_error(
                    evaluator_id,
                    "EVALUATOR_NOT_REGISTERED",
                    f"evaluator {evaluator_id!r} is not registered",
                )
                results.append(_to_result(batch, execution, evaluator_id, output, None, None))
                continue
            if not evaluator.applies_to(case):
                output = EvaluatorOutput(
                    status=MetricStatus.NOT_APPLICABLE,
                    score=_empty_score(evaluator_id, "evaluator does not apply to this case"),
                )
                results.append(
                    _to_result(
                        batch,
                        execution,
                        evaluator_id,
                        output,
                        _judge_config_id_for_evaluator(evaluator, judge_ids),
                        None,
                    )
                )
                continue
            output, evaluation_attempt_id = await self._evaluate_with_retry(
                evaluator, case, execution, run, batch
            )
            output = _apply_threshold_policy(
                output,
                benchmark.metric_policy,
                evaluator.name,
            )
            results.append(
                _to_result(
                    batch,
                    execution,
                    evaluator_id,
                    output,
                    _judge_config_id_for_evaluator(evaluator, judge_ids),
                    evaluation_attempt_id,
                )
            )
        if any(
            result.status
            in {
                MetricStatus.DATA_MISSING,
                MetricStatus.EVALUATOR_ERROR,
                MetricStatus.JUDGE_ERROR,
                MetricStatus.INFRASTRUCTURE_ERROR,
                MetricStatus.CANCELLED,
            }
            for result in results
        ):
            batch.status = EvaluationBatchStatus.INCOMPLETE
        elif results and all(result.status == MetricStatus.NOT_APPLICABLE for result in results):
            batch.status = EvaluationBatchStatus.PARTIAL
        else:
            batch.status = EvaluationBatchStatus.COMPLETED
        batch.finished_at = utc_now()
        results = self.repository.commit_evaluation_results(batch, results)
        return batch, results

    async def _evaluate_with_retry(
        self,
        evaluator: Evaluator,
        case,
        execution: ExecutionResult,
        run: EvaluationRun,
        batch: EvaluationBatch,
    ) -> tuple[EvaluatorOutput, str]:
        last_error: Exception | None = None
        final_attempt: EvaluationAttempt | None = None
        for _ in range(run.spec.evaluator_max_attempts):
            final_attempt = self.repository.allocate_evaluation_attempt(
                batch_id=batch.id,
                evaluator_version_id=evaluator.version.id,
            )
            try:
                started = time.monotonic()
                output = await asyncio.wait_for(
                    evaluator.evaluate(
                        case,
                        execution,
                        EvaluationRuntime(
                            timeout_seconds=run.spec.timeout_seconds,
                            judge_provider=self.judge_provider,
                        ),
                    ),
                    timeout=run.spec.timeout_seconds,
                )
                output = output.model_copy(
                    update={
                        "usage": output.usage.model_copy(
                            update={
                                "latency_ms": max(
                                    output.usage.latency_ms or 0,
                                    int((time.monotonic() - started) * 1000),
                                )
                            }
                        )
                    }
                )
                final_attempt.status = EvaluationAttemptStatus.SUCCEEDED
                final_attempt.finished_at = utc_now()
                self.repository.save_evaluation_attempt(final_attempt)
                return output, final_attempt.id
            except TimeoutError as exc:
                last_error = exc
                final_attempt.status = EvaluationAttemptStatus.TIMEOUT
                final_attempt.error = ErrorInfo(
                    error_class=ErrorClass.EVALUATOR,
                    code="EVALUATOR_TIMEOUT",
                    message="evaluator execution exceeded timeout",
                    retryable=True,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                final_attempt.status = EvaluationAttemptStatus.ERROR
                final_attempt.error = ErrorInfo(
                    error_class=ErrorClass.EVALUATOR,
                    code="EVALUATOR_EXECUTION_ERROR",
                    message=type(exc).__name__,
                    retryable=True,
                )
            final_attempt.finished_at = utc_now()
            self.repository.save_evaluation_attempt(final_attempt)
        output = evaluator_error(
            evaluator.name,
            "EVALUATOR_EXECUTION_ERROR",
            type(last_error).__name__ if last_error else "unknown evaluator error",
        )
        assert final_attempt is not None
        return output, final_attempt.id

    async def _heartbeat(self, claim: TrialClaim) -> None:
        interval = max(0.01, self.config.lease_seconds / 3)
        while True:
            await asyncio.sleep(interval)
            if not self.repository.heartbeat(claim, self.config.lease_seconds):
                return

    def _build_target_input(
        self,
        target_input: TargetInput,
        target_version,
        case=None,
    ) -> TargetInput:
        mode = target_version.adapter_config.get("context_mode", "NONE")
        if mode == "NONE":
            return target_input
        if not target_version.adapter_config.get("allow_gold_context_injection", False):
            raise ValueError("context injection requires explicit allow_gold_context_injection")
        contexts = list(target_version.adapter_config.get("injected_contexts", []))
        if (
            target_version.adapter_config.get("context_source") == "case_gold"
            and case is not None
            and hasattr(case.evaluation_context.expected, "gold_contexts")
        ):
            contexts = list(case.evaluation_context.expected.gold_contexts)
        return target_input.model_copy(
            update={
                "context_injection": ContextInjection(
                    mode=mode,
                    contexts=contexts,
                    reason="explicit_target_control_variable",
                )
            }
        )

    def _find_case(self, trial: Trial):
        run = self.repository.get_run(trial.run_id)
        dataset = self.repository.get_dataset(run.spec.dataset_version_id)
        for case in dataset.cases:
            if case.case_key == trial.case_key:
                return case
        raise KeyError(f"case {trial.case_key!r} not found")

    def _finalize_trial_from_execution(
        self,
        trial: Trial,
        execution: ExecutionResult,
    ) -> Trial:
        final = trial.model_copy()
        final.execution_result_id = execution.id
        if execution.status == ExecutionStatus.TARGET_FAILED:
            final.status = TrialStatus.TARGET_FAILED
        elif execution.status == ExecutionStatus.PLATFORM_FAILED:
            final.status = TrialStatus.PLATFORM_FAILED
        elif execution.status == ExecutionStatus.TIMED_OUT:
            final.status = TrialStatus.TIMED_OUT
        elif execution.status == ExecutionStatus.CANCELLED:
            final.status = TrialStatus.CANCELLED
        final.error = execution.error
        return final

    def _adopt_latest_scores(self, trial: Trial) -> None:
        """A rescore writes a new batch. The trial and the run summary follow the newest score."""
        if trial.execution_result_id is None:
            return
        from evalhub.aggregators.default import fold_metric_results

        batches = [
            batch
            for batch in self.repository.list_batches(trial.execution_result_id)
            if batch.status != EvaluationBatchStatus.CANCELLED
        ]
        grouped = {batch.id: self.repository.list_results(batch.id) for batch in batches}
        _expected, latest = fold_metric_results(batches, grouped)
        updated = trial.model_copy(update={"status": _trial_status_for_results(latest)})
        self.repository.save_trial(updated)
        self._save_summary(trial.run_id)

    def _save_summary(self, run_id: str):
        run = self.repository.get_run(run_id)
        trials = self.repository.list_trials(run_id)
        executions = [
            self.repository.get_execution(trial.execution_result_id)
            for trial in trials
            if trial.execution_result_id
        ]
        batches = [
            batch
            for execution in executions
            for batch in self.repository.list_batches(execution.id)
        ]
        results = [result for batch in batches for result in self.repository.list_results(batch.id)]
        summary = self.aggregator.aggregate(
            run=run,
            trials=trials,
            executions=executions,
            batches=batches,
            results=results,
        )
        self.repository.save_summary(summary)
        return summary

    def _finalize_run(self, run_id: str) -> EvaluationRun:
        run = self.repository.get_run(run_id)
        summary = self._save_summary(run_id)
        if run.status == RunStatus.CANCELLED:
            return run
        if summary.incomplete_count or summary.infrastructure_error_count:
            run.status = RunStatus.COMPLETED_WITH_ERRORS
        else:
            run.status = RunStatus.COMPLETED
        run.finished_at = utc_now()
        self.repository.save_run(run)
        return run


def _to_result(
    batch: EvaluationBatch,
    execution: ExecutionResult,
    evaluator_version_id: str,
    output: EvaluatorOutput,
    judge_config_version_id: str | None,
    evaluation_attempt_id: str | None,
) -> EvaluationResult:
    return EvaluationResult(
        evaluation_batch_id=batch.id,
        evaluation_attempt_id=evaluation_attempt_id,
        execution_result_id=execution.id,
        evaluator_version_id=evaluator_version_id,
        judge_config_version_id=judge_config_version_id,
        status=output.status,
        score=output.score,
        error=output.error,
        usage=output.usage,
    )


def _apply_threshold_policy(
    output: EvaluatorOutput,
    metric_policy: dict[str, Any],
    evaluator_name: str,
) -> EvaluatorOutput:
    if (
        output.score.value.value_type != MetricValueType.NUMERIC
        or output.score.value.numeric is None
    ):
        return output
    metric_key = output.score.metric_key
    configured = metric_policy.get(metric_key)
    if configured is None:
        configured = metric_policy.get(evaluator_name)
    if isinstance(configured, dict):
        threshold = configured.get("threshold")
        higher_is_better = bool(configured.get("higherIsBetter", True))
    else:
        threshold = configured
        higher_is_better = True
    if threshold is None:
        return output
    value = output.score.value.numeric
    passed = value >= float(threshold) if higher_is_better else value <= float(threshold)
    status = MetricStatus.PASSED if passed else MetricStatus.FAILED
    score = output.score.model_copy(update={"threshold": float(threshold), "status": status})
    return output.model_copy(update={"status": status, "score": score})


def _judge_config_id_for_evaluator(
    evaluator: Evaluator,
    judge_config_version_ids: list[str],
) -> str | None:
    if (
        evaluator.name == "rubric_judge"
        or evaluator.name.startswith("ragas_")
        or evaluator.name.startswith("deepeval_")
    ):
        return judge_config_version_ids[0] if judge_config_version_ids else None
    return evaluator.version.judge_config_version_id


def _empty_score(metric_key: str, reason: str):
    from evalhub.domain.models import MetricValueType, Score, ScoreValue

    return Score(
        metric_key=metric_key,
        metric_name=metric_key,
        value=ScoreValue(value_type=MetricValueType.JSON, json_value={}),
        status=MetricStatus.NOT_APPLICABLE,
        reason=reason,
    )


def is_scorable(execution: ExecutionResult) -> bool:
    return execution.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.PARTIAL}


def _trial_status_for_results(results: list[EvaluationResult]) -> TrialStatus:
    if any(
        result.status
        in {
            MetricStatus.DATA_MISSING,
            MetricStatus.EVALUATOR_ERROR,
            MetricStatus.JUDGE_ERROR,
            MetricStatus.INFRASTRUCTURE_ERROR,
        }
        for result in results
    ):
        return TrialStatus.INCOMPLETE
    return TrialStatus.COMPLETED


def _state_diff(
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    prefix: str = "",
) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for key in sorted(before.keys() | after.keys()):
        path = f"{prefix}.{key}" if prefix else key
        left = before.get(key, "<missing>")
        right = after.get(key, "<missing>")
        if isinstance(left, dict) and isinstance(right, dict):
            changes.update(_state_diff(left, right, prefix=path))
        elif left != right:
            changes[path] = {"before": left, "after": right}
    return changes
