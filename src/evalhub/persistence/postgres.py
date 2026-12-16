from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from evalhub.application.dataset_files import (
    apply_case_edit,
    build_dataset_structure,
    describe_dataset_style,
    evaluation_field_names,
    present_target_input,
)
from evalhub.domain.models import (
    Attempt,
    AttemptStatus,
    BenchmarkVersion,
    Capability,
    CaseType,
    DatasetVersion,
    EvaluationAttempt,
    EvaluationAttemptStatus,
    EvaluationBatch,
    EvaluationBatchKind,
    EvaluationBatchStatus,
    EvaluationResult,
    EvaluationRun,
    EvaluatorVersion,
    ExecutionResult,
    ExecutionStatus,
    ExperimentSpec,
    JudgeConfigVersion,
    MetricStatus,
    MetricValueType,
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
    OutboxEvent,
    OutboxEventStatus,
    Project,
    RagEvaluationMode,
    RunSpec,
    RunStatus,
    RunSummary,
    Score,
    ScoreValue,
    TargetInput,
    TargetVersion,
    TestCase,
    Trace,
    Trial,
    TrialStatus,
    Usage,
    utc_now,
)
from evalhub.persistence.tables import (
    AttemptRow,
    BenchmarkRow,
    BenchmarkVersionRow,
    DatasetRow,
    DatasetVersionRow,
    EvaluationAttemptRow,
    EvaluationBatchRow,
    EvaluationResultRow,
    EvaluationRunRow,
    EvaluationStandardRow,
    EvaluatorRow,
    EvaluatorVersionRow,
    ExecutionResultRow,
    IdempotencyKeyRow,
    JudgeConfigRow,
    ModelProviderRow,
    ModelProviderVersionRow,
    OperatorSessionRow,
    OutboxEventRow,
    ProjectRow,
    RunEventRow,
    RunSpecSnapshotRow,
    RunSummaryRow,
    ScoreRow,
    SpanRow,
    TargetRow,
    TargetVersionRow,
    TestCaseRow,
    TraceRow,
    TrialRow,
)
from evalhub.protocols.core import TrialClaim
from evalhub.repositories.memory import LeaseError, RepositoryError, StateConflictError


class PostgresRepository:
    """Project-scoped PostgreSQL repository.

    The repository is the only persistence adapter that provides real
    distributed claim/fencing and transactional outbox semantics.
    """

    def __init__(self, session_factory: sessionmaker[Session], project_id: str) -> None:
        self.session_factory = session_factory
        self.project_id = project_id

    @contextmanager
    def resource_slot(self, *, key: str, limit: int):
        """Acquire one PostgreSQL advisory slot without blocking other work."""
        with self.session_factory() as session, session.begin():
            slot = None
            for candidate in range(limit):
                acquired = session.scalar(
                    select(
                        func.pg_try_advisory_lock(
                            func.hashtext(f"evalhub:{self.project_id}:{key}"),
                            candidate,
                        )
                    )
                )
                if acquired:
                    slot = candidate
                    break
            if slot is None:
                yield False
                return
            try:
                yield True
            finally:
                session.execute(
                    select(
                        func.pg_advisory_unlock(
                            func.hashtext(f"evalhub:{self.project_id}:{key}"),
                            slot,
                        )
                    )
                )

    def save_dataset(
        self,
        dataset: DatasetVersion,
        *,
        status: str = "PUBLISHED",
    ) -> None:
        with self.session_factory() as session, session.begin():
            self._ensure_dataset_parent(session, dataset.dataset_id)
            existing = session.get(DatasetVersionRow, dataset.id)
            if existing is not None:
                self._assert_same_hash(
                    existing.content_sha256, dataset.content_sha256, "dataset"
                )
                return
            session.add(
                DatasetVersionRow(
                    id=dataset.id,
                    project_id=self.project_id,
                    dataset_id=dataset.dataset_id,
                    version_no=dataset.version,
                    status=status,
                    schema_json={"cases": "evaluation-v1"},
                    content_sha256=dataset.content_sha256,
                    case_count=len(dataset.cases),
                    created_at=dataset.created_at,
                    published_at=dataset.created_at if status == "PUBLISHED" else None,
                )
            )
            session.flush()
            for ordinal, case in enumerate(dataset.cases):
                session.add(
                    TestCaseRow(
                        id=case.id,
                        project_id=self.project_id,
                        dataset_version_id=dataset.id,
                        ordinal=ordinal,
                        case_key=case.case_key,
                        case_type=case.case_type.value,
                        capabilities=sorted(item.value for item in case.capabilities),
                        target_input=case.target_input.model_dump(mode="json"),
                        evaluation_context=case.evaluation_context.model_dump(mode="json"),
                        environment_initialization=(
                            case.environment_initialization.model_dump(mode="json")
                            if case.environment_initialization
                            else None
                        ),
                        metadata_json=case.metadata,
                    )
                )

    def get_dataset(self, dataset_version_id: str) -> DatasetVersion:
        with self.session_factory() as session:
            row = self._get_version_row(session, DatasetVersionRow, dataset_version_id)
            return self._dataset_from_rows(session, row)

    def save_benchmark(
        self,
        benchmark: BenchmarkVersion,
        *,
        benchmark_type: str = "RAG",
        description: str | None = None,
        status: str = "PUBLISHED",
    ) -> None:
        with self.session_factory() as session, session.begin():
            self._ensure_benchmark_parent(
                session, benchmark.benchmark_id, benchmark_type, description
            )
            existing = session.get(BenchmarkVersionRow, benchmark.id)
            if existing is not None:
                self._assert_same_hash(
                    existing.config_sha256,
                    self._benchmark_hash(benchmark),
                    "benchmark",
                )
                return
            session.add(
                BenchmarkVersionRow(
                    id=benchmark.id,
                    project_id=self.project_id,
                    benchmark_id=benchmark.benchmark_id,
                    version_no=benchmark.version,
                    dataset_version_id=benchmark.dataset_version_id,
                    evaluator_version_ids=benchmark.evaluator_version_ids,
                    trials_per_case=benchmark.trials_per_case,
                    metric_policy=benchmark.metric_policy,
                    rag_mode=benchmark.rag_mode.value if benchmark.rag_mode else None,
                    status=status,
                    config_sha256=self._benchmark_hash(benchmark),
                    created_at=benchmark.created_at,
                    published_at=benchmark.created_at if status == "PUBLISHED" else None,
                )
            )

    def get_benchmark(self, benchmark_version_id: str) -> BenchmarkVersion:
        with self.session_factory() as session:
            row = self._get_version_row(
                session, BenchmarkVersionRow, benchmark_version_id
            )
            return self._benchmark_from_row(row)

    def save_target(
        self,
        target: TargetVersion,
        *,
        target_type: str = "CUSTOM",
        status: str = "PUBLISHED",
    ) -> None:
        with self.session_factory() as session, session.begin():
            self._ensure_target_parent(session, target.target_id, target_type)
            existing = session.get(TargetVersionRow, target.id)
            if existing is not None:
                self._assert_same_hash(
                    existing.config_sha256, target.config_sha256, "target"
                )
                return
            session.add(
                TargetVersionRow(
                    id=target.id,
                    project_id=self.project_id,
                    target_id=target.target_id,
                    version_no=target.version,
                    adapter_name=target.adapter_name,
                    adapter_config=target.adapter_config,
                    capabilities=sorted(item.value for item in target.capabilities),
                    config_sha256=target.config_sha256,
                    status=status,
                    created_at=target.created_at,
                    published_at=target.created_at if status == "PUBLISHED" else None,
                )
            )

    def get_target(self, target_version_id: str) -> TargetVersion:
        with self.session_factory() as session:
            row = self._get_version_row(session, TargetVersionRow, target_version_id)
            return TargetVersion(
                id=row.id,
                target_id=row.target_id,
                version=row.version_no,
                adapter_name=row.adapter_name,
                adapter_config=row.adapter_config,
                capabilities={
                    item for item in row.capabilities if item in {"RETRIEVAL", "TOOLS", "TRACE"}
                },
                created_at=_utc(row.created_at),
                config_sha256=row.config_sha256,
            )

    def save_evaluator(self, evaluator: EvaluatorVersion) -> None:
        with self.session_factory() as session, session.begin():
            parent = session.scalar(
                select(EvaluatorRow).where(
                    EvaluatorRow.project_id == self.project_id,
                    EvaluatorRow.name == evaluator.name,
                )
            )
            if parent is None:
                parent = EvaluatorRow(
                    id=evaluator.id,
                    project_id=self.project_id,
                    name=evaluator.name,
                    evaluator_type="BUILTIN",
                )
                session.add(parent)
                session.flush()
            existing = session.get(EvaluatorVersionRow, evaluator.id)
            if existing is not None:
                if (
                    existing.config_json != evaluator.config
                    or set(existing.required_fields) != evaluator.required_fields
                    or set(existing.supported_modes)
                    != {item.value for item in evaluator.supported_modes}
                ):
                    raise RepositoryError("evaluator version is immutable")
                return
            session.add(
                EvaluatorVersionRow(
                    id=evaluator.id,
                    project_id=self.project_id,
                    evaluator_id=parent.id,
                    version_no=evaluator.version,
                    name=evaluator.name,
                    applies_to=sorted(item.value for item in evaluator.applies_to),
                    required_capabilities=sorted(
                        item.value for item in evaluator.required_capabilities
                    ),
                    required_fields=sorted(evaluator.required_fields),
                    supported_modes=sorted(
                        item.value for item in evaluator.supported_modes
                    ),
                    config_json=evaluator.config,
                    judge_config_version_id=evaluator.judge_config_version_id,
                    status="PUBLISHED",
                    published_at=evaluator.created_at,
                )
            )

    def get_evaluator(self, evaluator_version_id: str) -> EvaluatorVersion:
        with self.session_factory() as session:
            row = self._get_version_row(
                session, EvaluatorVersionRow, evaluator_version_id
            )
            return EvaluatorVersion(
                id=row.id,
                name=row.name,
                version=row.version_no,
                applies_to={CaseType(item) for item in row.applies_to},
                required_capabilities={
                    Capability(item) for item in row.required_capabilities
                },
                required_fields=set(row.required_fields),
                supported_modes={
                    RagEvaluationMode(item) for item in row.supported_modes
                },
                config=row.config_json,
                judge_config_version_id=row.judge_config_version_id,
            )

    def save_judge_config(self, config: JudgeConfigVersion, *, name: str) -> None:
        with self.session_factory() as session, session.begin():
            if session.get(JudgeConfigRow, config.id) is not None:
                return
            session.add(
                JudgeConfigRow(
                    id=config.id,
                    project_id=self.project_id,
                    name=name,
                    version_no=config.version,
                    provider_version_id=config.provider_version_id,
                    provider_name=config.provider_name,
                    model=config.model,
                    prompt_template=config.prompt_template,
                    generation_params=config.generation_params,
                    response_schema=config.response_schema,
                    config_sha256=config.config_sha256,
                    created_at=config.created_at,
                )
            )

    def get_judge_config(self, config_id: str) -> JudgeConfigVersion:
        with self.session_factory() as session:
            row = session.get(JudgeConfigRow, config_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("judge config not found")
            return JudgeConfigVersion(
                id=row.id,
                version=row.version_no,
                provider_version_id=row.provider_version_id,
                provider_name=row.provider_name,
                model=row.model,
                prompt_template=row.prompt_template,
                generation_params=row.generation_params,
                response_schema=row.response_schema,
                created_at=_utc(row.created_at),
                config_sha256=row.config_sha256,
            )

    def list_judge_configs(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(JudgeConfigRow)
                .where(JudgeConfigRow.project_id == self.project_id)
                .order_by(JudgeConfigRow.created_at.desc())
            ).all()
            return [
                {
                    "id": row.id,
                    "name": row.name,
                    "version": row.version_no,
                    "providerVersionId": row.provider_version_id,
                    "providerName": row.provider_name,
                    "model": row.model,
                    "promptTemplate": row.prompt_template,
                    "configSha256": row.config_sha256,
                    "createdAt": _utc(row.created_at).isoformat(),
                }
                for row in rows
            ]

    def create_model_provider(
        self,
        *,
        name: str,
        purpose: ModelProviderPurpose,
        case_type: str | None = None,
    ) -> str:
        with self.session_factory() as session, session.begin():
            active = False
            if case_type is not None:
                taken = session.scalar(
                    select(ModelProviderRow.id).where(
                        ModelProviderRow.project_id == self.project_id,
                        ModelProviderRow.case_type == case_type,
                        ModelProviderRow.active.is_(True),
                    )
                )
                active = taken is None
            row = ModelProviderRow(
                id=str(uuid4()),
                project_id=self.project_id,
                name=name,
                purpose=purpose.value,
                case_type=case_type,
                active=active,
            )
            session.add(row)
            return row.id

    def update_model_provider(
        self,
        provider_id: str,
        *,
        name: str | None,
        case_type: str | None,
    ) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            row = self._scoring_provider(session, provider_id)
            if name is not None:
                row.name = name
            if case_type is not None and case_type != row.case_type:
                row.case_type = case_type
                if row.active:
                    self._clear_other_active(session, case_type, row.id)
            return {
                "id": row.id,
                "name": row.name,
                "caseType": row.case_type,
                "active": row.active,
            }

    def activate_model_provider(self, provider_id: str) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            row = self._scoring_provider(session, provider_id)
            if row.case_type not in {"RAG", "LLM", "AGENT"}:
                raise RepositoryError("请先把评分模型分到 RAG、LLM 或 Agent")
            self._clear_other_active(session, row.case_type, row.id)
            row.active = True
            return {"id": row.id, "caseType": row.case_type, "active": True}

    def delete_model_provider(self, provider_id: str) -> None:
        with self.session_factory() as session, session.begin():
            row = session.get(ModelProviderRow, provider_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("model provider not found")
            version_ids = session.scalars(
                select(ModelProviderVersionRow.id).where(
                    ModelProviderVersionRow.project_id == self.project_id,
                    ModelProviderVersionRow.provider_id == provider_id,
                )
            ).all()
            judge_ids = []
            if version_ids:
                judge_ids = session.scalars(
                    select(JudgeConfigRow.id).where(
                        JudgeConfigRow.provider_version_id.in_(version_ids)
                    )
                ).all()
            if judge_ids and self._judge_configs_are_referenced(session, judge_ids):
                raise RepositoryError("评分模型已被评测任务引用，不能删除")
            if judge_ids:
                session.execute(
                    delete(JudgeConfigRow).where(JudgeConfigRow.id.in_(judge_ids))
                )
            session.delete(row)

    def list_evaluation_standards(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(EvaluationStandardRow)
                .where(EvaluationStandardRow.project_id == self.project_id)
                .order_by(EvaluationStandardRow.case_type, EvaluationStandardRow.name)
            ).all()
            return [self._standard_payload(row) for row in rows]

    def create_evaluation_standard(
        self,
        *,
        name: str,
        case_type: str,
        prompt_template: str,
        standard_text: str,
    ) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            self._ensure_one_standard(session, case_type, None)
            row = EvaluationStandardRow(
                id=str(uuid4()),
                project_id=self.project_id,
                name=name,
                case_type=case_type,
                prompt_template=prompt_template,
                standard_text=standard_text,
            )
            session.add(row)
            session.flush()
            return self._standard_payload(row)

    def update_evaluation_standard(
        self,
        standard_id: str,
        *,
        name: str | None,
        case_type: str | None,
        prompt_template: str | None,
        standard_text: str | None,
    ) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            row = session.get(EvaluationStandardRow, standard_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("evaluation standard not found")
            if name is not None:
                row.name = name
            if case_type is not None and case_type != row.case_type:
                self._ensure_one_standard(session, case_type, row.id)
                row.case_type = case_type
            if prompt_template is not None:
                row.prompt_template = prompt_template
            if standard_text is not None:
                row.standard_text = standard_text
            return self._standard_payload(row)

    def delete_evaluation_standard(self, standard_id: str) -> None:
        with self.session_factory() as session, session.begin():
            row = session.get(EvaluationStandardRow, standard_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("evaluation standard not found")
            session.delete(row)

    def _scoring_provider(self, session: Session, provider_id: str) -> ModelProviderRow:
        row = session.get(ModelProviderRow, provider_id)
        if row is None or row.project_id != self.project_id:
            raise RepositoryError("model provider not found")
        if row.purpose != ModelProviderPurpose.JUDGE.value:
            raise RepositoryError("只有评分模型可以修改或选用")
        return row

    def _clear_other_active(self, session: Session, case_type: str, provider_id: str) -> None:
        others = session.scalars(
            select(ModelProviderRow).where(
                ModelProviderRow.project_id == self.project_id,
                ModelProviderRow.case_type == case_type,
                ModelProviderRow.active.is_(True),
                ModelProviderRow.id != provider_id,
            )
        ).all()
        for other in others:
            other.active = False

    def _judge_configs_are_referenced(self, session: Session, judge_ids: list[str]) -> bool:
        wanted = set(judge_ids)
        evaluator = session.scalar(
            select(EvaluatorVersionRow.id).where(
                EvaluatorVersionRow.judge_config_version_id.in_(judge_ids)
            )
        )
        if evaluator is not None:
            return True
        runs = session.scalars(
            select(EvaluationRunRow.judge_config_version_ids).where(
                EvaluationRunRow.project_id == self.project_id
            )
        ).all()
        return any(wanted.intersection(item or []) for item in runs)

    @staticmethod
    def _standard_payload(row: EvaluationStandardRow) -> dict[str, Any]:
        return {
            "id": row.id,
            "projectId": row.project_id,
            "name": row.name,
            "caseType": row.case_type,
            "promptTemplate": row.prompt_template,
            "standard": row.standard_text,
        }

    def _ensure_one_standard(self, session: Session, case_type: str, except_id: str | None) -> None:
        rows = session.scalars(
            select(EvaluationStandardRow).where(
                EvaluationStandardRow.project_id == self.project_id,
                EvaluationStandardRow.case_type == case_type,
            )
        ).all()
        if any(row.id != except_id for row in rows):
            raise RepositoryError("这一类已经有提示词标准")

    def get_model_provider(self, provider_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            row = session.get(ModelProviderRow, provider_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("model provider not found")
            return {
                "id": row.id,
                "name": row.name,
                "purpose": row.purpose,
            }

    def save_model_provider_version(
        self,
        config: ModelProviderVersion,
        *,
        provider_name: str | None = None,
    ) -> None:
        with self.session_factory() as session, session.begin():
            parent = session.get(ModelProviderRow, config.provider_id)
            if parent is None or parent.project_id != self.project_id:
                raise RepositoryError("model provider not found")
            existing = session.get(ModelProviderVersionRow, config.id)
            if existing is not None:
                if existing.config_sha256 != config.config_sha256:
                    raise RepositoryError("model provider version is immutable")
                return
            session.add(
                ModelProviderVersionRow(
                    id=config.id,
                    project_id=self.project_id,
                    provider_id=config.provider_id,
                    version_no=config.version,
                    name=provider_name or parent.name,
                    provider_name=config.provider_name,
                    purpose=config.purpose.value,
                    base_url=config.base_url,
                    model_id=config.model_id,
                    model_version=config.model_version,
                    secret_ref=config.secret_ref,
                    timeout_seconds=config.timeout_seconds,
                    max_tokens=config.max_tokens,
                    temperature=config.temperature,
                    max_concurrency=config.max_concurrency,
                    max_retries=config.max_retries,
                    embedding_dimensions=config.embedding_dimensions,
                    allowed_hosts=sorted(config.allowed_hosts),
                    capabilities=sorted(
                        item.value for item in config.capabilities
                    ),
                    extra_params=config.extra_params,
                    config_sha256=config.config_sha256,
                    created_at=config.created_at,
                )
            )

    def get_model_provider_version(
        self, provider_version_id: str
    ) -> ModelProviderVersion:
        with self.session_factory() as session:
            row = session.get(ModelProviderVersionRow, provider_version_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("model provider version not found")
            return self._model_provider_from_row(row)

    def list_model_provider_versions(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(ModelProviderVersionRow)
                .where(ModelProviderVersionRow.project_id == self.project_id)
                .order_by(
                    ModelProviderVersionRow.name,
                    ModelProviderVersionRow.version_no.desc(),
                )
            ).all()
            parents = {
                item.id: item
                for item in session.scalars(
                    select(ModelProviderRow).where(
                        ModelProviderRow.project_id == self.project_id
                    )
                ).all()
            }
            return [
                {
                    "id": row.id,
                    "providerId": row.provider_id,
                    "name": parents[row.provider_id].name,
                    "version": row.version_no,
                    "purpose": row.purpose,
                    "caseType": parents[row.provider_id].case_type,
                    "active": parents[row.provider_id].active,
                    "providerName": row.provider_name,
                    "baseUrl": row.base_url,
                    "modelId": row.model_id,
                    "modelVersion": row.model_version,
                    "secretRef": row.secret_ref,
                    "timeoutSeconds": row.timeout_seconds,
                    "maxTokens": row.max_tokens,
                    "temperature": row.temperature,
                    "capabilities": row.capabilities,
                    "extraParams": row.extra_params,
                    "maxConcurrency": row.max_concurrency,
                    "embeddingDimensions": row.embedding_dimensions,
                    "configSha256": row.config_sha256,
                }
                for row in rows
                if row.provider_id in parents
            ]

    def create_run(
        self,
        run: EvaluationRun,
        trials: list[Trial],
        *,
        idempotency_key: str | None = None,
        request_hash: str | None = None,
        response_json: dict[str, Any] | None = None,
    ) -> None:
        with self.session_factory() as session, session.begin():
            dataset_version_id = session.scalar(
                select(BenchmarkVersionRow.dataset_version_id).where(
                    BenchmarkVersionRow.id == run.spec.benchmark_version_id,
                    BenchmarkVersionRow.project_id == self.project_id,
                )
            )
            if dataset_version_id is None:
                raise RepositoryError("benchmark version not found")
            case_ids = dict(
                session.execute(
                    select(TestCaseRow.case_key, TestCaseRow.id).where(
                        TestCaseRow.dataset_version_id == dataset_version_id,
                        TestCaseRow.project_id == self.project_id,
                    )
                ).all()
            )
            session.add(
                EvaluationRunRow(
                    id=run.id,
                    project_id=self.project_id,
                    name=run.spec.name,
                    status=run.status.value,
                    benchmark_version_id=run.spec.benchmark_version_id,
                    target_version_id=run.spec.target_version_id,
                    evaluator_version_ids=run.spec.evaluator_version_ids,
                    judge_config_version_ids=run.spec.judge_config_version_ids,
                    rag_mode=run.spec.rag_mode.value if run.spec.rag_mode else None,
                    spec_hash=run.spec.manifest_sha256,
                    max_concurrency=run.spec.max_concurrency,
                    timeout_seconds=run.spec.timeout_seconds,
                    max_attempts=run.spec.max_attempts,
                    evaluator_max_attempts=run.spec.evaluator_max_attempts,
                    seed=run.spec.seed,
                    manifest=run.spec.manifest,
                    created_at=run.created_at,
                    started_at=run.started_at,
                    finished_at=run.finished_at,
                )
            )
            session.add(
                RunSpecSnapshotRow(
                    id=str(uuid4()),
                    project_id=self.project_id,
                    run_id=run.id,
                    canonical_json=run.spec.model_dump(mode="json"),
                    canonical_sha256=run.spec.manifest_sha256,
                    created_at=run.created_at,
                )
            )
            for trial in trials:
                case_id = case_ids.get(trial.case_key)
                if case_id is None:
                    raise RepositoryError(f"case {trial.case_key!r} not found")
                session.add(
                    TrialRow(
                        id=trial.id,
                        project_id=self.project_id,
                        run_id=run.id,
                        test_case_id=case_id,
                        case_key=trial.case_key,
                        trial_index=trial.trial_index,
                        seed=trial.seed,
                        status=trial.status.value,
                        error_json=trial.error.model_dump(mode="json") if trial.error else None,
                        created_at=run.created_at,
                        updated_at=run.created_at,
                    )
                )
                session.add(
                    OutboxEventRow(
                        id=str(uuid4()),
                        project_id=self.project_id,
                        event_type="EXECUTE_TRIAL",
                        aggregate_type="TRIAL",
                        aggregate_id=trial.id,
                        payload={"runId": run.id, "trialId": trial.id},
                        status=OutboxEventStatus.READY.value,
                        attempt_count=0,
                        available_at=run.created_at,
                        idempotency_key=f"trial:{trial.id}:attempt:1",
                        created_at=run.created_at,
                        updated_at=run.created_at,
                    )
                )
            session.add(
                RunEventRow(
                    id=str(uuid4()),
                    project_id=self.project_id,
                    run_id=run.id,
                    event_type="run.created",
                    severity="INFO",
                    payload={"trialCount": len(trials)},
                    created_at=run.created_at,
                )
            )
            if idempotency_key and request_hash and response_json is not None:
                session.add(
                    IdempotencyKeyRow(
                        project_id=self.project_id,
                        key=idempotency_key,
                        request_hash=request_hash,
                        response_json=response_json,
                    )
                )

    def get_run(self, run_id: str) -> EvaluationRun:
        with self.session_factory() as session:
            row = self._get_run_row(session, run_id)
            snapshot = session.scalar(
                select(RunSpecSnapshotRow).where(
                    RunSpecSnapshotRow.project_id == self.project_id,
                    RunSpecSnapshotRow.run_id == row.id,
                )
            )
            if snapshot is not None:
                spec = RunSpec.model_validate(snapshot.canonical_json)
            else:
                spec = RunSpec(
                    id=row.id,
                    name=row.name,
                    dataset_version_id=self._benchmark_dataset_id(
                        session, row.benchmark_version_id
                    ),
                    benchmark_version_id=row.benchmark_version_id,
                    target_version_id=row.target_version_id,
                    evaluator_version_ids=row.evaluator_version_ids,
                    judge_config_version_ids=row.judge_config_version_ids,
                    rag_mode=(
                        RagEvaluationMode(row.rag_mode) if row.rag_mode else None
                    ),
                    experiment=ExperimentSpec(name=row.name),
                    max_concurrency=row.max_concurrency,
                    timeout_seconds=row.timeout_seconds,
                    max_attempts=row.max_attempts,
                    evaluator_max_attempts=row.evaluator_max_attempts,
                    seed=row.seed,
                    created_at=_utc(row.created_at),
                    manifest=row.manifest,
                    manifest_sha256=row.spec_hash,
                )
            return EvaluationRun(
                id=row.id,
                spec=spec,
                status=RunStatus(row.status),
                created_at=_utc(row.created_at),
                started_at=_optional_utc(row.started_at),
                finished_at=_optional_utc(row.finished_at),
            )

    def list_runs(
        self,
        limit: int = 50,
        offset: int = 0,
        status: str | None = None,
    ) -> list[EvaluationRun]:
        with self.session_factory() as session:
            statement = select(EvaluationRunRow.id).where(
                EvaluationRunRow.project_id == self.project_id
            )
            if status:
                statement = statement.where(EvaluationRunRow.status == status)
            ids = session.scalars(
                statement.order_by(EvaluationRunRow.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        return [self.get_run(run_id) for run_id in ids]

    def count_runs(self, status: str | None = None) -> int:
        with self.session_factory() as session:
            statement = (
                select(func.count())
                .select_from(EvaluationRunRow)
                .where(EvaluationRunRow.project_id == self.project_id)
            )
            if status:
                statement = statement.where(EvaluationRunRow.status == status)
            return int(session.scalar(statement) or 0)

    def list_trials(self, run_id: str) -> list[Trial]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(TrialRow)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.run_id == run_id,
                )
                .order_by(TrialRow.created_at, TrialRow.case_key, TrialRow.trial_index)
            ).all()
            return [self._trial_from_row(row) for row in rows]

    def claim_next_trial(
        self,
        *,
        run_id: str,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim | None:
        with self.session_factory() as session, session.begin():
            row = session.scalar(
                select(TrialRow)
                .join(EvaluationRunRow, EvaluationRunRow.id == TrialRow.run_id)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.run_id == run_id,
                    TrialRow.status == TrialStatus.PENDING.value,
                    EvaluationRunRow.status.notin_(
                        [RunStatus.CANCELLED.value, RunStatus.FAILED.value]
                    ),
                )
                .order_by(TrialRow.created_at)
                .with_for_update(skip_locked=True, of=TrialRow)
            )
            return self._claim_row(session, row, worker_id, lease_seconds) if row else None

    def claim_trial(
        self,
        *,
        trial_id: str,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim | None:
        with self.session_factory() as session, session.begin():
            row = session.scalar(
                select(TrialRow)
                .join(EvaluationRunRow, EvaluationRunRow.id == TrialRow.run_id)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.id == trial_id,
                    TrialRow.status == TrialStatus.PENDING.value,
                    EvaluationRunRow.status.notin_(
                        [RunStatus.CANCELLED.value, RunStatus.FAILED.value]
                    ),
                )
                .with_for_update(skip_locked=True, of=TrialRow)
            )
            return self._claim_row(session, row, worker_id, lease_seconds) if row else None

    def heartbeat(self, claim: TrialClaim, lease_seconds: float) -> bool:
        with self.session_factory() as session, session.begin():
            now = datetime.now(UTC)
            result = session.execute(
                update(AttemptRow)
                .where(
                    AttemptRow.id == claim.attempt.id,
                    AttemptRow.project_id == self.project_id,
                    AttemptRow.lease_token == claim.lease_token,
                    AttemptRow.fencing_token == claim.fencing_token,
                    AttemptRow.status == AttemptStatus.RUNNING.value,
                    AttemptRow.lease_expires_at > now,
                )
                .values(lease_expires_at=now + timedelta(seconds=lease_seconds))
            )
            return result.rowcount == 1

    def commit_execution(self, claim: TrialClaim, execution: ExecutionResult) -> None:
        with self.session_factory() as session, session.begin():
            attempt = self._validate_claim_row(session, claim)
            existing = session.scalar(
                select(ExecutionResultRow).where(
                    ExecutionResultRow.project_id == self.project_id,
                    ExecutionResultRow.trial_id == claim.trial.id,
                )
            )
            if existing is not None:
                if existing.content_sha256 == execution.content_sha256:
                    return
                raise RepositoryError("trial already has a different ExecutionResult")
            if execution.attempt_id != attempt.id:
                raise LeaseError("execution attempt does not match claim")
            session.add(
                ExecutionResultRow(
                    id=execution.id,
                    project_id=self.project_id,
                    attempt_id=attempt.id,
                    trial_id=claim.trial.id,
                    status=execution.status.value,
                    payload=execution.model_dump(mode="json"),
                    content_sha256=execution.content_sha256,
                    recorded_at=execution.recorded_at,
                )
            )
            session.flush()
            if execution.trace is not None:
                session.add(
                    TraceRow(
                        id=execution.trace.trace_id,
                        project_id=self.project_id,
                        execution_result_id=execution.id,
                        payload=execution.trace.model_dump(mode="json"),
                    )
                )
                session.flush()
                for span in execution.trace.spans:
                    session.add(
                        SpanRow(
                            id=span.span_id,
                            project_id=self.project_id,
                            trace_id=execution.trace.trace_id,
                            payload=span.model_dump(mode="json"),
                        )
                    )
            attempt.status = self._attempt_status(execution.status).value
            trial = session.get(TrialRow, claim.trial.id)
            assert trial is not None
            trial.execution_result_id = execution.id
            trial.error_json = (
                execution.error.model_dump(mode="json") if execution.error else None
            )
            trial.status = self._trial_status_for_execution(execution.status).value
            trial.updated_at = utc_now()

    def report_executions(self, trials: list[Trial]) -> dict[str, ExecutionResult]:
        ids = {t.execution_result_id for t in trials if t.execution_result_id}
        if not ids:
            return {}
        with self.session_factory() as session:
            rows = session.execute(select(ExecutionResultRow.id, ExecutionResultRow.payload).where(
                ExecutionResultRow.project_id == self.project_id, ExecutionResultRow.id.in_(ids)
            ))
            executions = {key: ExecutionResult.model_validate(payload) for key, payload in rows}
            if len(executions) != len(ids):
                raise RepositoryError("execution result not found")
            return executions

    def get_execution(self, execution_result_id: str) -> ExecutionResult:
        with self.session_factory() as session:
            row = session.scalar(
                select(ExecutionResultRow).where(
                    ExecutionResultRow.project_id == self.project_id,
                    ExecutionResultRow.id == execution_result_id,
                )
            )
            if row is None:
                raise RepositoryError("execution result not found")
            return ExecutionResult.model_validate(row.payload)

    def get_trace(self, execution_result_id: str) -> Trace | None:
        with self.session_factory() as session:
            row = session.scalar(
                select(TraceRow).where(
                    TraceRow.project_id == self.project_id,
                    TraceRow.execution_result_id == execution_result_id,
                )
            )
            return Trace.model_validate(row.payload) if row else None

    def list_saved_traces(self) -> list[tuple[Trace, ExecutionResult, str, str, int]]:
        with self.session_factory() as session:
            statement = self._saved_trace_statement().order_by(
                TraceRow.created_at.desc(),
                TraceRow.id,
            )
            rows = session.execute(statement).all()
            return [self._saved_trace(row) for row in rows]

    def get_saved_trace(
        self,
        trace_id: str,
    ) -> tuple[Trace, ExecutionResult, str, str, int] | None:
        with self.session_factory() as session:
            row = session.execute(
                self._saved_trace_statement().where(TraceRow.id == trace_id)
            ).first()
            return self._saved_trace(row) if row else None

    def _saved_trace_statement(self):
        return (
            select(TraceRow, ExecutionResultRow, TrialRow)
            .join(
                ExecutionResultRow,
                ExecutionResultRow.id == TraceRow.execution_result_id,
            )
            .join(TrialRow, TrialRow.id == ExecutionResultRow.trial_id)
            .where(TraceRow.project_id == self.project_id)
        )

    @staticmethod
    def _saved_trace(row) -> tuple[Trace, ExecutionResult, str, str, int]:
        trace_row, execution_row, trial_row = row
        return (
            Trace.model_validate(trace_row.payload),
            ExecutionResult.model_validate(execution_row.payload),
            trial_row.run_id,
            trial_row.case_key,
            trial_row.trial_index,
        )

    def start_evaluation_batch(self, batch: EvaluationBatch) -> EvaluationBatch:
        with self.session_factory() as session, session.begin():
            existing_row = session.get(EvaluationBatchRow, batch.id)
            if existing_row is not None:
                return self._batch_from_row(existing_row)
            if batch.kind == EvaluationBatchKind.MAIN:
                session.scalar(
                    select(TrialRow)
                    .where(TrialRow.id == batch.trial_id)
                    .with_for_update()
                )
                existing = session.scalar(
                    select(EvaluationBatchRow).where(
                        EvaluationBatchRow.project_id == self.project_id,
                        EvaluationBatchRow.trial_id == batch.trial_id,
                        EvaluationBatchRow.kind == EvaluationBatchKind.MAIN.value,
                    )
                )
                if existing is not None:
                    return self._batch_from_row(existing)
            session.add(
                EvaluationBatchRow(
                    id=batch.id,
                    project_id=self.project_id,
                    execution_result_id=batch.execution_result_id,
                    trial_id=batch.trial_id,
                    status=batch.status.value,
                    kind=batch.kind.value,
                    evaluator_version_ids=batch.evaluator_version_ids,
                    judge_config_version_ids=batch.judge_config_version_ids,
                    is_official=batch.is_official,
                    supersedes_batch_id=batch.supersedes_batch_id,
                    config_sha256=batch.config_sha256,
                    created_at=batch.created_at,
                    finished_at=batch.finished_at,
                )
            )
            return batch

    def save_evaluation_attempt(self, attempt: EvaluationAttempt) -> None:
        with self.session_factory() as session, session.begin():
            existing = session.get(EvaluationAttemptRow, attempt.id)
            if existing is None:
                session.add(
                    EvaluationAttemptRow(
                        id=attempt.id,
                        project_id=self.project_id,
                        evaluation_batch_id=attempt.evaluation_batch_id,
                        evaluator_version_id=attempt.evaluator_version_id,
                        attempt_no=attempt.attempt_no,
                        status=attempt.status.value,
                        error_json=(
                            attempt.error.model_dump(mode="json")
                            if attempt.error
                            else None
                        ),
                        started_at=attempt.started_at,
                        finished_at=attempt.finished_at,
                    )
                )
            else:
                existing.status = attempt.status.value
                existing.error_json = (
                    attempt.error.model_dump(mode="json") if attempt.error else None
                )
                existing.finished_at = attempt.finished_at

    def allocate_evaluation_attempt(
        self,
        *,
        batch_id: str,
        evaluator_version_id: str,
    ) -> EvaluationAttempt:
        with self.session_factory() as session, session.begin():
            batch = session.scalar(
                select(EvaluationBatchRow)
                .where(
                    EvaluationBatchRow.project_id == self.project_id,
                    EvaluationBatchRow.id == batch_id,
                )
                .with_for_update()
            )
            if batch is None:
                raise RepositoryError("evaluation batch not found")
            attempt_no = (
                session.scalar(
                    select(func.max(EvaluationAttemptRow.attempt_no)).where(
                        EvaluationAttemptRow.project_id == self.project_id,
                        EvaluationAttemptRow.evaluation_batch_id == batch_id,
                        EvaluationAttemptRow.evaluator_version_id
                        == evaluator_version_id,
                    )
                )
                or 0
            ) + 1
            attempt = EvaluationAttempt(
                evaluation_batch_id=batch_id,
                evaluator_version_id=evaluator_version_id,
                attempt_no=attempt_no,
            )
            session.add(
                EvaluationAttemptRow(
                    id=attempt.id,
                    project_id=self.project_id,
                    evaluation_batch_id=attempt.evaluation_batch_id,
                    evaluator_version_id=attempt.evaluator_version_id,
                    attempt_no=attempt.attempt_no,
                    status=attempt.status.value,
                    started_at=attempt.started_at,
                )
            )
            return attempt

    def list_evaluation_attempts(self, batch_id: str) -> list[EvaluationAttempt]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(EvaluationAttemptRow)
                .where(
                    EvaluationAttemptRow.project_id == self.project_id,
                    EvaluationAttemptRow.evaluation_batch_id == batch_id,
                )
                .order_by(EvaluationAttemptRow.started_at)
            ).all()
            return [
                EvaluationAttempt(
                    id=row.id,
                    evaluation_batch_id=row.evaluation_batch_id,
                    evaluator_version_id=row.evaluator_version_id,
                    attempt_no=row.attempt_no,
                    status=EvaluationAttemptStatus(row.status),
                    error=(
                        _error_info(row.error_json) if row.error_json else None
                    ),
                    started_at=_utc(row.started_at),
                    finished_at=_optional_utc(row.finished_at),
                )
                for row in rows
            ]

    def commit_evaluation_results(
        self,
        batch: EvaluationBatch,
        results: list[EvaluationResult],
    ) -> list[EvaluationResult]:
        with self.session_factory() as session, session.begin():
            batch_row = session.scalar(
                select(EvaluationBatchRow)
                .where(
                    EvaluationBatchRow.project_id == self.project_id,
                    EvaluationBatchRow.id == batch.id,
                )
                .with_for_update()
            )
            if batch_row is None:
                raise RepositoryError("evaluation batch not found")
            existing_count = session.scalar(
                select(func.count(ScoreRow.id))
                .join(
                    EvaluationResultRow,
                    EvaluationResultRow.id == ScoreRow.evaluation_result_id,
                )
                .where(EvaluationResultRow.evaluation_batch_id == batch.id)
            )
            if existing_count:
                rows = session.execute(
                    select(EvaluationResultRow, ScoreRow)
                    .join(
                        ScoreRow,
                        ScoreRow.evaluation_result_id == EvaluationResultRow.id,
                    )
                    .where(
                        EvaluationResultRow.project_id == self.project_id,
                        EvaluationResultRow.evaluation_batch_id == batch.id,
                    )
                    .order_by(EvaluationResultRow.created_at)
                ).all()
                return [
                    self._result_from_rows(result_row, score_row)
                    for result_row, score_row in rows
                ]
            batch_row.status = batch.status.value
            batch_row.finished_at = batch.finished_at
            for result in results:
                attempt_no = (
                    session.scalar(
                        select(EvaluationAttemptRow.attempt_no).where(
                            EvaluationAttemptRow.id == result.evaluation_attempt_id
                        )
                    )
                    if result.evaluation_attempt_id
                    else 1
                ) or 1
                session.add(
                    EvaluationResultRow(
                        id=result.id,
                        project_id=self.project_id,
                        evaluation_batch_id=result.evaluation_batch_id,
                        evaluation_attempt_id=result.evaluation_attempt_id,
                        execution_result_id=result.execution_result_id,
                        evaluator_version_id=result.evaluator_version_id,
                        judge_config_version_id=result.judge_config_version_id,
                        attempt_no=attempt_no,
                        status=result.status.value,
                        error_json=(
                            result.error.model_dump(mode="json")
                            if result.error
                            else None
                        ),
                        usage_json={**result.usage.model_dump(mode="json"), "telemetryVersion": 2},
                        created_at=result.created_at,
                    )
                )
                session.flush()
                session.add(
                    ScoreRow(
                        id=str(uuid4()),
                        project_id=self.project_id,
                        evaluation_result_id=result.id,
                        metric_key=result.score.metric_key,
                        metric_name=result.score.metric_name,
                        value_type=result.score.value.value_type.value,
                        numeric_value=result.score.value.numeric,
                        boolean_value=result.score.value.boolean,
                        categorical_value=result.score.value.categorical,
                        json_value=result.score.value.json_value,
                        normalized_value=result.score.normalized,
                        status=result.score.status.value,
                        threshold_value=result.score.threshold,
                        reason=result.score.reason,
                        evidence_json=result.score.evidence,
                        created_at=result.created_at,
                    )
                )
            return results

    def complete_claim(self, claim: TrialClaim, trial: Trial) -> None:
        with self.session_factory() as session, session.begin():
            attempt = self._validate_claim_row(session, claim, require_running=False)
            row = session.get(TrialRow, claim.trial.id)
            assert row is not None
            row.status = trial.status.value
            row.error_json = trial.error.model_dump(mode="json") if trial.error else None
            row.evaluation_batch_id = trial.evaluation_batch_id
            row.active_attempt_id = None
            row.updated_at = utc_now()
            attempt.status = self._attempt_status_for_trial(trial.status).value
            attempt.finished_at = utc_now()

    def retry_claim(self, claim: TrialClaim, error: Any) -> bool:
        with self.session_factory() as session, session.begin():
            attempt = self._validate_claim_row(session, claim)
            trial = session.get(TrialRow, claim.trial.id)
            assert trial is not None
            attempt.status = AttemptStatus.LOST.value
            attempt.error_json = _error_dict(error)
            attempt.finished_at = utc_now()
            trial.status = TrialStatus.PENDING.value
            trial.active_attempt_id = None
            trial.updated_at = utc_now()
            session.add(
                OutboxEventRow(
                    id=str(uuid4()),
                    project_id=self.project_id,
                    event_type="EXECUTE_TRIAL",
                    aggregate_type="TRIAL",
                    aggregate_id=trial.id,
                    payload={"runId": trial.run_id, "trialId": trial.id},
                    status=OutboxEventStatus.READY.value,
                    attempt_count=0,
                    available_at=utc_now() + timedelta(seconds=1),
                    idempotency_key=f"trial:{trial.id}:retry:{attempt.attempt_no}",
                    created_at=utc_now(),
                    updated_at=utc_now(),
                )
            )
            return True

    def cancel_run(self, run_id: str) -> int:
        with self.session_factory() as session, session.begin():
            run = self._get_run_row(session, run_id)
            if run.status == RunStatus.CANCELLED.value:
                return 0
            if run.status not in {RunStatus.QUEUED.value, RunStatus.RUNNING.value}:
                raise StateConflictError(
                    f"run in {run.status} state cannot be cancelled"
                )
            run.status = RunStatus.CANCELLED.value
            run.finished_at = utc_now()
            pending = session.scalars(
                select(TrialRow)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.run_id == run_id,
                    TrialRow.status == TrialStatus.PENDING.value,
                )
                .with_for_update()
            ).all()
            for trial in pending:
                trial.status = TrialStatus.CANCELLED.value
                trial.updated_at = utc_now()
            return len(pending)

    def save_trial(self, trial: Trial) -> None:
        with self.session_factory() as session, session.begin():
            row = session.get(TrialRow, trial.id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("trial not found")
            row.status = trial.status.value
            row.error_json = trial.error.model_dump(mode="json") if trial.error else None
            row.execution_result_id = trial.execution_result_id
            row.evaluation_batch_id = trial.evaluation_batch_id
            row.updated_at = utc_now()

    def fail_trial_initialization(
        self,
        *,
        run_id: str,
        trial_id: str,
        error: Any,
    ) -> bool:
        with self.session_factory() as session, session.begin():
            trial = session.scalar(
                select(TrialRow)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.run_id == run_id,
                    TrialRow.id == trial_id,
                )
                .with_for_update()
            )
            if trial is None:
                raise RepositoryError("trial not found")
            if trial.status in {
                TrialStatus.COMPLETED.value,
                TrialStatus.COMPLETED_WITH_ERRORS.value,
                TrialStatus.TARGET_FAILED.value,
                TrialStatus.PLATFORM_FAILED.value,
                TrialStatus.CANCELLED.value,
            }:
                return False
            now = utc_now()
            if trial.active_attempt_id:
                attempt = session.get(AttemptRow, trial.active_attempt_id)
                if attempt is not None:
                    attempt.status = AttemptStatus.LOST.value
                    attempt.error_json = _error_dict(error)
                    attempt.finished_at = now
            trial.status = TrialStatus.PLATFORM_FAILED.value
            trial.error_json = _error_dict(error)
            trial.active_attempt_id = None
            trial.updated_at = now
            return True

    def save_run(self, run: EvaluationRun) -> None:
        with self.session_factory() as session, session.begin():
            row = self._get_run_row(session, run.id)
            row.status = run.status.value
            row.started_at = run.started_at
            row.finished_at = run.finished_at

    def save_summary(self, summary: RunSummary) -> None:
        with self.session_factory() as session, session.begin():
            statement = insert(RunSummaryRow).values(
                run_id=summary.run_id,
                project_id=self.project_id,
                payload=summary.model_dump(mode="json"),
            )
            session.execute(
                statement.on_conflict_do_update(
                    index_elements=[RunSummaryRow.run_id],
                    set_={
                        "payload": statement.excluded.payload,
                        "updated_at": utc_now(),
                    },
                )
            )

    def get_summary(self, run_id: str) -> RunSummary:
        with self.session_factory() as session:
            row = session.get(RunSummaryRow, run_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("run summary not found")
            return RunSummary.from_storage(row.payload)

    def list_batches(self, execution_result_id: str) -> list[EvaluationBatch]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(EvaluationBatchRow)
                .where(
                    EvaluationBatchRow.project_id == self.project_id,
                    EvaluationBatchRow.execution_result_id == execution_result_id,
                )
                .order_by(EvaluationBatchRow.created_at)
            ).all()
            return [self._batch_from_row(row) for row in rows]

    def get_batch(self, batch_id: str) -> EvaluationBatch:
        with self.session_factory() as session:
            row = session.get(EvaluationBatchRow, batch_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("evaluation batch not found")
            return self._batch_from_row(row)

    def get_main_batch_for_trial(self, trial_id: str) -> EvaluationBatch | None:
        with self.session_factory() as session:
            row = session.scalar(
                select(EvaluationBatchRow).where(
                    EvaluationBatchRow.project_id == self.project_id,
                    EvaluationBatchRow.trial_id == trial_id,
                    EvaluationBatchRow.kind == EvaluationBatchKind.MAIN.value,
                )
            )
            return self._batch_from_row(row) if row else None

    def list_results(self, batch_id: str) -> list[EvaluationResult]:
        return self.report_results({batch_id}).get(batch_id, [])

    def report_results(self, batch_ids: set[str]) -> dict[str, list[EvaluationResult]]:
        grouped: dict[str, list[EvaluationResult]] = {}
        if not batch_ids:
            return grouped
        with self.session_factory() as session:
            rows = session.execute(
                select(EvaluationResultRow, ScoreRow)
                .join(ScoreRow, ScoreRow.evaluation_result_id == EvaluationResultRow.id)
                .where(
                    EvaluationResultRow.project_id == self.project_id,
                    EvaluationResultRow.evaluation_batch_id.in_(batch_ids),
                )
                .order_by(EvaluationResultRow.created_at)
            ).all()
            for result, score in rows:
                grouped.setdefault(result.evaluation_batch_id, []).append(
                    self._result_from_rows(result, score)
                )
            return grouped

    def list_pending_outbox(self, run_id: str) -> list[str]:
        del run_id
        with self.session_factory() as session:
            return list(
                session.scalars(
                    select(OutboxEventRow.aggregate_id).where(
                        OutboxEventRow.project_id == self.project_id,
                        OutboxEventRow.status == OutboxEventStatus.READY.value,
                        OutboxEventRow.available_at <= utc_now(),
                    )
                ).all()
            )

    def claim_outbox_batch(
        self,
        *,
        dispatcher_id: str,
        limit: int = 20,
        lease_seconds: float = 60,
    ) -> list[OutboxEvent]:
        with self.session_factory() as session, session.begin():
            now = datetime.now(UTC)
            rows = session.scalars(
                select(OutboxEventRow)
                .where(
                    OutboxEventRow.project_id == self.project_id,
                    OutboxEventRow.status == OutboxEventStatus.READY.value,
                    OutboxEventRow.available_at <= now,
                )
                .order_by(OutboxEventRow.available_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).all()
            events = []
            for row in rows:
                token = str(uuid4())
                row.status = OutboxEventStatus.PROCESSING.value
                row.lease_token = token
                row.lease_expires_at = now + timedelta(seconds=lease_seconds)
                row.attempt_count += 1
                row.updated_at = now
                events.append(self._outbox_from_row(row))
            return events

    def mark_outbox_dispatched(self, event_id: str, lease_token: str) -> None:
        with self.session_factory() as session, session.begin():
            row = self._get_outbox_lease_row(session, event_id, lease_token)
            row.status = OutboxEventStatus.DISPATCHED.value
            row.lease_token = None
            row.lease_expires_at = None
            row.updated_at = utc_now()

    def mark_outbox_failed(
        self,
        event_id: str,
        lease_token: str,
        error: str,
        *,
        max_attempts: int = 8,
    ) -> None:
        with self.session_factory() as session, session.begin():
            row = self._get_outbox_lease_row(session, event_id, lease_token)
            dead = row.attempt_count >= max_attempts
            row.status = (
                OutboxEventStatus.DEAD.value
                if dead
                else OutboxEventStatus.READY.value
            )
            row.available_at = utc_now() + timedelta(
                seconds=min(300, 2 ** max(0, row.attempt_count))
            )
            row.last_error = error[:2000]
            row.lease_token = None
            row.lease_expires_at = None
            row.updated_at = utc_now()

    def recover_expired_outbox(self) -> int:
        with self.session_factory() as session, session.begin():
            result = session.execute(
                update(OutboxEventRow)
                .where(
                    OutboxEventRow.project_id == self.project_id,
                    OutboxEventRow.status == OutboxEventStatus.PROCESSING.value,
                    OutboxEventRow.lease_expires_at < utc_now(),
                )
                .values(
                    status=OutboxEventStatus.READY.value,
                    lease_token=None,
                    lease_expires_at=None,
                    available_at=utc_now(),
                    updated_at=utc_now(),
                )
            )
            return result.rowcount

    def recover_expired_attempts(self) -> int:
        with self.session_factory() as session, session.begin():
            now = utc_now()
            attempts = session.scalars(
                select(AttemptRow)
                .where(
                    AttemptRow.project_id == self.project_id,
                    AttemptRow.status == AttemptStatus.RUNNING.value,
                    AttemptRow.lease_expires_at < now,
                )
                .with_for_update(skip_locked=True)
            ).all()
            for attempt in attempts:
                attempt.status = AttemptStatus.LOST.value
                attempt.finished_at = now
                trial = session.get(TrialRow, attempt.trial_id)
                if trial is None:
                    continue
                if trial.execution_result_id:
                    trial.status = TrialStatus.EVALUATING.value
                    event_type = "SCORE_EXISTING"
                else:
                    trial.status = TrialStatus.PENDING.value
                    event_type = "EXECUTE_TRIAL"
                trial.active_attempt_id = None
                trial.updated_at = now
                session.add(
                    OutboxEventRow(
                        id=str(uuid4()),
                        project_id=self.project_id,
                        event_type=event_type,
                        aggregate_type="TRIAL",
                        aggregate_id=trial.id,
                        payload={"runId": trial.run_id, "trialId": trial.id},
                        status=OutboxEventStatus.READY.value,
                        attempt_count=0,
                        available_at=now,
                        idempotency_key=f"trial:{trial.id}:recover:{attempt.attempt_no}",
                        created_at=now,
                        updated_at=now,
                    )
                )
            return len(attempts)

    def recover_unscored_trials(self) -> int:
        with self.session_factory() as session, session.begin():
            rows = session.scalars(
                select(TrialRow)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.status.in_(
                        [TrialStatus.EXECUTED.value, TrialStatus.EVALUATING.value]
                    ),
                    TrialRow.execution_result_id.is_not(None),
                    TrialRow.evaluation_batch_id.is_(None),
                )
                .with_for_update(skip_locked=True)
            ).all()
            now = utc_now()
            for trial in rows:
                trial.status = TrialStatus.EVALUATING.value
                trial.updated_at = now
                session.add(
                    OutboxEventRow(
                        id=str(uuid4()),
                        project_id=self.project_id,
                        event_type="SCORE_EXISTING",
                        aggregate_type="TRIAL",
                        aggregate_id=trial.id,
                        payload={"runId": trial.run_id, "trialId": trial.id},
                        status=OutboxEventStatus.READY.value,
                        attempt_count=0,
                        available_at=now,
                        idempotency_key=f"trial:{trial.id}:score-recovery",
                        created_at=now,
                        updated_at=now,
                    )
                )
            return len(rows)

    def recover_orphan_pending_trials(self, *, stale_seconds: int = 30) -> int:
        with self.session_factory() as session, session.begin():
            outstanding = select(OutboxEventRow.aggregate_id).where(
                OutboxEventRow.project_id == self.project_id,
                OutboxEventRow.status.in_(
                    [
                        OutboxEventStatus.READY.value,
                        OutboxEventStatus.PROCESSING.value,
                    ]
                ),
            )
            rows = session.scalars(
                select(TrialRow)
                .where(
                    TrialRow.project_id == self.project_id,
                    TrialRow.status == TrialStatus.PENDING.value,
                    TrialRow.updated_at < utc_now() - timedelta(seconds=stale_seconds),
                    TrialRow.id.notin_(outstanding),
                )
                .with_for_update(skip_locked=True)
            ).all()
            now = utc_now()
            for trial in rows:
                session.add(
                    OutboxEventRow(
                        id=str(uuid4()),
                        project_id=self.project_id,
                        event_type="EXECUTE_TRIAL",
                        aggregate_type="TRIAL",
                        aggregate_id=trial.id,
                        payload={"runId": trial.run_id, "trialId": trial.id},
                        status=OutboxEventStatus.READY.value,
                        attempt_count=0,
                        available_at=now,
                        idempotency_key=f"trial:{trial.id}:orphan:{trial.updated_at.isoformat()}",
                        created_at=now,
                        updated_at=now,
                    )
                )
                trial.updated_at = now
            return len(rows)

    def create_dataset(self, name: str, kind: str, description: str | None) -> str:
        with self.session_factory() as session, session.begin():
            row = DatasetRow(
                id=str(uuid4()),
                project_id=self.project_id,
                name=name,
                kind=kind,
                description=description,
            )
            session.add(row)
            return row.id

    def create_benchmark(
        self, name: str, benchmark_type: str, description: str | None
    ) -> str:
        with self.session_factory() as session, session.begin():
            row = BenchmarkRow(
                id=str(uuid4()),
                project_id=self.project_id,
                name=name,
                benchmark_type=benchmark_type,
                description=description,
            )
            session.add(row)
            return row.id

    def create_target(self, name: str, target_type: str) -> str:
        with self.session_factory() as session, session.begin():
            row = TargetRow(
                id=str(uuid4()),
                project_id=self.project_id,
                name=name,
                target_type=target_type,
            )
            session.add(row)
            return row.id

    def publish_version(self, kind: str, version_id: str) -> None:
        table = {
            "dataset": DatasetVersionRow,
            "benchmark": BenchmarkVersionRow,
            "target": TargetVersionRow,
            "model_provider": ModelProviderVersionRow,
        }.get(kind)
        if table is None:
            raise ValueError("unsupported version kind")
        with self.session_factory() as session, session.begin():
            row = session.get(table, version_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("version not found")
            row.status = "PUBLISHED"
            row.published_at = utc_now()

    def create_project(
        self,
        name: str,
        token_hash: str,
        category: str = "未分类",
    ) -> Project:
        with self.session_factory() as session, session.begin():
            row = ProjectRow(
                id=str(uuid4()),
                name=name,
                category=category,
                token_hash=token_hash,
                settings={},
            )
            session.add(row)
            return Project(
                id=row.id,
                name=row.name,
                category=category,
                created_at=utc_now(),
            )

    @staticmethod
    def project_by_token_hash(
        session_factory: sessionmaker[Session], token_hash: str
    ) -> Project | None:
        with session_factory() as session:
            row = session.scalar(
                select(ProjectRow).where(ProjectRow.token_hash == token_hash)
            )
            return _project_from_row(row) if row else None

    @staticmethod
    def project_by_id(
        session_factory: sessionmaker[Session], project_id: str
    ) -> Project | None:
        with session_factory() as session:
            row = session.get(ProjectRow, project_id)
            return _project_from_row(row) if row else None

    @staticmethod
    def list_projects(session_factory: sessionmaker[Session]) -> list[Project]:
        with session_factory() as session:
            rows = session.scalars(select(ProjectRow).order_by(ProjectRow.created_at)).all()
            return [_project_from_row(row) for row in rows]

    @staticmethod
    def save_operator_session(
        session_factory: sessionmaker[Session],
        *,
        token_hash: str,
        username: str,
        expires_at: datetime,
    ) -> None:
        with session_factory() as session, session.begin():
            session.execute(
                delete(OperatorSessionRow).where(OperatorSessionRow.expires_at <= utc_now())
            )
            session.add(
                OperatorSessionRow(
                    token_hash=token_hash,
                    username=username,
                    expires_at=expires_at,
                )
            )

    @staticmethod
    def operator_username(
        session_factory: sessionmaker[Session], token_hash: str
    ) -> str | None:
        with session_factory() as session:
            row = session.get(OperatorSessionRow, token_hash)
            if row is None or _utc(row.expires_at) <= utc_now():
                return None
            return row.username

    def get_idempotency(self, key: str, request_hash: str) -> dict[str, Any] | None:
        with self.session_factory() as session:
            row = session.get(IdempotencyKeyRow, (self.project_id, key))
            if row is None:
                return None
            if row.request_hash != request_hash:
                raise RepositoryError("idempotency key was reused with another request")
            return row.response_json

    def save_idempotency(
        self, key: str, request_hash: str, response_json: dict[str, Any]
    ) -> None:
        with self.session_factory() as session, session.begin():
            session.merge(
                IdempotencyKeyRow(
                    project_id=self.project_id,
                    key=key,
                    request_hash=request_hash,
                    response_json=response_json,
                )
            )

    def enqueue_outbox_event(
        self,
        event: OutboxEvent,
        *,
        idempotency_key: str,
        request_hash: str,
        response_json: dict[str, Any],
    ) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            existing = session.get(
                IdempotencyKeyRow, (self.project_id, idempotency_key)
            )
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise RepositoryError(
                        "idempotency key was reused with another request"
                    )
                return existing.response_json
            session.add(
                OutboxEventRow(
                    id=event.id,
                    project_id=self.project_id,
                    event_type=event.event_type,
                    aggregate_type=event.aggregate_type,
                    aggregate_id=event.aggregate_id,
                    payload=event.payload,
                    status=event.status.value,
                    attempt_count=event.attempt_count,
                    available_at=event.available_at,
                    idempotency_key=event.idempotency_key,
                    created_at=event.created_at,
                    updated_at=event.updated_at,
                )
            )
            session.add(
                IdempotencyKeyRow(
                    project_id=self.project_id,
                    key=idempotency_key,
                    request_hash=request_hash,
                    response_json=response_json,
                )
            )
            return response_json

    def list_datasets(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(DatasetRow)
                .where(DatasetRow.project_id == self.project_id)
                .order_by(DatasetRow.created_at.desc())
            ).all()
            versions = session.scalars(
                select(DatasetVersionRow).where(DatasetVersionRow.project_id == self.project_id)
            ).all()
            latest_count: dict[str, tuple[int, str, int]] = {}
            for version in versions:
                current = latest_count.get(version.dataset_id)
                if current is None or version.version_no > current[0]:
                    latest_count[version.dataset_id] = (
                        version.version_no,
                        version.id,
                        version.case_count,
                    )
            version_ids = [item[1] for item in latest_count.values()]
            markers: dict[str, list[str]] = {}
            case_types: dict[str, set[str]] = {}
            if version_ids:
                case_rows = session.execute(
                    select(
                        TestCaseRow.dataset_version_id,
                        TestCaseRow.case_type,
                        TestCaseRow.metadata_json,
                    ).where(TestCaseRow.dataset_version_id.in_(version_ids))
                ).all()
                version_to_dataset = {
                    item[1]: dataset_id for dataset_id, item in latest_count.items()
                }
                for version_id, case_type, metadata in case_rows:
                    dataset_id = version_to_dataset.get(version_id)
                    if dataset_id is None:
                        continue
                    if case_type:
                        case_types.setdefault(dataset_id, set()).add(str(case_type))
                    if not isinstance(metadata, dict):
                        continue
                    marker = str(metadata.get("sourceFormat") or metadata.get("sourcePath") or "")
                    if marker:
                        markers.setdefault(dataset_id, []).append(marker)
            listed = []
            for row in rows:
                _version_no, _version_id, case_count = latest_count.get(row.id, (0, "", 0))
                listed.append(
                    {
                        "id": row.id,
                        "name": row.name,
                        "kind": row.kind,
                        "description": row.description,
                        "caseCount": case_count,
                        "caseTypes": sorted(case_types.get(row.id, set())),
                        "dataType": (
                            "未导入"
                            if case_count == 0
                            else describe_dataset_style(markers.get(row.id, []))
                        ),
                    }
                )
            return listed

    def update_dataset(
        self,
        dataset_id: str,
        *,
        name: str | None,
        kind: str | None,
        description: str | None,
    ) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            row = session.get(DatasetRow, dataset_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("dataset not found")
            if name is not None:
                row.name = name
            if kind is not None:
                row.kind = kind
            if description is not None:
                row.description = description or None
            return {
                "id": row.id,
                "name": row.name,
                "kind": row.kind,
                "description": row.description,
            }

    def delete_dataset(self, dataset_id: str) -> None:
        with self.session_factory() as session, session.begin():
            row = session.get(DatasetRow, dataset_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("dataset not found")
            version_ids = session.scalars(
                select(DatasetVersionRow.id).where(
                    DatasetVersionRow.project_id == self.project_id,
                    DatasetVersionRow.dataset_id == dataset_id,
                )
            ).all()
            if version_ids:
                referenced = session.scalar(
                    select(BenchmarkVersionRow.id).where(
                        BenchmarkVersionRow.dataset_version_id.in_(version_ids)
                    )
                )
                if referenced is not None:
                    raise RepositoryError("数据集已被评测基准引用，不能删除")
            session.delete(row)

    def delete_target(self, target_id: str) -> None:
        with self.session_factory() as session, session.begin():
            row = session.get(TargetRow, target_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("target not found")
            version_ids = list(
                session.scalars(
                    select(TargetVersionRow.id).where(
                        TargetVersionRow.project_id == self.project_id,
                        TargetVersionRow.target_id == target_id,
                    )
                ).all()
            )
            if version_ids:
                referenced = session.scalar(
                    select(EvaluationRunRow.id).where(
                        EvaluationRunRow.project_id == self.project_id,
                        EvaluationRunRow.target_version_id.in_(version_ids),
                    )
                )
                if referenced is not None:
                    raise RepositoryError("被测系统已被测评引用，不能删除")
            session.delete(row)

    def delete_run(self, run_id: str) -> None:
        with self.session_factory() as session, session.begin():
            row = session.get(EvaluationRunRow, run_id)
            if row is None or row.project_id != self.project_id:
                raise RepositoryError("run not found")
            if row.status in {RunStatus.QUEUED.value, RunStatus.RUNNING.value}:
                raise RepositoryError("测评还在进行，不能删除")
            trial_ids = list(
                session.scalars(
                    select(TrialRow.id).where(
                        TrialRow.project_id == self.project_id,
                        TrialRow.run_id == run_id,
                    )
                ).all()
            )
            execution_ids = (
                list(
                    session.scalars(
                        select(ExecutionResultRow.id).where(
                            ExecutionResultRow.project_id == self.project_id,
                            ExecutionResultRow.trial_id.in_(trial_ids),
                        )
                    ).all()
                )
                if trial_ids
                else []
            )
            batch_ids = (
                list(
                    session.scalars(
                        select(EvaluationBatchRow.id).where(
                            EvaluationBatchRow.project_id == self.project_id,
                            EvaluationBatchRow.trial_id.in_(trial_ids),
                        )
                    ).all()
                )
                if trial_ids
                else []
            )
            result_filters = []
            if batch_ids:
                result_filters.append(EvaluationResultRow.evaluation_batch_id.in_(batch_ids))
            if execution_ids:
                result_filters.append(EvaluationResultRow.execution_result_id.in_(execution_ids))
            result_ids = (
                list(
                    session.scalars(
                        select(EvaluationResultRow.id).where(
                            EvaluationResultRow.project_id == self.project_id,
                            or_(*result_filters),
                        )
                    ).all()
                )
                if result_filters
                else []
            )
            if result_ids:
                session.execute(delete(ScoreRow).where(ScoreRow.evaluation_result_id.in_(result_ids)))
                session.execute(delete(EvaluationResultRow).where(EvaluationResultRow.id.in_(result_ids)))
            if batch_ids:
                session.execute(
                    delete(EvaluationAttemptRow).where(
                        EvaluationAttemptRow.evaluation_batch_id.in_(batch_ids)
                    )
                )
                session.execute(delete(EvaluationBatchRow).where(EvaluationBatchRow.id.in_(batch_ids)))
            if execution_ids:
                trace_ids = list(
                    session.scalars(
                        select(TraceRow.id).where(TraceRow.execution_result_id.in_(execution_ids))
                    ).all()
                )
                if trace_ids:
                    session.execute(delete(SpanRow).where(SpanRow.trace_id.in_(trace_ids)))
                    session.execute(delete(TraceRow).where(TraceRow.id.in_(trace_ids)))
                session.execute(
                    delete(ExecutionResultRow).where(ExecutionResultRow.id.in_(execution_ids))
                )
            if trial_ids:
                session.execute(delete(AttemptRow).where(AttemptRow.trial_id.in_(trial_ids)))
                session.execute(delete(TrialRow).where(TrialRow.id.in_(trial_ids)))
            aggregate_ids = [run_id, *trial_ids, *execution_ids]
            session.execute(
                delete(OutboxEventRow).where(
                    OutboxEventRow.project_id == self.project_id,
                    OutboxEventRow.aggregate_id.in_(aggregate_ids),
                )
            )
            session.delete(row)

    def dataset_structure(self, version_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            version = self._get_version_row(session, DatasetVersionRow, version_id)
            rows = session.scalars(
                select(TestCaseRow)
                .where(
                    TestCaseRow.project_id == self.project_id,
                    TestCaseRow.dataset_version_id == version_id,
                )
                .order_by(TestCaseRow.ordinal)
            ).all()
            cases = [
                {
                    "id": row.id,
                    "caseKey": row.case_key,
                    "caseType": row.case_type,
                    "targetInput": present_target_input(row.target_input),
                    "evaluationFieldNames": evaluation_field_names(row.evaluation_context),
                    "metadata": row.metadata_json,
                }
                for row in rows
            ]
            return {
                "versionId": version.id,
                "status": version.status,
                "caseCount": version.case_count,
                "folders": build_dataset_structure(cases),
            }

    def update_draft_case(
        self,
        version_id: str,
        case_id: str,
        *,
        query: str | None,
        fields: dict[str, Any],
    ) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            version, dataset = self._draft_dataset(session, version_id)
            updated = [
                apply_case_edit(case, query=query, fields=fields) if case.id == case_id else case
                for case in dataset.cases
            ]
            if not any(case.id == case_id for case in dataset.cases):
                raise RepositoryError("case not found")
            revised = self._replace_draft_cases(session, version, dataset, updated)
            case = next(item for item in revised.cases if item.id == case_id)
            return {
                "id": case.id,
                "caseKey": case.case_key,
                "query": case.target_input.query,
            }

    def delete_draft_case(self, version_id: str, case_id: str) -> None:
        with self.session_factory() as session, session.begin():
            version, dataset = self._draft_dataset(session, version_id)
            if not any(case.id == case_id for case in dataset.cases):
                raise RepositoryError("case not found")
            self._replace_draft_cases(
                session,
                version,
                dataset,
                [case for case in dataset.cases if case.id != case_id],
            )

    def _draft_dataset(
        self, session: Session, version_id: str
    ) -> tuple[DatasetVersionRow, DatasetVersion]:
        version = self._get_version_row(session, DatasetVersionRow, version_id)
        if version.status != "DRAFT":
            raise RepositoryError("已发布的版本不能直接修改，请先解冻")
        return version, self._dataset_from_rows(session, version)

    def unfreeze_dataset_version(self, version_id: str) -> None:
        with self.session_factory() as session, session.begin():
            version = self._get_version_row(session, DatasetVersionRow, version_id)
            referenced = session.scalar(
                select(BenchmarkVersionRow.id).where(
                    BenchmarkVersionRow.dataset_version_id == version_id
                )
            )
            if referenced is not None:
                raise RepositoryError("数据集已被评测基准引用，不能解冻")
            version.status = "DRAFT"
            version.published_at = None

    def add_draft_case(self, version_id: str, case: TestCase) -> dict[str, Any]:
        with self.session_factory() as session, session.begin():
            version, dataset = self._draft_dataset(session, version_id)
            revised = self._replace_draft_cases(session, version, dataset, [*dataset.cases, case])
            return {
                "id": case.id,
                "versionId": revised.id,
                "caseKey": case.case_key,
                "caseCount": len(revised.cases),
            }

    def _replace_draft_cases(
        self,
        session: Session,
        version: DatasetVersionRow,
        dataset: DatasetVersion,
        cases: list,
    ) -> DatasetVersion:
        revised = DatasetVersion(
            id=dataset.id,
            dataset_id=dataset.dataset_id,
            version=dataset.version,
            cases=cases,
            created_at=dataset.created_at,
        )
        kept = {case.id: case for case in revised.cases}
        existing = session.scalars(
            select(TestCaseRow).where(TestCaseRow.dataset_version_id == version.id)
        ).all()
        seen = {row.id for row in existing}
        for row in existing:
            if row.id not in kept:
                session.delete(row)
                continue
            case = kept[row.id]
            row.target_input = case.target_input.model_dump(mode="json")
            row.case_key = case.case_key
            row.ordinal = revised.cases.index(case)
        for ordinal, case in enumerate(revised.cases):
            if case.id in seen:
                continue
            session.add(
                TestCaseRow(
                    id=case.id,
                    project_id=self.project_id,
                    dataset_version_id=version.id,
                    ordinal=ordinal,
                    case_key=case.case_key,
                    case_type=case.case_type.value,
                    capabilities=sorted(item.value for item in case.capabilities),
                    target_input=case.target_input.model_dump(mode="json"),
                    evaluation_context=case.evaluation_context.model_dump(mode="json"),
                    environment_initialization=(
                        case.environment_initialization.model_dump(mode="json")
                        if case.environment_initialization
                        else None
                    ),
                    metadata_json=case.metadata,
                )
            )
        version.content_sha256 = revised.content_sha256
        version.case_count = len(revised.cases)
        return revised

    def list_benchmarks(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(BenchmarkRow)
                .where(BenchmarkRow.project_id == self.project_id)
                .order_by(BenchmarkRow.created_at.desc())
            ).all()
            return [
                {
                    "id": row.id,
                    "name": row.name,
                    "benchmarkType": row.benchmark_type,
                    "description": row.description,
                }
                for row in rows
            ]

    def list_targets(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(TargetRow)
                .where(TargetRow.project_id == self.project_id)
                .order_by(TargetRow.created_at.desc())
            ).all()
            return [
                {
                    "id": row.id,
                    "name": row.name,
                    "targetType": row.target_type,
                }
                for row in rows
            ]

    def list_versions(self, kind: str, resource_id: str) -> list[dict[str, Any]]:
        table = {
            "dataset": DatasetVersionRow,
            "benchmark": BenchmarkVersionRow,
            "target": TargetVersionRow,
            "model_provider": ModelProviderVersionRow,
        }.get(kind)
        if table is None:
            raise ValueError("unsupported version kind")
        parent_column = {
            DatasetVersionRow: DatasetVersionRow.dataset_id,
            BenchmarkVersionRow: BenchmarkVersionRow.benchmark_id,
            TargetVersionRow: TargetVersionRow.target_id,
            ModelProviderVersionRow: ModelProviderVersionRow.provider_id,
        }[table]
        with self.session_factory() as session:
            rows = session.scalars(
                select(table)
                .where(
                    table.project_id == self.project_id,
                    parent_column == resource_id,
                )
                .order_by(table.version_no.desc())
            ).all()
            listed = []
            for row in rows:
                item = {
                    "id": row.id,
                    "version": row.version_no,
                    "status": getattr(row, "status", "PUBLISHED"),
                    "createdAt": _utc(row.created_at).isoformat(),
                }
                case_count = getattr(row, "case_count", None)
                if isinstance(case_count, int):
                    item["caseCount"] = case_count
                adapter_name = getattr(row, "adapter_name", None)
                if isinstance(adapter_name, str):
                    item["adapterName"] = adapter_name
                listed.append(item)
            return listed

    def describe_target_version(self, version_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            row = self._get_version_row(session, TargetVersionRow, version_id)
            return {
                "id": row.id,
                "targetId": row.target_id,
                "version": row.version_no,
                "status": row.status,
                "adapterName": row.adapter_name,
                "adapterConfig": row.adapter_config,
                "capabilities": sorted(row.capabilities),
                "configSha256": row.config_sha256,
                "createdAt": _utc(row.created_at).isoformat(),
            }

    def describe_benchmark_version(self, version_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            row = self._get_version_row(session, BenchmarkVersionRow, version_id)
            return {
                "id": row.id,
                "benchmarkId": row.benchmark_id,
                "version": row.version_no,
                "status": row.status,
                "datasetVersionId": row.dataset_version_id,
                "evaluatorVersionIds": row.evaluator_version_ids,
                "trialsPerCase": row.trials_per_case,
                "metricPolicy": row.metric_policy,
                "ragMode": row.rag_mode,
                "configSha256": row.config_sha256,
                "createdAt": _utc(row.created_at).isoformat(),
            }

    def describe_model_provider_version(self, version_id: str) -> dict[str, Any]:
        with self.session_factory() as session:
            row = self._get_version_row(session, ModelProviderVersionRow, version_id)
            return {
                "id": row.id,
                "providerId": row.provider_id,
                "version": row.version_no,
                "name": row.name,
                "providerName": row.provider_name,
                "purpose": row.purpose,
                "baseUrl": row.base_url,
                "modelId": row.model_id,
                "modelVersion": row.model_version,
                "secretRef": row.secret_ref,
                "timeoutSeconds": row.timeout_seconds,
                "maxTokens": row.max_tokens,
                "temperature": row.temperature,
                "maxConcurrency": row.max_concurrency,
                "maxRetries": row.max_retries,
                "embeddingDimensions": row.embedding_dimensions,
                "allowedHosts": row.allowed_hosts,
                "capabilities": sorted(row.capabilities),
                "extraParams": row.extra_params,
                "configSha256": row.config_sha256,
                "createdAt": _utc(row.created_at).isoformat(),
            }

    def count_test_cases(self, dataset_version_id: str) -> int:
        with self.session_factory() as session:
            self._get_version_row(session, DatasetVersionRow, dataset_version_id)
            return int(
                session.scalar(
                    select(func.count())
                    .select_from(TestCaseRow)
                    .where(
                        TestCaseRow.project_id == self.project_id,
                        TestCaseRow.dataset_version_id == dataset_version_id,
                    )
                )
                or 0
            )

    def next_version_no(self, kind: str, resource_id: str) -> int:
        table = {
            "dataset": DatasetVersionRow,
            "benchmark": BenchmarkVersionRow,
            "target": TargetVersionRow,
            "model_provider": ModelProviderVersionRow,
        }.get(kind)
        if table is None:
            raise ValueError("unsupported version kind")
        parent_column = {
            DatasetVersionRow: DatasetVersionRow.dataset_id,
            BenchmarkVersionRow: BenchmarkVersionRow.benchmark_id,
            TargetVersionRow: TargetVersionRow.target_id,
            ModelProviderVersionRow: ModelProviderVersionRow.provider_id,
        }[table]
        with self.session_factory() as session:
            current = session.scalar(
                select(func.max(table.version_no)).where(
                    table.project_id == self.project_id,
                    parent_column == resource_id,
                )
            )
            return (current or 0) + 1

    def list_test_cases(
        self, dataset_version_id: str, *, limit: int = 50, offset: int = 0
    ) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(TestCaseRow)
                .where(
                    TestCaseRow.project_id == self.project_id,
                    TestCaseRow.dataset_version_id == dataset_version_id,
                )
                .order_by(TestCaseRow.id)
                .limit(limit)
                .offset(offset)
            ).all()
            return [
                {
                    "id": row.id,
                    "caseKey": row.case_key,
                    "caseType": row.case_type,
                    "targetInput": present_target_input(row.target_input),
                    "evaluationFieldNames": evaluation_field_names(row.evaluation_context),
                    "metadata": row.metadata_json,
                }
                for row in rows
            ]

    def list_evaluator_versions(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(EvaluatorVersionRow)
                .where(EvaluatorVersionRow.project_id == self.project_id)
                .order_by(EvaluatorVersionRow.name)
            ).all()
            return [
                {
                    "id": row.id,
                    "name": row.name,
                    "version": row.version_no,
                    "appliesTo": row.applies_to,
                    "requiredFields": row.required_fields,
                    "supportedModes": row.supported_modes,
                    "config": row.config_json,
                }
                for row in rows
            ]

    def dump_state(self) -> dict[str, Any]:
        raise NotImplementedError("PostgresRepository does not export file state")

    @classmethod
    def load_state(cls, state: dict[str, Any]) -> PostgresRepository:
        del state
        raise NotImplementedError("PostgresRepository does not load file state")

    def _ensure_dataset_parent(self, session: Session, dataset_id: str) -> None:
        if session.get(DatasetRow, dataset_id) is None:
            session.add(
                DatasetRow(
                    id=dataset_id,
                    project_id=self.project_id,
                    name=dataset_id,
                    kind="CUSTOM",
                    description=None,
                )
            )
            session.flush()

    def _ensure_benchmark_parent(
        self,
        session: Session,
        benchmark_id: str,
        benchmark_type: str,
        description: str | None,
    ) -> None:
        if session.get(BenchmarkRow, benchmark_id) is None:
            session.add(
                BenchmarkRow(
                    id=benchmark_id,
                    project_id=self.project_id,
                    name=benchmark_id,
                    benchmark_type=benchmark_type,
                    description=description,
                )
            )
            session.flush()

    def _ensure_target_parent(
        self, session: Session, target_id: str, target_type: str
    ) -> None:
        if session.get(TargetRow, target_id) is None:
            session.add(
                TargetRow(
                    id=target_id,
                    project_id=self.project_id,
                    name=target_id,
                    target_type=target_type,
                )
            )
            session.flush()

    def _dataset_from_rows(self, session: Session, row: DatasetVersionRow) -> DatasetVersion:
        cases = session.scalars(
            select(TestCaseRow)
            .where(TestCaseRow.dataset_version_id == row.id)
            .order_by(TestCaseRow.ordinal)
        ).all()
        return DatasetVersion(
            id=row.id,
            dataset_id=row.dataset_id,
            version=row.version_no,
            cases=[
                TestCase(
                    id=case.id,
                    case_key=case.case_key,
                    case_type=CaseType(case.case_type),
                    capabilities=set(case.capabilities),
                    target_input=TargetInput.model_validate(case.target_input),
                    evaluation_context=case.evaluation_context,
                    environment_initialization=case.environment_initialization,
                    metadata=case.metadata_json,
                )
                for case in cases
            ],
            created_at=_utc(row.created_at),
            content_sha256=row.content_sha256,
        )

    @staticmethod
    def _benchmark_from_row(row: BenchmarkVersionRow) -> BenchmarkVersion:
        return BenchmarkVersion(
            id=row.id,
            benchmark_id=row.benchmark_id,
            version=row.version_no,
            dataset_version_id=row.dataset_version_id,
            evaluator_version_ids=row.evaluator_version_ids,
            trials_per_case=row.trials_per_case,
            metric_policy=row.metric_policy,
            rag_mode=RagEvaluationMode(row.rag_mode) if row.rag_mode else None,
            created_at=_utc(row.created_at),
        )

    @staticmethod
    def _model_provider_from_row(
        row: ModelProviderVersionRow,
    ) -> ModelProviderVersion:
        return ModelProviderVersion(
            id=row.id,
            provider_id=row.provider_id,
            version=row.version_no,
            name=row.name,
            provider_name=row.provider_name,
            purpose=ModelProviderPurpose(row.purpose),
            base_url=row.base_url,
            model_id=row.model_id,
            model_version=row.model_version,
            secret_ref=row.secret_ref,
            timeout_seconds=row.timeout_seconds,
            max_tokens=row.max_tokens,
            temperature=row.temperature,
            max_concurrency=row.max_concurrency,
            max_retries=row.max_retries,
            embedding_dimensions=row.embedding_dimensions,
            allowed_hosts=set(row.allowed_hosts),
            capabilities={
                ModelProviderCapability(item) for item in row.capabilities
            },
            extra_params=row.extra_params,
            created_at=_utc(row.created_at),
            config_sha256=row.config_sha256,
        )

    def _claim_row(
        self,
        session: Session,
        row: TrialRow,
        worker_id: str,
        lease_seconds: float,
    ) -> TrialClaim:
        max_attempt = session.scalar(
            select(func.max(AttemptRow.attempt_no)).where(
                AttemptRow.trial_id == row.id
            )
        ) or 0
        max_fence = session.scalar(
            select(func.max(AttemptRow.fencing_token)).where(
                AttemptRow.trial_id == row.id
            )
        ) or 0
        attempt_no = max_attempt + 1
        fence = max_fence + 1
        now = utc_now()
        attempt = Attempt(
            trial_id=row.id,
            attempt_no=attempt_no,
            status=AttemptStatus.RUNNING,
            worker_id=worker_id,
            fencing_token=fence,
            started_at=now,
        )
        session.add(
            AttemptRow(
                id=attempt.id,
                project_id=self.project_id,
                trial_id=row.id,
                attempt_no=attempt_no,
                status=attempt.status.value,
                worker_id=worker_id,
                lease_token=attempt.lease_token,
                fencing_token=fence,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                idempotency_key=f"trial:{row.id}:attempt:{attempt_no}",
                started_at=now,
            )
        )
        row.status = TrialStatus.RUNNING.value
        row.active_attempt_id = attempt.id
        row.updated_at = now
        return TrialClaim(
            trial=self._trial_from_row(row),
            attempt=attempt,
            lease_token=attempt.lease_token,
            fencing_token=fence,
        )

    def _validate_claim_row(
        self,
        session: Session,
        claim: TrialClaim,
        *,
        require_running: bool = True,
    ) -> AttemptRow:
        row = session.scalar(
            select(AttemptRow)
            .where(
                AttemptRow.id == claim.attempt.id,
                AttemptRow.project_id == self.project_id,
            )
            .with_for_update()
        )
        if row is None:
            raise LeaseError("claim attempt not found")
        valid_status = (
            row.status == AttemptStatus.RUNNING.value
            if require_running
            else row.status
            in {AttemptStatus.RUNNING.value, AttemptStatus.SUCCEEDED.value}
        )
        if (
            not valid_status
            or row.lease_token != claim.lease_token
            or row.fencing_token != claim.fencing_token
            or _utc(row.lease_expires_at) <= utc_now()
        ):
            raise LeaseError("claim is expired or fenced")
        return row

    @staticmethod
    def _trial_from_row(row: TrialRow) -> Trial:
        return Trial(
            id=row.id,
            run_id=row.run_id,
            case_key=row.case_key,
            trial_index=row.trial_index,
            seed=row.seed,
            status=TrialStatus(row.status),
            active_attempt_id=row.active_attempt_id,
            execution_result_id=row.execution_result_id,
            evaluation_batch_id=row.evaluation_batch_id,
            error=_error_info(row.error_json) if row.error_json else None,
        )

    @staticmethod
    def _batch_from_row(row: EvaluationBatchRow) -> EvaluationBatch:
        return EvaluationBatch(
            id=row.id,
            execution_result_id=row.execution_result_id,
            trial_id=row.trial_id,
            status=EvaluationBatchStatus(row.status),
            kind=EvaluationBatchKind(row.kind),
            evaluator_version_ids=row.evaluator_version_ids,
            judge_config_version_ids=row.judge_config_version_ids,
            is_official=row.is_official,
            supersedes_batch_id=row.supersedes_batch_id,
            created_at=_utc(row.created_at),
            finished_at=_optional_utc(row.finished_at),
            config_sha256=row.config_sha256,
        )

    @staticmethod
    def _result_from_rows(
        result_row: EvaluationResultRow, score_row: ScoreRow
    ) -> EvaluationResult:
        value_type = MetricValueType(score_row.value_type)
        return EvaluationResult(
            id=result_row.id,
            evaluation_batch_id=result_row.evaluation_batch_id,
            evaluation_attempt_id=result_row.evaluation_attempt_id,
            execution_result_id=result_row.execution_result_id,
            evaluator_version_id=result_row.evaluator_version_id,
            judge_config_version_id=result_row.judge_config_version_id,
            status=MetricStatus(result_row.status),
            usage=Usage.from_storage(result_row.usage_json or {}),
            score=Score(
                metric_key=score_row.metric_key,
                metric_name=score_row.metric_name,
                value=ScoreValue(
                    value_type=value_type,
                    numeric=score_row.numeric_value,
                    boolean=score_row.boolean_value,
                    categorical=score_row.categorical_value,
                    json_value=score_row.json_value,
                ),
                status=MetricStatus(score_row.status),
                threshold=score_row.threshold_value,
                reason=score_row.reason,
                evidence=score_row.evidence_json,
                normalized=score_row.normalized_value,
            ),
            error=_error_info(result_row.error_json) if result_row.error_json else None,
            created_at=_utc(result_row.created_at),
        )

    @staticmethod
    def _outbox_from_row(row: OutboxEventRow) -> OutboxEvent:
        return OutboxEvent(
            id=row.id,
            project_id=row.project_id,
            event_type=row.event_type,
            aggregate_type=row.aggregate_type,
            aggregate_id=row.aggregate_id,
            payload=row.payload,
            status=OutboxEventStatus(row.status),
            attempt_count=row.attempt_count,
            available_at=_utc(row.available_at),
            lease_token=row.lease_token,
            lease_expires_at=_optional_utc(row.lease_expires_at),
            last_error=row.last_error,
            idempotency_key=row.idempotency_key,
            created_at=_utc(row.created_at),
            updated_at=_utc(row.updated_at),
        )

    def _get_version_row(self, session: Session, table: Any, version_id: str) -> Any:
        row = session.get(table, version_id)
        if row is None or row.project_id != self.project_id:
            raise RepositoryError("version not found")
        return row

    def _get_run_row(self, session: Session, run_id: str) -> EvaluationRunRow:
        row = session.get(EvaluationRunRow, run_id)
        if row is None or row.project_id != self.project_id:
            raise RepositoryError("run not found")
        return row

    def _get_outbox_lease_row(
        self, session: Session, event_id: str, lease_token: str
    ) -> OutboxEventRow:
        row = session.scalar(
            select(OutboxEventRow)
            .where(
                OutboxEventRow.id == event_id,
                OutboxEventRow.project_id == self.project_id,
            )
            .with_for_update()
        )
        if (
            row is None
            or row.status != OutboxEventStatus.PROCESSING.value
            or row.lease_token != lease_token
        ):
            raise LeaseError("outbox lease is no longer valid")
        return row

    def _benchmark_dataset_id(self, session: Session, benchmark_version_id: str) -> str:
        value = session.scalar(
            select(BenchmarkVersionRow.dataset_version_id).where(
                BenchmarkVersionRow.id == benchmark_version_id
            )
        )
        if value is None:
            raise RepositoryError("benchmark version not found")
        return value

    @staticmethod
    def _assert_same_hash(left: str, right: str, label: str) -> None:
        if left != right:
            raise RepositoryError(f"{label} version is immutable")

    @staticmethod
    def _benchmark_hash(benchmark: BenchmarkVersion) -> str:
        from evalhub.domain.models import content_hash

        return content_hash(
            {
                "dataset_version_id": benchmark.dataset_version_id,
                "evaluator_version_ids": sorted(benchmark.evaluator_version_ids),
                "trials_per_case": benchmark.trials_per_case,
                "metric_policy": benchmark.metric_policy,
                "rag_mode": benchmark.rag_mode.value if benchmark.rag_mode else None,
            }
        )

    @staticmethod
    def _attempt_status(status: ExecutionStatus) -> AttemptStatus:
        return {
            ExecutionStatus.SUCCEEDED: AttemptStatus.SUCCEEDED,
            ExecutionStatus.PARTIAL: AttemptStatus.SUCCEEDED,
            ExecutionStatus.TARGET_FAILED: AttemptStatus.TARGET_FAILED,
            ExecutionStatus.PLATFORM_FAILED: AttemptStatus.PLATFORM_FAILED,
            ExecutionStatus.TIMED_OUT: AttemptStatus.TIMED_OUT,
            ExecutionStatus.CANCELLED: AttemptStatus.CANCELLED,
        }[status]

    @staticmethod
    def _trial_status_for_execution(status: ExecutionStatus) -> TrialStatus:
        return {
            ExecutionStatus.SUCCEEDED: TrialStatus.EXECUTED,
            ExecutionStatus.PARTIAL: TrialStatus.EXECUTED,
            ExecutionStatus.TARGET_FAILED: TrialStatus.TARGET_FAILED,
            ExecutionStatus.PLATFORM_FAILED: TrialStatus.PLATFORM_FAILED,
            ExecutionStatus.TIMED_OUT: TrialStatus.TIMED_OUT,
            ExecutionStatus.CANCELLED: TrialStatus.CANCELLED,
        }[status]

    @staticmethod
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


def _project_from_row(row: ProjectRow) -> Project:
    return Project(
        id=row.id,
        name=row.name,
        category=row.category or "未分类",
        created_at=_utc(row.created_at),
    )


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def _optional_utc(value: datetime | None) -> datetime | None:
    return _utc(value) if value else None


def _error_dict(error: Any) -> dict[str, Any]:
    if hasattr(error, "model_dump"):
        return error.model_dump(mode="json")
    if isinstance(error, dict):
        return error
    return {"code": "UNKNOWN_ERROR", "message": str(error)}


def _error_info(payload: dict[str, Any]):
    from evalhub.domain.models import ErrorInfo

    return ErrorInfo.model_validate(payload)
