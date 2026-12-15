from __future__ import annotations

import time
from dataclasses import dataclass
from threading import RLock
from typing import Any

from evalhub.domain.models import (
    Attempt,
    AttemptStatus,
    BenchmarkVersion,
    DatasetVersion,
    EvaluationAttempt,
    EvaluationBatch,
    EvaluationBatchKind,
    EvaluationResult,
    EvaluationRun,
    ExecutionResult,
    ExecutionStatus,
    RunStatus,
    RunSummary,
    TargetVersion,
    Trial,
    TrialStatus,
)
from evalhub.protocols.core import TrialClaim


class RepositoryError(LookupError):
    pass


class LeaseError(RepositoryError):
    pass


class StateConflictError(RepositoryError):
    pass


@dataclass(slots=True)
class _ClaimState:
    claim: TrialClaim
    expires_at: float


class InMemoryRepository:
    """Thread-safe in-memory repository used by the engine and file CLI store."""

    def __init__(self) -> None:
        self._lock = RLock()
        self.datasets: dict[str, DatasetVersion] = {}
        self.benchmarks: dict[str, BenchmarkVersion] = {}
        self.targets: dict[str, TargetVersion] = {}
        self.evaluators: dict[str, Any] = {}
        self.runs: dict[str, EvaluationRun] = {}
        self.trials: dict[str, Trial] = {}
        self.trial_order: dict[str, list[str]] = {}
        self.attempts: dict[str, Attempt] = {}
        self.executions: dict[str, ExecutionResult] = {}
        self.execution_by_trial: dict[str, str] = {}
        self.batches: dict[str, EvaluationBatch] = {}
        self.batch_order: dict[str, list[str]] = {}
        self.evaluation_attempts: dict[str, EvaluationAttempt] = {}
        self.evaluation_attempt_order: dict[str, list[str]] = {}
        self.results: dict[str, list[EvaluationResult]] = {}
        self.summaries: dict[str, RunSummary] = {}
        self._attempt_numbers: dict[str, int] = {}
        self._fencing_tokens: dict[str, int] = {}
        self._claims: dict[str, _ClaimState] = {}
        self._outbox: dict[str, str] = {}

    def save_dataset(self, dataset: DatasetVersion) -> None:
        with self._lock:
            self.datasets[dataset.id] = dataset

    def get_dataset(self, dataset_version_id: str) -> DatasetVersion:
        return self._get(self.datasets, dataset_version_id, "dataset version")

    def save_benchmark(self, benchmark: BenchmarkVersion) -> None:
        with self._lock:
            self.benchmarks[benchmark.id] = benchmark

    def get_benchmark(self, benchmark_version_id: str) -> BenchmarkVersion:
        return self._get(self.benchmarks, benchmark_version_id, "benchmark version")

    def save_target(self, target: TargetVersion) -> None:
        with self._lock:
            self.targets[target.id] = target

    def get_target(self, target_version_id: str) -> TargetVersion:
        return self._get(self.targets, target_version_id, "target version")

    def save_evaluator(self, evaluator: Any) -> None:
        with self._lock:
            version = getattr(evaluator, "version", evaluator)
            if not hasattr(version, "id"):
                version = evaluator
            self.evaluators[version.id] = version

    def get_evaluator(self, evaluator_version_id: str) -> Any:
        return self._get(self.evaluators, evaluator_version_id, "evaluator")

    def create_run(self, run: EvaluationRun, trials: list[Trial]) -> None:
        with self._lock:
            if run.id in self.runs:
                raise RepositoryError(f"run {run.id!r} already exists")
            self.runs[run.id] = run
            self.trial_order[run.id] = [trial.id for trial in trials]
            for trial in trials:
                if trial.run_id != run.id:
                    raise ValueError("trial.run_id must match run.id")
                self.trials[trial.id] = trial
                self._outbox[trial.id] = "READY"
                self._attempt_numbers[trial.id] = 0
                self._fencing_tokens[trial.id] = 0

    def get_run(self, run_id: str) -> EvaluationRun:
        return self._get(self.runs, run_id, "run")

    def list_trials(self, run_id: str) -> list[Trial]:
        with self._lock:
            return [self.trials[trial_id] for trial_id in self.trial_order.get(run_id, [])]

    def list_pending_outbox(self, run_id: str) -> list[str]:
        with self._lock:
            return [
                trial_id
                for trial_id in self.trial_order.get(run_id, [])
                if self._outbox.get(trial_id) == "READY"
            ]

    def claim_next_trial(
        self,
        *,
        run_id: str,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim | None:
        with self._lock:
            run = self._get(self.runs, run_id, "run")
            if run.status in {RunStatus.CANCELLED, RunStatus.FAILED}:
                return None
            for trial_id in self.trial_order.get(run_id, []):
                trial = self.trials[trial_id]
                if trial.status != TrialStatus.PENDING:
                    continue
                attempt_no = self._attempt_numbers[trial_id] + 1
                fencing_token = self._fencing_tokens[trial_id] + 1
                self._attempt_numbers[trial_id] = attempt_no
                self._fencing_tokens[trial_id] = fencing_token
                attempt = Attempt(
                    trial_id=trial.id,
                    attempt_no=attempt_no,
                    worker_id=worker_id,
                    fencing_token=fencing_token,
                )
                self.attempts[attempt.id] = attempt
                trial.status = TrialStatus.RUNNING
                trial.active_attempt_id = attempt.id
                self._outbox[trial_id] = "IN_FLIGHT"
                claim = TrialClaim(
                    trial=trial,
                    attempt=attempt,
                    lease_token=attempt.lease_token,
                    fencing_token=fencing_token,
                )
                self._claims[trial_id] = _ClaimState(
                    claim=claim,
                    expires_at=time.monotonic() + lease_seconds,
                )
                return claim
            return None

    def claim_trial(
        self,
        *,
        trial_id: str,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim | None:
        with self._lock:
            trial = self.trials.get(trial_id)
            if trial is None:
                return None
            run = self.runs.get(trial.run_id)
            if (
                trial.status != TrialStatus.PENDING
                or run is None
                or run.status in {RunStatus.CANCELLED, RunStatus.FAILED}
            ):
                return None
            attempt_no = self._attempt_numbers[trial_id] + 1
            fencing_token = self._fencing_tokens[trial_id] + 1
            self._attempt_numbers[trial_id] = attempt_no
            self._fencing_tokens[trial_id] = fencing_token
            attempt = Attempt(
                trial_id=trial.id,
                attempt_no=attempt_no,
                worker_id=worker_id,
                fencing_token=fencing_token,
            )
            self.attempts[attempt.id] = attempt
            trial.status = TrialStatus.RUNNING
            trial.active_attempt_id = attempt.id
            self._outbox[trial_id] = "IN_FLIGHT"
            claim = TrialClaim(
                trial=trial,
                attempt=attempt,
                lease_token=attempt.lease_token,
                fencing_token=fencing_token,
            )
            self._claims[trial_id] = _ClaimState(
                claim=claim,
                expires_at=time.monotonic() + lease_seconds,
            )
            return claim

    def heartbeat(self, claim: TrialClaim, lease_seconds: float) -> bool:
        with self._lock:
            state = self._validate_claim(claim)
            state.expires_at = time.monotonic() + lease_seconds
            return True

    def commit_execution(self, claim: TrialClaim, execution: ExecutionResult) -> None:
        with self._lock:
            self._validate_claim(claim)
            if execution.attempt_id != claim.attempt.id:
                raise LeaseError("execution attempt_id does not match the active claim")
            existing = self.execution_by_trial.get(claim.trial.id)
            if existing is not None:
                if self.executions[existing].content_sha256 == execution.content_sha256:
                    return
                raise RepositoryError("trial already has a different ExecutionResult")
            self.executions[execution.id] = execution
            self.execution_by_trial[claim.trial.id] = execution.id
            claim.trial.execution_result_id = execution.id
            self._apply_execution_status(claim, execution)

    def get_execution(self, execution_result_id: str) -> ExecutionResult:
        return self._get(self.executions, execution_result_id, "execution result")

    def start_evaluation_batch(self, batch: EvaluationBatch) -> EvaluationBatch:
        with self._lock:
            if batch.id in self.batches:
                return self.batches[batch.id]
            if batch.kind == EvaluationBatchKind.MAIN:
                existing = next(
                    (
                        item
                        for item in self.batches.values()
                        if item.trial_id == batch.trial_id and item.kind == EvaluationBatchKind.MAIN
                    ),
                    None,
                )
                if existing is not None:
                    return existing
            self.batches[batch.id] = batch
            self.batch_order.setdefault(batch.execution_result_id, []).append(batch.id)
            self.results[batch.id] = []
            return batch

    def save_evaluation_attempt(self, attempt: EvaluationAttempt) -> None:
        with self._lock:
            if attempt.evaluation_batch_id not in self.batches:
                raise RepositoryError("evaluation attempt references an unknown batch")
            for existing in self.evaluation_attempt_order.get(attempt.evaluation_batch_id, []):
                item = self.evaluation_attempts[existing]
                if (
                    item.id != attempt.id
                    and item.evaluator_version_id == attempt.evaluator_version_id
                    and item.attempt_no == attempt.attempt_no
                ):
                    raise RepositoryError("evaluation attempt number is already allocated")
            if attempt.id not in self.evaluation_attempts:
                self.evaluation_attempt_order.setdefault(attempt.evaluation_batch_id, []).append(
                    attempt.id
                )
            self.evaluation_attempts[attempt.id] = attempt

    def allocate_evaluation_attempt(
        self,
        *,
        batch_id: str,
        evaluator_version_id: str,
    ) -> EvaluationAttempt:
        with self._lock:
            if batch_id not in self.batches:
                raise RepositoryError("evaluation attempt references an unknown batch")
            attempt_no = (
                max(
                    (
                        item.attempt_no
                        for item in self.evaluation_attempts.values()
                        if item.evaluation_batch_id == batch_id
                        and item.evaluator_version_id == evaluator_version_id
                    ),
                    default=0,
                )
                + 1
            )
            attempt = EvaluationAttempt(
                evaluation_batch_id=batch_id,
                evaluator_version_id=evaluator_version_id,
                attempt_no=attempt_no,
            )
            self.save_evaluation_attempt(attempt)
            return attempt

    def list_evaluation_attempts(self, batch_id: str) -> list[EvaluationAttempt]:
        with self._lock:
            return [
                self.evaluation_attempts[attempt_id]
                for attempt_id in self.evaluation_attempt_order.get(batch_id, [])
            ]

    def commit_evaluation_results(
        self,
        batch: EvaluationBatch,
        results: list[EvaluationResult],
    ) -> list[EvaluationResult]:
        with self._lock:
            if batch.id not in self.batches:
                self.start_evaluation_batch(batch)
            if any(result.evaluation_batch_id != batch.id for result in results):
                raise RepositoryError("all results must belong to the batch")
            existing_results = self.results.get(batch.id, [])
            if existing_results:
                return existing_results
            self.results[batch.id] = results
            self.batches[batch.id] = batch
            return results

    def complete_claim(self, claim: TrialClaim, trial: Trial) -> None:
        with self._lock:
            self._validate_claim(claim)
            current = self.trials[trial.id]
            current.status = trial.status
            current.error = trial.error
            current.evaluation_batch_id = trial.evaluation_batch_id
            current.active_attempt_id = None
            attempt = self.attempts[claim.attempt.id]
            attempt.finished_at = trial_error_time(attempt)
            attempt.status = _attempt_status_for_trial(trial.status)
            self._outbox[trial.id] = "DONE"
            self._claims.pop(trial.id, None)

    def retry_claim(self, claim: TrialClaim, error: Any) -> bool:
        with self._lock:
            self._validate_claim(claim)
            attempt = self.attempts[claim.attempt.id]
            attempt.status = AttemptStatus.LOST
            attempt.error = error
            claim.trial.status = TrialStatus.PENDING
            claim.trial.active_attempt_id = None
            self._outbox[claim.trial.id] = "READY"
            self._claims.pop(claim.trial.id, None)
            return True

    def cancel_run(self, run_id: str) -> int:
        with self._lock:
            run = self._get(self.runs, run_id, "run")
            if run.status == RunStatus.CANCELLED:
                return 0
            if run.status not in {RunStatus.QUEUED, RunStatus.RUNNING}:
                raise StateConflictError(f"run in {run.status.value} state cannot be cancelled")
            run.status = RunStatus.CANCELLED
            cancelled = 0
            for trial in self.list_trials(run_id):
                if trial.status in {
                    TrialStatus.COMPLETED,
                    TrialStatus.COMPLETED_WITH_ERRORS,
                    TrialStatus.TARGET_FAILED,
                    TrialStatus.PLATFORM_FAILED,
                    TrialStatus.CANCELLED,
                }:
                    continue
                if trial.status == TrialStatus.PENDING:
                    trial.status = TrialStatus.CANCELLED
                    self._outbox[trial.id] = "DONE"
                    cancelled += 1
            return cancelled

    def get_batch(self, batch_id: str) -> EvaluationBatch:
        return self._get(self.batches, batch_id, "evaluation batch")

    def list_batches(self, execution_result_id: str) -> list[EvaluationBatch]:
        with self._lock:
            return [
                self.batches[batch_id] for batch_id in self.batch_order.get(execution_result_id, [])
            ]

    def get_main_batch_for_trial(self, trial_id: str) -> EvaluationBatch | None:
        with self._lock:
            return next(
                (
                    batch
                    for batch in self.batches.values()
                    if batch.trial_id == trial_id and batch.kind == EvaluationBatchKind.MAIN
                ),
                None,
            )

    def list_results(self, batch_id: str) -> list[EvaluationResult]:
        with self._lock:
            return list(self.results.get(batch_id, []))

    def save_trial(self, trial: Trial) -> None:
        with self._lock:
            self.trials[trial.id] = trial

    def save_run(self, run: EvaluationRun) -> None:
        with self._lock:
            self.runs[run.id] = run

    def save_summary(self, summary: RunSummary) -> None:
        with self._lock:
            self.summaries[summary.run_id] = summary

    def get_summary(self, run_id: str) -> RunSummary:
        return self._get(self.summaries, run_id, "run summary")

    def dump_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "telemetryVersion": 2,
                "datasets": {
                    key: value.model_dump(mode="json") for key, value in self.datasets.items()
                },
                "benchmarks": {
                    key: value.model_dump(mode="json") for key, value in self.benchmarks.items()
                },
                "targets": {
                    key: value.model_dump(mode="json") for key, value in self.targets.items()
                },
                "runs": {key: value.model_dump(mode="json") for key, value in self.runs.items()},
                "trials": {
                    key: value.model_dump(mode="json") for key, value in self.trials.items()
                },
                "trialOrder": self.trial_order,
                "attempts": {
                    key: value.model_dump(mode="json") for key, value in self.attempts.items()
                },
                "executions": {
                    key: value.model_dump(mode="json") for key, value in self.executions.items()
                },
                "executionByTrial": self.execution_by_trial,
                "batches": {
                    key: value.model_dump(mode="json") for key, value in self.batches.items()
                },
                "batchOrder": self.batch_order,
                "evaluationAttempts": {
                    key: value.model_dump(mode="json")
                    for key, value in self.evaluation_attempts.items()
                },
                "evaluationAttemptOrder": self.evaluation_attempt_order,
                "results": {
                    key: [result.model_dump(mode="json") for result in values]
                    for key, values in self.results.items()
                },
                "summaries": {
                    key: value.model_dump(mode="json") for key, value in self.summaries.items()
                },
                "attemptNumbers": self._attempt_numbers,
                "fencingTokens": self._fencing_tokens,
            }

    @classmethod
    def load_state(cls, state: dict[str, Any]) -> InMemoryRepository:
        repository = cls()
        repository.datasets = {
            key: DatasetVersion.model_validate(value)
            for key, value in state.get("datasets", {}).items()
        }
        repository.benchmarks = {
            key: BenchmarkVersion.model_validate(value)
            for key, value in state.get("benchmarks", {}).items()
        }
        repository.targets = {
            key: TargetVersion.model_validate(value)
            for key, value in state.get("targets", {}).items()
        }
        repository.runs = {
            key: EvaluationRun.model_validate(value) for key, value in state.get("runs", {}).items()
        }
        repository.trials = {
            key: Trial.model_validate(value) for key, value in state.get("trials", {}).items()
        }
        repository.trial_order = state.get("trialOrder", {})
        repository.attempts = {
            key: Attempt.model_validate(value) for key, value in state.get("attempts", {}).items()
        }
        repository.executions = {
            key: ExecutionResult.model_validate(value)
            for key, value in state.get("executions", {}).items()
        }
        repository.execution_by_trial = state.get("executionByTrial", {})
        repository.batches = {
            key: EvaluationBatch.model_validate(value)
            for key, value in state.get("batches", {}).items()
        }
        repository.batch_order = state.get("batchOrder", {})
        repository.evaluation_attempts = {
            key: EvaluationAttempt.model_validate(value)
            for key, value in state.get("evaluationAttempts", {}).items()
        }
        repository.evaluation_attempt_order = state.get("evaluationAttemptOrder", {})
        repository.results = {
            key: [EvaluationResult.model_validate(value) for value in values]
            for key, values in state.get("results", {}).items()
        }
        if state.get("telemetryVersion", 1) < 2:
            for results in repository.results.values():
                for result in results:
                    result.usage = result.usage.without_legacy_zeros()
        repository.summaries = {
            key: RunSummary.from_storage(value)
            for key, value in state.get("summaries", {}).items()
        }
        repository._attempt_numbers = state.get("attemptNumbers", {})
        repository._fencing_tokens = state.get("fencingTokens", {})
        for trial in repository.trials.values():
            if trial.status == TrialStatus.RUNNING:
                trial.status = TrialStatus.PENDING
                trial.active_attempt_id = None
            if trial.status == TrialStatus.PENDING:
                repository._outbox[trial.id] = "READY"
        for attempt in repository.attempts.values():
            if attempt.status == AttemptStatus.RUNNING:
                attempt.status = AttemptStatus.LOST
        return repository

    def _validate_claim(self, claim: TrialClaim) -> _ClaimState:
        state = self._claims.get(claim.trial.id)
        if state is None:
            raise LeaseError("claim is no longer active")
        if (
            state.claim.lease_token != claim.lease_token
            or state.claim.fencing_token != claim.fencing_token
            or state.claim.attempt.id != claim.attempt.id
        ):
            raise LeaseError("fencing token mismatch")
        if time.monotonic() >= state.expires_at:
            raise LeaseError("lease has expired")
        return state

    def _apply_execution_status(self, claim: TrialClaim, execution: ExecutionResult) -> None:
        attempt = self.attempts[claim.attempt.id]
        if execution.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.PARTIAL}:
            attempt.status = AttemptStatus.SUCCEEDED
            claim.trial.status = TrialStatus.EXECUTED
        elif execution.status == ExecutionStatus.TARGET_FAILED:
            attempt.status = AttemptStatus.TARGET_FAILED
            claim.trial.status = TrialStatus.TARGET_FAILED
        elif execution.status == ExecutionStatus.PLATFORM_FAILED:
            attempt.status = AttemptStatus.PLATFORM_FAILED
            claim.trial.status = TrialStatus.PLATFORM_FAILED
        elif execution.status == ExecutionStatus.TIMED_OUT:
            attempt.status = AttemptStatus.TIMED_OUT
            claim.trial.status = TrialStatus.TIMED_OUT
        elif execution.status == ExecutionStatus.CANCELLED:
            attempt.status = AttemptStatus.CANCELLED
            claim.trial.status = TrialStatus.CANCELLED
        claim.trial.error = execution.error

    @staticmethod
    def _get(mapping: dict[str, Any], key: str, label: str) -> Any:
        try:
            return mapping[key]
        except KeyError as exc:
            raise RepositoryError(f"{label} {key!r} not found") from exc


def trial_error_time(_: Attempt):
    from evalhub.domain.models import utc_now

    return utc_now()


def _attempt_status_for_trial(status: TrialStatus) -> AttemptStatus:
    return {
        TrialStatus.COMPLETED: AttemptStatus.SUCCEEDED,
        TrialStatus.COMPLETED_WITH_ERRORS: AttemptStatus.SUCCEEDED,
        TrialStatus.INCOMPLETE: AttemptStatus.SUCCEEDED,
        TrialStatus.TARGET_FAILED: AttemptStatus.TARGET_FAILED,
        TrialStatus.PLATFORM_FAILED: AttemptStatus.PLATFORM_FAILED,
        TrialStatus.TIMED_OUT: AttemptStatus.TIMED_OUT,
        TrialStatus.CANCELLED: AttemptStatus.CANCELLED,
    }.get(status, AttemptStatus.LOST)
