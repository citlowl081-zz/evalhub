from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, TypeVar

from evalhub.domain.models import (
    Attempt,
    BenchmarkVersion,
    DatasetVersion,
    EvaluationAttempt,
    EvaluationBatch,
    EvaluationResult,
    EvaluationRun,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    JudgeRequest,
    JudgeResponse,
    RunSummary,
    TargetInput,
    TargetObservation,
    TargetVersion,
    TestCase,
    ToolExecutionOutcome,
    Trial,
)


@dataclass(slots=True)
class TargetRuntime:
    """Non-serializable dependencies available only inside the worker."""

    environment: Environment | None = None
    timeout_seconds: float = 30.0
    seed: int = 0
    trace_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class EvaluationRuntime:
    timeout_seconds: float = 30.0
    judge_provider: JudgeProvider | None = None


@dataclass(slots=True)
class TrialClaim:
    trial: Trial
    attempt: Attempt
    lease_token: str
    fencing_token: int


@dataclass(slots=True)
class TargetExecutionRequest:
    """Serializable request passed to a TargetAdapter.

    It intentionally contains only TargetInput and versioned target config.
    """

    run_id: str
    trial_id: str
    attempt_id: str
    target_version: TargetVersion
    target_input: TargetInput


class TargetAdapter(Protocol):
    name: str

    def validate_config(self, config: dict[str, Any]) -> list[str]: ...

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation: ...


class Evaluator(Protocol):
    name: str
    version: EvaluatorVersion

    def applies_to(self, case: TestCase) -> bool: ...

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput: ...


class JudgeProvider(Protocol):
    name: str

    async def invoke(self, request: JudgeRequest, runtime: EvaluationRuntime) -> JudgeResponse: ...


class Collector(Protocol):
    def collect(
        self,
        *,
        attempt_id: str,
        target_input: TargetInput,
        observation: TargetObservation,
    ) -> ExecutionResult: ...


class Aggregator(Protocol):
    def aggregate(
        self,
        *,
        run: EvaluationRun,
        trials: list[Trial],
        executions: list[ExecutionResult],
        batches: list[EvaluationBatch],
        results: list[EvaluationResult],
    ) -> RunSummary: ...


class Environment(Protocol):
    async def initialize(self, initialization: dict[str, Any]) -> None: ...

    async def reset(self) -> None: ...

    async def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> ToolExecutionOutcome: ...

    async def snapshot(self) -> dict[str, Any]: ...

    async def destroy(self) -> None: ...


class SecretResolver(Protocol):
    def resolve(self, secret_ref: str) -> str: ...


T = TypeVar("T")


class PluginRegistry(Protocol):
    def register(self, kind: str, name: str, plugin: T) -> None: ...

    def get(self, kind: str, name: str) -> T: ...

    def list(self, kind: str) -> list[str]: ...


class Repository(Protocol):
    def save_dataset(self, dataset: DatasetVersion) -> None: ...

    def get_dataset(self, dataset_version_id: str) -> DatasetVersion: ...

    def save_benchmark(self, benchmark: BenchmarkVersion) -> None: ...

    def get_benchmark(self, benchmark_version_id: str) -> BenchmarkVersion: ...

    def save_target(self, target: TargetVersion) -> None: ...

    def get_target(self, target_version_id: str) -> TargetVersion: ...

    def save_evaluator(self, evaluator: EvaluatorVersion) -> None: ...

    def get_evaluator(self, evaluator_version_id: str) -> EvaluatorVersion: ...

    def create_run(self, run: EvaluationRun, trials: list[Trial]) -> None: ...

    def get_run(self, run_id: str) -> EvaluationRun: ...

    def list_trials(self, run_id: str) -> list[Trial]: ...

    def claim_next_trial(
        self,
        *,
        run_id: str,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim | None: ...

    def claim_trial(
        self,
        *,
        trial_id: str,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim | None: ...

    def heartbeat(self, claim: TrialClaim, lease_seconds: float) -> bool: ...

    def commit_execution(self, claim: TrialClaim, execution: ExecutionResult) -> None: ...

    def get_execution(self, execution_result_id: str) -> ExecutionResult: ...

    def start_evaluation_batch(self, batch: EvaluationBatch) -> EvaluationBatch: ...

    def save_evaluation_attempt(self, attempt: EvaluationAttempt) -> None: ...

    def allocate_evaluation_attempt(
        self,
        *,
        batch_id: str,
        evaluator_version_id: str,
    ) -> EvaluationAttempt: ...

    def list_evaluation_attempts(self, batch_id: str) -> list[EvaluationAttempt]: ...

    def commit_evaluation_results(
        self,
        batch: EvaluationBatch,
        results: list[EvaluationResult],
    ) -> list[EvaluationResult]: ...

    def complete_claim(self, claim: TrialClaim, trial: Trial) -> None: ...

    def retry_claim(self, claim: TrialClaim, error: Any) -> bool: ...

    def cancel_run(self, run_id: str) -> int: ...

    def list_pending_outbox(self, run_id: str) -> list[str]: ...

    def get_batch(self, batch_id: str) -> EvaluationBatch: ...

    def list_batches(self, execution_result_id: str) -> list[EvaluationBatch]: ...

    def get_main_batch_for_trial(self, trial_id: str) -> EvaluationBatch | None: ...

    def list_results(self, batch_id: str) -> list[EvaluationResult]: ...

    def save_trial(self, trial: Trial) -> None: ...

    def save_run(self, run: EvaluationRun) -> None: ...

    def save_summary(self, summary: RunSummary) -> None: ...

    def get_summary(self, run_id: str) -> RunSummary: ...

    def dump_state(self) -> dict[str, Any]: ...

    @classmethod
    def load_state(cls, state: dict[str, Any]) -> Repository: ...


class ArtifactWriter(Protocol):
    async def write_json(self, kind: str, payload: dict[str, Any]) -> str: ...


@dataclass(slots=True)
class Clock:
    now: datetime | None = None
