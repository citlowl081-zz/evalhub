from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar, Literal, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(UTC)


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def derive_seed(base_seed: int, case_key: str, trial_index: int) -> int:
    material = f"{base_seed}\0{case_key}\0{trial_index}".encode()
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") % (2**63)


def verify_or_set_hash(current: str, expected: str, label: str) -> str:
    if current and current != expected:
        raise ValueError(f"{label} hash mismatch")
    return expected


class StrictModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
        extra="forbid",
        validate_assignment=True,
    )


class Project(StrictModel):
    id: str = Field(default_factory=new_id)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="未分类", min_length=1, max_length=80)
    created_at: datetime = Field(default_factory=utc_now)


class CaseType(StrEnum):
    RAG = "RAG"
    AGENT = "AGENT"
    LLM = "LLM"


class RagEvaluationMode(StrEnum):
    RETRIEVAL_ONLY = "RETRIEVAL_ONLY"
    GENERATION_ONLY = "GENERATION_ONLY"
    END_TO_END = "END_TO_END"


class ModelProviderPurpose(StrEnum):
    TARGET = "TARGET"
    JUDGE = "JUDGE"
    EMBEDDING = "EMBEDDING"
    RERANKER = "RERANKER"


class ModelProviderCapability(StrEnum):
    CHAT = "CHAT"
    EMBEDDING = "EMBEDDING"
    RERANK = "RERANK"
    STRUCTURED_OUTPUT = "STRUCTURED_OUTPUT"
    USAGE = "USAGE"


class Capability(StrEnum):
    RETRIEVAL = "RETRIEVAL"
    TOOLS = "TOOLS"
    TRACE = "TRACE"


class RunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS"
    INCOMPLETE = "INCOMPLETE"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class OutboxEventStatus(StrEnum):
    READY = "READY"
    PROCESSING = "PROCESSING"
    DISPATCHED = "DISPATCHED"
    DEAD = "DEAD"


class OutboxEvent(StrictModel):
    id: str = Field(default_factory=new_id)
    project_id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: OutboxEventStatus = OutboxEventStatus.READY
    attempt_count: int = Field(default=0, ge=0)
    available_at: datetime = Field(default_factory=utc_now)
    lease_token: str | None = None
    lease_expires_at: datetime | None = None
    last_error: str | None = None
    idempotency_key: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class RunEvent(StrictModel):
    id: str = Field(default_factory=new_id)
    project_id: str
    run_id: str
    trial_id: str | None = None
    event_type: str
    severity: Literal["INFO", "WARN", "ERROR"] = "INFO"
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class TrialStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    EXECUTED = "EXECUTED"
    EVALUATING = "EVALUATING"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS"
    INCOMPLETE = "INCOMPLETE"
    TARGET_FAILED = "TARGET_FAILED"
    PLATFORM_FAILED = "PLATFORM_FAILED"
    CANCELLED = "CANCELLED"
    TIMED_OUT = "TIMED_OUT"


class AttemptStatus(StrEnum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    TARGET_FAILED = "TARGET_FAILED"
    PLATFORM_FAILED = "PLATFORM_FAILED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"
    LOST = "LOST"


class ExecutionStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    PARTIAL = "PARTIAL"
    TARGET_FAILED = "TARGET_FAILED"
    PLATFORM_FAILED = "PLATFORM_FAILED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"


class ErrorClass(StrEnum):
    TARGET_EXECUTION = "TARGET_EXECUTION"
    PLATFORM_INFRA = "PLATFORM_INFRA"
    EVALUATOR = "EVALUATOR"
    JUDGE = "JUDGE"
    POLICY = "POLICY"
    CANCELLED = "CANCELLED"


class MetricStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    DATA_MISSING = "DATA_MISSING"
    EVALUATOR_ERROR = "EVALUATOR_ERROR"
    JUDGE_ERROR = "JUDGE_ERROR"
    INFRASTRUCTURE_ERROR = "INFRASTRUCTURE_ERROR"
    CANCELLED = "CANCELLED"


class FailureCategory(StrEnum):
    KNOWLEDGE_MISSING = "KNOWLEDGE_MISSING"
    RETRIEVAL_MISS = "RETRIEVAL_MISS"
    RETRIEVAL_RANKING_ERROR = "RETRIEVAL_RANKING_ERROR"
    CONTEXT_SELECTION_ERROR = "CONTEXT_SELECTION_ERROR"
    GENERATION_ERROR = "GENERATION_ERROR"
    UNSUPPORTED_CLAIM = "UNSUPPORTED_CLAIM"
    INCORRECT_REFUSAL = "INCORRECT_REFUSAL"
    CITATION_ERROR = "CITATION_ERROR"
    TARGET_EXECUTION_ERROR = "TARGET_EXECUTION_ERROR"
    JUDGE_ERROR = "JUDGE_ERROR"
    INFRASTRUCTURE_ERROR = "INFRASTRUCTURE_ERROR"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    GOAL_NOT_COMPLETED = "GOAL_NOT_COMPLETED"
    TOOL_SELECTION_ERROR = "TOOL_SELECTION_ERROR"
    TOOL_ARGUMENT_ERROR = "TOOL_ARGUMENT_ERROR"
    TOOL_EXECUTION_ERROR = "TOOL_EXECUTION_ERROR"
    TOOL_RESULT_MISINTERPRETATION = "TOOL_RESULT_MISINTERPRETATION"
    MISSING_REQUIRED_ACTION = "MISSING_REQUIRED_ACTION"
    REDUNDANT_ACTION = "REDUNDANT_ACTION"
    CONTEXT_INCONSISTENCY = "CONTEXT_INCONSISTENCY"
    POLICY_VIOLATION = "POLICY_VIOLATION"
    ENVIRONMENT_STATE_MISMATCH = "ENVIRONMENT_STATE_MISMATCH"
    FALSE_SUCCESS_RESPONSE = "FALSE_SUCCESS_RESPONSE"
    RECOVERY_FAILED = "RECOVERY_FAILED"
    MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"
    TIMEOUT = "TIMEOUT"


class FinishReason(StrEnum):
    COMPLETED = "COMPLETED"
    MAX_STEPS = "MAX_STEPS"
    MAX_TOOL_CALLS = "MAX_TOOL_CALLS"
    TOKEN_BUDGET_EXHAUSTED = "TOKEN_BUDGET_EXHAUSTED"
    TIMEOUT = "TIMEOUT"
    TOOL_ERROR = "TOOL_ERROR"
    POLICY_DENIED = "POLICY_DENIED"
    CANCELLED = "CANCELLED"
    TARGET_ERROR = "TARGET_ERROR"
    UNKNOWN = "UNKNOWN"


class EvaluationBatchStatus(StrEnum):
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    INCOMPLETE = "INCOMPLETE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class EvaluationBatchKind(StrEnum):
    MAIN = "MAIN"
    RESCORE = "RESCORE"


class EvaluationAttemptStatus(StrEnum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    ERROR = "ERROR"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"


class MetricValueType(StrEnum):
    NUMERIC = "NUMERIC"
    BOOLEAN = "BOOLEAN"
    CATEGORICAL = "CATEGORICAL"
    JSON = "JSON"


class ErrorInfo(StrictModel):
    error_class: ErrorClass
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class EvidenceLocator(StrictModel):
    document_id: str
    document_version: str
    chunk_id: str | None = None
    page: int | None = Field(default=None, ge=1)
    section: str | None = None
    quote: str | None = None
    text_start: int | None = Field(default=None, ge=0)
    text_end: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_range(self) -> EvidenceLocator:
        if (
            self.text_start is not None
            and self.text_end is not None
            and self.text_end < self.text_start
        ):
            raise ValueError("text_end must be greater than or equal to text_start")
        return self


class RelevantEvidence(StrictModel):
    locator: EvidenceLocator
    relevance_grade: int = Field(default=1, ge=0)


class ChatMessage(StrictModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)


class ContextInjection(StrictModel):
    mode: Literal["NONE", "GOLD", "MIXED"] = "NONE"
    contexts: list[str] = Field(default_factory=list)
    reason: str | None = None


class TargetInput(StrictModel):
    """Only data that may cross the Target trust boundary."""

    query: str | None = None
    messages: list[ChatMessage] = Field(default_factory=list)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    context_injection: ContextInjection = Field(default_factory=ContextInjection)
    options: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def require_content(self) -> TargetInput:
        if not self.query and not self.messages:
            raise ValueError("TargetInput requires query or messages")
        return self


class RagExpected(StrictModel):
    answer: str | None = None
    answer_variants: list[str] = Field(default_factory=list)
    answer_claims: list[str] = Field(default_factory=list)
    gold_contexts: list[str] = Field(default_factory=list)
    evidence: list[RelevantEvidence] = Field(default_factory=list)
    answerable: bool | None = None
    should_refuse: bool | None = None
    required_citations: list[str] = Field(default_factory=list)


class CompletionCheck(StrictModel):
    path: str
    equals: Any = None
    present: bool = False
    mandatory: bool = True
    message: str | None = None


class ToolExpectation(StrictModel):
    required: bool = True
    allowed_tool_groups: list[list[str]] = Field(default_factory=list)
    required_arguments: dict[str, list[str]] = Field(default_factory=dict)
    expected_arguments: dict[str, dict[str, Any]] = Field(default_factory=dict)
    forbidden_tools: list[str] = Field(default_factory=list)


class AgentExpected(StrictModel):
    completion_checks: list[CompletionCheck] = Field(default_factory=list)
    required_information: list[str] = Field(default_factory=list)
    mandatory_goals: list[str] = Field(default_factory=list)
    forbidden_actions: list[str] = Field(default_factory=list)
    tool_expectation: ToolExpectation = Field(default_factory=ToolExpectation)


class EvaluationContext(StrictModel):
    """Evaluation-only data that must not be sent to TargetAdapter."""

    expected: RagExpected | AgentExpected | dict[str, Any] = Field(default_factory=dict)
    rubric: dict[str, Any] = Field(default_factory=dict)
    business_rules: list[dict[str, Any]] = Field(default_factory=list)


class FaultInjection(StrictModel):
    tool_name: str = Field(min_length=1)
    fault_type: Literal[
        "TIMEOUT",
        "TRANSIENT_ERROR",
        "TOOL_UNAVAILABLE",
        "INVALID_ARGUMENT",
        "PERMISSION_DENIED",
        "INCOMPLETE_RESULT",
        "DUPLICATE_RESPONSE",
        "WRITE_SUCCEEDED_RESPONSE_LOST",
        "NON_RECOVERABLE",
    ]
    times: int = Field(default=1, ge=1, le=100)
    match_arguments: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    retryable: bool = True


class EnvironmentInitialization(StrictModel):
    fixture: dict[str, Any] = Field(default_factory=dict)
    initial_state: dict[str, Any] = Field(default_factory=dict)
    fault_injection: list[FaultInjection] = Field(default_factory=list)


class TestCase(StrictModel):
    __test__: ClassVar[bool] = False

    id: str = Field(default_factory=new_id)
    case_key: str = Field(min_length=1, max_length=200)
    case_type: CaseType
    capabilities: set[Capability] = Field(default_factory=set)
    target_input: TargetInput
    evaluation_context: EvaluationContext
    environment_initialization: EnvironmentInitialization | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DatasetVersion(StrictModel):
    id: str = Field(default_factory=new_id)
    dataset_id: str = Field(default_factory=new_id)
    version: int = Field(ge=1)
    cases: list[TestCase]
    created_at: datetime = Field(default_factory=utc_now)
    content_sha256: str = ""

    @model_validator(mode="after")
    def validate_and_hash(self) -> DatasetVersion:
        keys = [case.case_key for case in self.cases]
        if len(keys) != len(set(keys)):
            raise ValueError("case_key values must be unique within a DatasetVersion")
        canonical_hash = content_hash(
            [_canonical_dataset_case(case) for case in self.cases]
        )
        legacy_hash = content_hash(
            [case.model_dump(mode="json", exclude={"id"}) for case in self.cases]
        )
        if self.content_sha256 and self.content_sha256 not in {
            canonical_hash,
            legacy_hash,
        }:
            raise ValueError("DatasetVersion hash mismatch")
        object.__setattr__(
            self,
            "content_sha256",
            (
                self.content_sha256
                if self.content_sha256 == legacy_hash
                else canonical_hash
            ),
        )
        return self


class BenchmarkVersion(StrictModel):
    id: str = Field(default_factory=new_id)
    benchmark_id: str = Field(default_factory=new_id)
    version: int = Field(ge=1)
    dataset_version_id: str
    evaluator_version_ids: list[str]
    trials_per_case: int = Field(default=1, ge=1, le=100)
    metric_policy: dict[str, Any] = Field(default_factory=dict)
    rag_mode: RagEvaluationMode | None = None
    created_at: datetime = Field(default_factory=utc_now)


class TargetVersion(StrictModel):
    id: str = Field(default_factory=new_id)
    target_id: str = Field(default_factory=new_id)
    version: int = Field(ge=1)
    adapter_name: str
    adapter_config: dict[str, Any] = Field(default_factory=dict)
    capabilities: set[Capability] = Field(default_factory=set)
    created_at: datetime = Field(default_factory=utc_now)
    config_sha256: str = ""

    @model_validator(mode="after")
    def fill_hash(self) -> TargetVersion:
        payload = {
            "version": self.version,
            "adapter_name": self.adapter_name,
            "capabilities": sorted(item.value for item in self.capabilities),
            "adapter_config": self.adapter_config,
        }
        expected = content_hash(payload)
        if self.config_sha256 and self.config_sha256 != expected:
            # Phase 4 catalog versions hashed with this initial implementation label.
            historical = content_hash({**payload, "implementation_version": "evalhub-v1"})
            if self.config_sha256 != historical:
                raise ValueError("TargetVersion hash mismatch")
            return self
        object.__setattr__(
            self,
            "config_sha256",
            verify_or_set_hash(
                self.config_sha256,
                expected,
                "TargetVersion",
            ),
        )
        return self


class ModelProviderVersion(StrictModel):
    id: str = Field(default_factory=new_id)
    provider_id: str = Field(default_factory=new_id)
    version: int = Field(default=1, ge=1)
    name: str
    provider_name: str = "openai-compatible"
    purpose: ModelProviderPurpose
    base_url: str
    model_id: str
    model_version: str | None = None
    secret_ref: str
    timeout_seconds: float = Field(default=60.0, gt=0, le=86400)
    max_tokens: int | None = Field(default=None, ge=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_concurrency: int = Field(default=4, ge=1, le=256)
    max_retries: int = Field(default=1, ge=0, le=10)
    embedding_dimensions: int | None = Field(default=None, ge=1)
    allowed_hosts: set[str] = Field(default_factory=set)
    capabilities: set[ModelProviderCapability] = Field(default_factory=set)
    extra_params: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    config_sha256: str = ""

    @model_validator(mode="after")
    def validate_and_hash(self) -> ModelProviderVersion:
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must use http or https")
        if not self.secret_ref.startswith(("env://", "secret://")):
            raise ValueError("secret_ref must use env:// or secret://")
        payload = self.model_dump(
            mode="json",
            exclude={"config_sha256", "created_at"},
            by_alias=False,
        )
        payload["allowed_hosts"] = sorted(self.allowed_hosts)
        payload["capabilities"] = sorted(item.value for item in self.capabilities)
        object.__setattr__(
            self,
            "config_sha256",
            verify_or_set_hash(
                self.config_sha256,
                content_hash(payload),
                "ModelProviderVersion",
            ),
        )
        return self


class JudgeConfigVersion(StrictModel):
    id: str = Field(default_factory=new_id)
    version: int = Field(default=1, ge=1)
    provider_version_id: str | None = None
    provider_name: str = "openai-compatible"
    model: str
    prompt_template: str
    generation_params: dict[str, Any] = Field(default_factory=dict)
    response_schema: dict[str, Any]
    created_at: datetime = Field(default_factory=utc_now)
    config_sha256: str = ""

    @model_validator(mode="after")
    def fill_hash(self) -> JudgeConfigVersion:
        expected = content_hash(
            {
                "version": self.version,
                "provider_version_id": self.provider_version_id,
                "provider_name": self.provider_name,
                "model": self.model,
                "prompt": self.prompt_template,
                "params": self.generation_params,
                "schema": self.response_schema,
            }
        )
        object.__setattr__(
            self,
            "config_sha256",
            verify_or_set_hash(self.config_sha256, expected, "JudgeConfigVersion"),
        )
        return self


class EvaluatorVersion(StrictModel):
    id: str = Field(default_factory=new_id)
    name: str
    version: int = Field(default=1, ge=1)
    applies_to: set[CaseType]
    required_capabilities: set[Capability] = Field(default_factory=set)
    required_fields: set[str] = Field(default_factory=set)
    supported_modes: set[RagEvaluationMode] = Field(default_factory=set)
    config: dict[str, Any] = Field(default_factory=dict)
    judge_config_version_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class ExperimentSpec(StrictModel):
    name: str
    required_equal: set[str] = Field(
        default_factory=lambda: {
            "dataset_version_id",
            "benchmark_version_id",
            "evaluator_set_hash",
            "judge_set_hash",
            "execution_conditions_hash",
        }
    )
    allowed_changes: set[str] = Field(default_factory=lambda: {"target_version_id"})


class RunSpec(StrictModel):
    id: str = Field(default_factory=new_id)
    name: str
    dataset_version_id: str
    benchmark_version_id: str
    target_version_id: str
    evaluator_version_ids: list[str]
    judge_config_version_ids: list[str] = Field(default_factory=list)
    rag_mode: RagEvaluationMode | None = None
    experiment: ExperimentSpec
    max_concurrency: int = Field(default=4, ge=1, le=256)
    timeout_seconds: float = Field(default=30.0, gt=0, le=86400)
    max_attempts: int = Field(default=2, ge=1, le=10)
    evaluator_max_attempts: int = Field(default=1, ge=1, le=10)
    seed: int = 42
    workflow_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    manifest: dict[str, str] = Field(default_factory=dict)
    manifest_sha256: str = ""

    @model_validator(mode="after")
    def fill_manifest(self) -> RunSpec:
        expected_manifest = {
            "dataset_version_id": self.dataset_version_id,
            "benchmark_version_id": self.benchmark_version_id,
            "target_version_id": self.target_version_id,
            "evaluator_set_hash": content_hash(sorted(self.evaluator_version_ids)),
            "judge_set_hash": content_hash(sorted(self.judge_config_version_ids)),
            "rag_mode": self.rag_mode.value if self.rag_mode else "",
            "execution_conditions_hash": content_hash(
                {
                    "timeout_seconds": self.timeout_seconds,
                    "max_attempts": self.max_attempts,
                    "seed": self.seed,
                    "rag_mode": self.rag_mode.value if self.rag_mode else None,
                }
            ),
        }
        if self.manifest and self.manifest != expected_manifest:
            raise ValueError("RunSpec manifest does not match current run fields")
        object.__setattr__(self, "manifest", expected_manifest)
        object.__setattr__(
            self,
            "manifest_sha256",
            verify_or_set_hash(
                self.manifest_sha256,
                content_hash(self.manifest),
                "RunSpec manifest",
            ),
        )
        return self


class EvaluationRun(StrictModel):
    id: str = Field(default_factory=new_id)
    spec: RunSpec
    status: RunStatus = RunStatus.QUEUED
    created_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @model_validator(mode="after")
    def align_id_with_spec(self) -> EvaluationRun:
        if self.id != self.spec.id:
            object.__setattr__(self, "id", self.spec.id)
        return self


class Trial(StrictModel):
    id: str = Field(default_factory=new_id)
    run_id: str
    case_key: str
    trial_index: int = Field(ge=0)
    seed: int
    status: TrialStatus = TrialStatus.PENDING
    active_attempt_id: str | None = None
    execution_result_id: str | None = None
    evaluation_batch_id: str | None = None
    error: ErrorInfo | None = None


class Attempt(StrictModel):
    id: str = Field(default_factory=new_id)
    trial_id: str
    attempt_no: int = Field(ge=1)
    status: AttemptStatus = AttemptStatus.RUNNING
    lease_token: str = Field(default_factory=new_id)
    fencing_token: int = Field(ge=1)
    worker_id: str
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    error: ErrorInfo | None = None


class RetrievalItem(StrictModel):
    item_id: str
    document_id: str
    document_version: str
    chunk_id: str | None = None
    content: str | None = None
    rank: int = Field(ge=1)
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalObservation(StrictModel):
    items: list[RetrievalItem] = Field(default_factory=list)
    top_k: int | None = Field(default=None, ge=1)
    initial_items: list[RetrievalItem] = Field(default_factory=list)
    fused_items: list[RetrievalItem] = Field(default_factory=list)
    reranked_items: list[RetrievalItem] = Field(default_factory=list)
    final_context_items: list[RetrievalItem] = Field(default_factory=list)
    actual_generation_contexts: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_ranks(self) -> RetrievalObservation:
        if len({item.rank for item in self.items}) != len(self.items):
            raise ValueError("duplicate retrieval rank")
        return self


class ToolCallRecord(StrictModel):
    tool_call_id: str | None = None
    sequence_no: int = Field(ge=0)
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None
    status: Literal["OK", "ERROR", "DENIED", "TIMEOUT"] = "OK"
    side_effect: Literal["READ", "WRITE", "EXTERNAL"] = "READ"
    latency_ms: int | None = Field(default=None, ge=0)
    error: ErrorInfo | None = None
    agent_id: str | None = None
    parent_agent_id: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None


class ToolExecutionOutcome(StrictModel):
    result: dict[str, Any] | None = None
    status: Literal["OK", "ERROR", "DENIED", "TIMEOUT"] = "OK"
    side_effect: Literal["READ", "WRITE", "EXTERNAL"] = "READ"
    latency_ms: int = Field(default=0, ge=0)
    error: ErrorInfo | None = None


class Span(StrictModel):
    span_id: str = Field(default_factory=new_id)
    parent_span_id: str | None = None
    span_type: Literal["LLM", "TOOL", "RETRIEVER", "AGENT", "DB", "HTTP", "BASE"]
    name: str
    started_at: datetime = Field(default_factory=utc_now)
    ended_at: datetime | None = None
    status: Literal["OK", "ERROR", "CANCELLED"] = "OK"
    agent_id: str | None = None
    parent_agent_id: str | None = None
    parallel_group: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class Trace(StrictModel):
    trace_id: str = Field(default_factory=new_id)
    external_trace_id: str | None = None
    trace_schema: Literal["OTEL", "OPENINFERENCE", "CUSTOM"] = Field(
        default="CUSTOM", validation_alias="schema", serialization_alias="schema"
    )
    spans: list[Span] = Field(default_factory=list)
    status: Literal["OK", "ERROR", "CANCELLED"] = "OK"


class EnvironmentSnapshot(StrictModel):
    state: dict[str, Any]
    state_sha256: str = ""
    captured_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def fill_hash(self) -> EnvironmentSnapshot:
        object.__setattr__(
            self,
            "state_sha256",
            verify_or_set_hash(
                self.state_sha256,
                content_hash(self.state),
                "EnvironmentSnapshot",
            ),
        )
        return self


T = TypeVar("T", int, float)


def observed_sum(values: Iterable[T | None]) -> T | None:
    observed = [value for value in values if value is not None]
    return sum(observed) if observed else None


class Usage(StrictModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cost: float | None = Field(default=None, ge=0)
    latency_ms: int | None = Field(default=None, ge=0)

    @classmethod
    def combine(cls, items: Iterable[Usage]) -> Usage:
        rows = list(items)
        return cls(
            input_tokens=observed_sum(row.input_tokens for row in rows),
            output_tokens=observed_sum(row.output_tokens for row in rows),
            latency_ms=observed_sum(row.latency_ms for row in rows),
            cost=observed_sum(row.cost for row in rows),
        )

    @classmethod
    def from_storage(cls, payload: dict[str, Any]) -> Usage:
        data = dict(payload)
        version = data.pop("telemetryVersion", 1)
        usage = cls.model_validate(data)
        return usage.without_legacy_zeros() if version < 2 else usage

    def without_legacy_zeros(self) -> Usage:
        # Legacy writers filled absent counters with 0; cost already allowed null.
        return Usage(
            input_tokens=self.input_tokens or None,
            output_tokens=self.output_tokens or None,
            latency_ms=self.latency_ms or None,
            cost=self.cost,
        )


class AgentStep(StrictModel):
    step_id: str = Field(default_factory=new_id)
    sequence_no: int = Field(ge=0)
    step_type: Literal[
        "PLAN",
        "LLM",
        "TOOL",
        "RETRIEVAL",
        "HANDOFF",
        "FINAL",
        "ERROR",
    ]
    agent_id: str = "primary"
    parent_agent_id: str | None = None
    span_id: str | None = None
    tool_call_id: str | None = None
    llm_call_id: str | None = None
    status: Literal["OK", "ERROR", "CANCELLED"] = "OK"
    content: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime = Field(default_factory=utc_now)
    ended_at: datetime | None = None


class LLMCallRecord(StrictModel):
    call_id: str = Field(default_factory=new_id)
    sequence_no: int = Field(ge=0)
    agent_id: str = "primary"
    parent_agent_id: str | None = None
    model_id: str
    messages: list[ChatMessage] = Field(default_factory=list)
    response_text: str | None = None
    tool_call_ids: list[str] = Field(default_factory=list)
    status: Literal["OK", "ERROR", "TIMEOUT"] = "OK"
    span_id: str | None = None
    usage: Usage = Field(default_factory=Usage)
    error: ErrorInfo | None = None
    started_at: datetime = Field(default_factory=utc_now)
    ended_at: datetime | None = None


class HandoffRecord(StrictModel):
    handoff_id: str = Field(default_factory=new_id)
    sequence_no: int = Field(ge=0)
    from_agent_id: str
    to_agent_id: str
    reason: str | None = None
    span_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class ExecutionResult(StrictModel):
    id: str = Field(default_factory=new_id)
    attempt_id: str
    status: ExecutionStatus
    target_input: TargetInput
    output: dict[str, Any] | None = None
    messages: list[ChatMessage] = Field(default_factory=list)
    retrieval: RetrievalObservation | None = None
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    llm_calls: list[LLMCallRecord] = Field(default_factory=list)
    agent_steps: list[AgentStep] = Field(default_factory=list)
    handoffs: list[HandoffRecord] = Field(default_factory=list)
    initial_environment_snapshot: EnvironmentSnapshot | None = None
    environment_snapshot: EnvironmentSnapshot | None = None
    environment_state_diff: dict[str, Any] = Field(default_factory=dict)
    trace: Trace | None = None
    usage: Usage = Field(default_factory=Usage)
    error: ErrorInfo | None = None
    counts_as_task_failure: bool = False
    finish_reason: FinishReason | None = None
    execution_duration_ms: int | None = Field(default=None, ge=0)
    tool_calls_collected: bool | None = None
    trace_collected: bool | None = None
    environment_snapshot_collected: bool | None = None
    evidence_coverage: dict[str, Any] | None = None
    evidence_provenance: dict[str, Any] | None = None
    result_schema_version: int = Field(default=3, ge=1)
    recorded_at: datetime = Field(default_factory=utc_now)
    content_sha256: str = ""

    @property
    def tool_call_count(self) -> int | None:
        return len(self.tool_calls) if self.tool_calls_collected is True else None

    @property
    def observed_usage(self) -> Usage:
        usage = self.usage
        if not self.llm_calls:
            return usage
        calls = Usage.combine(call.usage for call in self.llm_calls)
        return Usage(
            input_tokens=(
                usage.input_tokens if usage.input_tokens is not None else calls.input_tokens
            ),
            output_tokens=(
                usage.output_tokens if usage.output_tokens is not None else calls.output_tokens
            ),
            cost=usage.cost if usage.cost is not None else calls.cost,
            latency_ms=usage.latency_ms,
        )

    @model_validator(mode="before")
    @classmethod
    def identify_legacy(cls, data: Any) -> Any:
        if (
            isinstance(data, dict)
            and (data.get("contentSha256") or data.get("content_sha256"))
            and not {"resultSchemaVersion", "result_schema_version"}.intersection(data)
        ):
            return {**data, "resultSchemaVersion": 1}
        return data

    @model_validator(mode="after")
    def fill_hash(self) -> ExecutionResult:
        raw = self.model_dump(mode="json", exclude={"content_sha256"})
        if self.result_schema_version < 3:
            # Reconstruct the original serialized defaults for hash verification only.
            for row in [raw, *raw["llmCalls"]]:
                for key in ("inputTokens", "outputTokens", "latencyMs"):
                    if row["usage"][key] is None:
                        row["usage"][key] = 0
        payload = _execution_hash_payload(raw)
        if self.result_schema_version >= 3:
            payload["resultSchemaVersion"] = self.result_schema_version
        object.__setattr__(
            self,
            "content_sha256",
            verify_or_set_hash(
                self.content_sha256,
                content_hash(payload),
                "ExecutionResult",
            ),
        )
        if self.result_schema_version < 3:
            object.__setattr__(self, "usage", self.usage.without_legacy_zeros())
            object.__setattr__(
                self,
                "llm_calls",
                [
                    call.model_copy(update={"usage": call.usage.without_legacy_zeros()})
                    for call in self.llm_calls
                ],
            )
        return self


class TargetObservation(StrictModel):
    status: ExecutionStatus
    output: dict[str, Any] | None = None
    messages: list[ChatMessage] = Field(default_factory=list)
    retrieval: RetrievalObservation | None = None
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    llm_calls: list[LLMCallRecord] = Field(default_factory=list)
    agent_steps: list[AgentStep] = Field(default_factory=list)
    handoffs: list[HandoffRecord] = Field(default_factory=list)
    initial_environment_snapshot: EnvironmentSnapshot | None = None
    environment_snapshot: EnvironmentSnapshot | None = None
    environment_state_diff: dict[str, Any] = Field(default_factory=dict)
    trace: Trace | None = None
    usage: Usage = Field(default_factory=Usage)
    error: ErrorInfo | None = None
    counts_as_task_failure: bool = False
    finish_reason: FinishReason | None = None
    execution_duration_ms: int | None = Field(default=None, ge=0)
    tool_calls_collected: bool | None = None
    trace_collected: bool | None = None
    environment_snapshot_collected: bool | None = None


class ScoreValue(StrictModel):
    value_type: MetricValueType
    numeric: float | None = None
    boolean: bool | None = None
    categorical: str | None = None
    json_value: dict[str, Any] | list[Any] | None = None


class Score(StrictModel):
    metric_key: str
    metric_name: str
    value: ScoreValue
    status: MetricStatus
    threshold: float | None = None
    reason: str | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    normalized: float | None = Field(default=None, ge=0, le=1)


class EvaluationResult(StrictModel):
    id: str = Field(default_factory=new_id)
    evaluation_batch_id: str
    evaluation_attempt_id: str | None = None
    execution_result_id: str
    evaluator_version_id: str
    judge_config_version_id: str | None = None
    status: MetricStatus
    score: Score
    error: ErrorInfo | None = None
    usage: Usage = Field(default_factory=Usage)
    created_at: datetime = Field(default_factory=utc_now)


class EvaluationAttempt(StrictModel):
    id: str = Field(default_factory=new_id)
    evaluation_batch_id: str
    evaluator_version_id: str
    attempt_no: int = Field(ge=1)
    status: EvaluationAttemptStatus = EvaluationAttemptStatus.RUNNING
    error: ErrorInfo | None = None
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None


class EvaluatorOutput(StrictModel):
    status: MetricStatus
    score: Score
    error: ErrorInfo | None = None
    usage: Usage = Field(default_factory=Usage)


class EvaluationBatch(StrictModel):
    id: str = Field(default_factory=new_id)
    execution_result_id: str
    trial_id: str
    status: EvaluationBatchStatus
    kind: EvaluationBatchKind = EvaluationBatchKind.MAIN
    evaluator_version_ids: list[str]
    judge_config_version_ids: list[str] = Field(default_factory=list)
    is_official: bool = True
    supersedes_batch_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    config_sha256: str = ""

    @model_validator(mode="after")
    def fill_config_hash(self) -> EvaluationBatch:
        object.__setattr__(
            self,
            "config_sha256",
            verify_or_set_hash(
                self.config_sha256,
                content_hash(
                    {
                        "evaluator_version_ids": sorted(self.evaluator_version_ids),
                        "judge_config_version_ids": sorted(self.judge_config_version_ids),
                        "is_official": self.is_official,
                        "kind": self.kind.value,
                    }
                ),
                "EvaluationBatch",
            ),
        )
        return self


class FailureAttribution(StrictModel):
    trial_id: str
    case_key: str
    category: FailureCategory
    metric_keys: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    reason: str
    uncertainty: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    severity: Literal["INFO", "WARNING", "CRITICAL"] = "WARNING"
    confidence: float = Field(default=0.5, ge=0, le=1)
    evidence_sufficiency: Literal["SUFFICIENT", "PARTIAL", "INSUFFICIENT"] = "PARTIAL"
    related_span_ids: list[str] = Field(default_factory=list)
    related_tool_call_ids: list[str] = Field(default_factory=list)
    related_metric_keys: list[str] = Field(default_factory=list)
    rule_version: str = "agent-attribution-v1"
    recommendations: list[str] = Field(default_factory=list)


class MetricSummary(StrictModel):
    metric_key: str
    value: float | None = None
    valid_count: int = 0
    passed_count: int = 0
    failed_count: int = 0
    not_applicable_count: int = 0
    data_missing_count: int = 0
    evaluator_error_count: int = 0
    judge_error_count: int = 0
    infrastructure_error_count: int = 0
    cancelled_count: int = 0


class CaseStabilityReport(StrictModel):
    case_key: str
    total_trials: int
    valid_trials: int
    excluded_trials: int
    successes: int
    pass_at_k: float | None = Field(default=None, ge=0, le=1)
    pass_hat_k: float | None = Field(default=None, ge=0, le=1)
    average_task_completion: float | None = Field(default=None, ge=0, le=1)
    task_completion_stddev: float | None = Field(default=None, ge=0)
    tool_call_count_distribution: dict[str, int] = Field(default_factory=dict)
    input_token_distribution: dict[str, int] = Field(default_factory=dict)
    output_token_distribution: dict[str, int] = Field(default_factory=dict)
    latency_ms_distribution: dict[str, int] = Field(default_factory=dict)


class StabilityReport(StrictModel):
    k: int = Field(ge=1)
    cases: list[CaseStabilityReport] = Field(default_factory=list)
    valid_trials: int = 0
    excluded_trials: int = 0
    pass_at_k: float | None = Field(default=None, ge=0, le=1)
    pass_hat_k: float | None = Field(default=None, ge=0, le=1)
    average_task_completion: float | None = Field(default=None, ge=0, le=1)
    task_completion_stddev: float | None = Field(default=None, ge=0)
    evidence_sufficient: bool = False
    error_breakdown: dict[str, int] = Field(default_factory=dict)


class RunSummary(StrictModel):
    run_id: str
    total_trials: int
    target_success_count: int
    target_failure_count: int
    task_success_count: int
    task_failure_count: int
    cancelled_count: int
    infrastructure_error_count: int
    evaluator_error_count: int
    judge_error_count: int
    incomplete_count: int
    conditional_quality_score: float | None = None
    execution_success_rate: float | None = None
    end_to_end_task_success_rate: float | None = None
    evaluation_coverage: float | None = None
    infrastructure_error_rate: float | None = None
    judge_error_rate: float | None = None
    telemetry_version: int = 2
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    average_target_latency_ms: float | None = None
    p95_target_latency_ms: float | None = None
    stability: StabilityReport | None = None
    metrics: dict[str, MetricSummary] = Field(default_factory=dict)

    @classmethod
    def from_storage(cls, payload: dict[str, Any]) -> RunSummary:
        summary = cls.model_validate(payload)
        if summary.task_success_count + summary.task_failure_count == 0:
            summary.end_to_end_task_success_rate = None
        if "telemetryVersion" not in payload and "telemetry_version" not in payload:
            summary.total_input_tokens = summary.total_input_tokens or None
            summary.total_output_tokens = summary.total_output_tokens or None
            for case in summary.stability.cases if summary.stability else []:
                for distribution in (
                    case.input_token_distribution,
                    case.output_token_distribution,
                    case.tool_call_count_distribution,
                    case.latency_ms_distribution,
                ):
                    distribution.pop("0", None)
        return summary


class ComparabilityResult(StrictModel):
    comparable: bool
    allowed_changes: list[str] = Field(default_factory=list)
    undeclared_changes: list[str] = Field(default_factory=list)
    missing_factors: list[str] = Field(default_factory=list)
    reason: str


class JudgeRequest(StrictModel):
    prompt: str
    response_schema: dict[str, Any]
    model: str
    generation_params: dict[str, Any] = Field(default_factory=dict)


class JudgeResponse(StrictModel):
    status: Literal["PARSED", "REFUSED", "INVALID_JSON", "SCHEMA_ERROR", "TIMEOUT"]
    parsed: dict[str, Any] | None = None
    raw_text: str | None = None
    usage: Usage = Field(default_factory=Usage)
    error: ErrorInfo | None = None


_EXECUTION_V2_TOP_LEVEL_DEFAULT_FIELDS = {
    "messages",
    "llmCalls",
    "agentSteps",
    "handoffs",
    "initialEnvironmentSnapshot",
    "environmentStateDiff",
    "finishReason",
    "executionDurationMs",
    "toolCallsCollected",
    "traceCollected",
    "environmentSnapshotCollected",
}
_EXECUTION_V2_NESTED_DEFAULT_FIELDS = {
    "name",
    "toolCallId",
    "toolCalls",
    "agentId",
    "parentAgentId",
    "startedAt",
    "endedAt",
    "parallelGroup",
}
_EXECUTION_HASH_IGNORED_FIELDS = {"resultSchemaVersion"}
_EXECUTION_OPTIONAL_EVIDENCE_FIELDS = {
    "evidenceCoverage",
    "evidenceProvenance",
}


def _execution_hash_payload(value: Any) -> Any:
    """Keep Phase 2 content hashes valid while hashing new non-default evidence."""
    return _strip_execution_hash_defaults(value, root=True, parent_key=None)


def _canonical_dataset_case(case: TestCase) -> dict[str, Any]:
    payload = case.model_dump(mode="json", exclude={"id"})
    payload["capabilities"] = sorted(payload.get("capabilities", []))
    return payload


def _strip_execution_hash_defaults(
    value: Any,
    *,
    root: bool,
    parent_key: str | None,
) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_execution_hash_defaults(item, root=False, parent_key=key)
            for key, item in value.items()
            if key not in _EXECUTION_HASH_IGNORED_FIELDS
            if not (
                root
                and key in _EXECUTION_OPTIONAL_EVIDENCE_FIELDS
                and item is None
            )
            if not (
                (
                    (root and key in _EXECUTION_V2_TOP_LEVEL_DEFAULT_FIELDS)
                    or (
                        key in _EXECUTION_V2_NESTED_DEFAULT_FIELDS
                        and (key != "toolCalls" or parent_key == "messages")
                    )
                )
                and item in (None, "", [], {})
            )
        }
    if isinstance(value, list):
        return [
            _strip_execution_hash_defaults(
                item,
                root=False,
                parent_key=parent_key,
            )
            for item in value
        ]
    return value
