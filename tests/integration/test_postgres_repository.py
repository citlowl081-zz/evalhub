from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event

import pytest
from sqlalchemy import select, text

from evalhub.aggregators.default import DefaultAggregator
from evalhub.config import Settings
from evalhub.domain.models import (
    AgentExpected,
    BenchmarkVersion,
    CaseType,
    CompletionCheck,
    DatasetVersion,
    ErrorClass,
    ErrorInfo,
    EvaluationAttempt,
    EvaluationBatch,
    EvaluationBatchStatus,
    EvaluationContext,
    EvaluationResult,
    EvaluationRun,
    EvaluatorVersion,
    EvidenceLocator,
    ExecutionResult,
    ExecutionStatus,
    ExperimentSpec,
    MetricStatus,
    MetricValueType,
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
    RagEvaluationMode,
    RagExpected,
    RelevantEvidence,
    RunSpec,
    RunSummary,
    Score,
    ScoreValue,
    Span,
    TargetInput,
    TargetVersion,
    TestCase,
    ToolCallRecord,
    ToolExpectation,
    Trace,
    Trial,
    TrialStatus,
)
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository
from evalhub.persistence.tables import (
    Base,
    EvaluationBatchRow,
    EvaluationResultRow,
    EvaluationRunRow,
    EvaluatorRow,
    EvaluatorVersionRow,
    ExecutionResultRow,
    ScoreRow,
)
from evalhub.repositories.memory import LeaseError, RepositoryError
from evalhub.services.evalhub import EvalHubService
from evalhub.worker.tasks import _execution_slots, _finalize_failed_initialization

DATABASE_URL = os.getenv(
    "EVALHUB_TEST_DATABASE_URL",
    "postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub_test",
)


@pytest.fixture()
def repository():
    try:
        engine = create_database_engine(DATABASE_URL)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL unavailable: {exc}")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    admin = PostgresRepository(factory, project_id="bootstrap")
    project = admin.create_project(
        name=f"project-{time.time_ns()}",
        token_hash=f"{time.time_ns():064x}"[-64:],
    )
    yield PostgresRepository(factory, project.id), factory, project.id
    engine.dispose()


def rag_case() -> TestCase:
    return TestCase(
        case_key="rag-1",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="policy"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                evidence=[
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id="doc",
                            document_version="v1",
                            chunk_id="chunk-1",
                        )
                    )
                ]
            )
        ),
    )


@pytest.mark.postgres
def test_legacy_unsorted_evaluator_sets_remain_read_only_compatible(repository) -> None:
    repo, factory, project_id = repository
    evaluator = EvaluatorVersion(
        name="exact_match",
        version=1,
        applies_to={CaseType.AGENT, CaseType.LLM, CaseType.RAG},
        required_fields={"execution.output", "case.evaluationContext.expected"},
        supported_modes={
            RagEvaluationMode.END_TO_END,
            RagEvaluationMode.GENERATION_ONLY,
            RagEvaluationMode.RETRIEVAL_ONLY,
        },
        config={},
    )
    with factory() as session, session.begin():
        session.add(
            EvaluatorRow(
                id="legacy-exact-match",
                project_id=project_id,
                name=evaluator.name,
                evaluator_type="BUILTIN",
            )
        )
        session.flush()
        session.add(
            EvaluatorVersionRow(
                id=evaluator.id,
                project_id=project_id,
                evaluator_id="legacy-exact-match",
                version_no=1,
                name=evaluator.name,
                applies_to=["AGENT", "LLM", "RAG"],
                required_capabilities=[],
                required_fields=["case.evaluationContext.expected", "execution.output"],
                supported_modes=["GENERATION_ONLY", "RETRIEVAL_ONLY", "END_TO_END"],
                config_json={},
                status="PUBLISHED",
            )
        )

    repo.save_evaluator(evaluator)

    with factory() as session:
        row = session.get(EvaluatorVersionRow, evaluator.id)
        assert row is not None
        assert row.supported_modes == ["GENERATION_ONLY", "RETRIEVAL_ONLY", "END_TO_END"]


def agent_case() -> TestCase:
    return TestCase(
        case_key="agent-1",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[CompletionCheck(path="orders.1.status", equals="cancelled")],
                tool_expectation=ToolExpectation(allowed_tool_groups=[["cancel_order"]]),
            )
        ),
    )


def seed_run(
    repository: PostgresRepository,
    *,
    cases=None,
    adapter_name="python",
    adapter_config=None,
):
    cases = cases or [rag_case()]
    dataset = DatasetVersion(version=1, cases=cases)
    evaluator = EvaluatorVersion(
        name="recall_at_k",
        applies_to={CaseType.RAG},
        config={"top_k": 1},
    )
    benchmark = BenchmarkVersion(
        version=1,
        dataset_version_id=dataset.id,
        evaluator_version_ids=[evaluator.id],
    )
    target = TargetVersion(
        version=1, adapter_name=adapter_name, adapter_config=adapter_config or {}
    )
    repository.save_dataset(dataset)
    repository.save_benchmark(benchmark)
    repository.save_target(target)
    repository.save_evaluator(evaluator)
    spec = RunSpec(
        name="pg-run",
        dataset_version_id=dataset.id,
        benchmark_version_id=benchmark.id,
        target_version_id=target.id,
        evaluator_version_ids=[evaluator.id],
        experiment=ExperimentSpec(
            name="pg",
            allowed_changes={"target_version_id", "rag_mode"},
        ),
        max_attempts=2,
    )
    run = EvaluationRun(spec=spec)
    trials = [
        Trial(
            run_id=run.id,
            case_key=case.case_key,
            trial_index=0,
            seed=1,
        )
        for case in cases
    ]
    repository.create_run(run, trials)
    return run, trials, dataset, benchmark, target, evaluator


def execution_for_claim(claim) -> ExecutionResult:
    return ExecutionResult(
        attempt_id=claim.attempt.id,
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="policy"),
        output={"answer": "ok"},
        trace=Trace(
            spans=[
                Span(
                    span_type="RETRIEVER",
                    name="bm25",
                    status="OK",
                )
            ]
        ),
    )


@pytest.mark.postgres
def test_asset_immutability_and_project_isolation(repository) -> None:
    repo, factory, project_id = repository
    run, trials, dataset, *_ = seed_run(repo)

    assert repo.get_dataset(dataset.id) == dataset
    assert repo.list_trials(run.id) == trials
    assert repo.get_run(run.id).spec.experiment == run.spec.experiment

    altered = DatasetVersion(
        id=dataset.id,
        dataset_id=dataset.dataset_id,
        version=dataset.version,
        cases=[agent_case()],
    )
    with pytest.raises(RepositoryError, match="immutable"):
        repo.save_dataset(altered)

    other_project = repo.create_project(
        name=f"other-{time.time_ns()}",
        token_hash=f"{time.time_ns():064x}"[-64:],
    )
    other = PostgresRepository(factory, other_project.id)
    with pytest.raises(RepositoryError, match="not found"):
        other.get_dataset(dataset.id)


@pytest.mark.postgres
def test_model_provider_version_is_frozen_and_project_scoped(repository) -> None:
    repo, factory, project_id = repository
    provider_id = repo.create_model_provider(
        name="judge-provider",
        purpose=ModelProviderPurpose.JUDGE,
    )
    version = ModelProviderVersion(
        provider_id=provider_id,
        name="judge-provider",
        purpose=ModelProviderPurpose.JUDGE,
        base_url="https://judge.example/v1",
        model_id="judge-v1",
        secret_ref="env://JUDGE_KEY",
        allowed_hosts={"judge.example"},
        capabilities={
            ModelProviderCapability.CHAT,
            ModelProviderCapability.STRUCTURED_OUTPUT,
        },
    )
    repo.save_model_provider_version(version)

    assert repo.get_model_provider_version(version.id) == version
    altered = version.model_copy(update={"model_id": "other-model", "config_sha256": ""})
    with pytest.raises(RepositoryError, match="immutable"):
        repo.save_model_provider_version(altered)

    other_project = repo.create_project(
        name=f"provider-other-{time.time_ns()}",
        token_hash=f"{time.time_ns():064x}"[-64:],
    )
    other = PostgresRepository(factory, other_project.id)
    with pytest.raises(RepositoryError, match="not found"):
        other.get_model_provider_version(version.id)


@pytest.mark.postgres
def test_concurrent_claim_only_one_worker_wins(repository) -> None:
    repo, factory, project_id = repository
    run, trials, *_ = seed_run(repo)
    barrier = Barrier(2)

    def claim(worker: str):
        local = PostgresRepository(factory, project_id)
        barrier.wait()
        return local.claim_next_trial(
            run_id=run.id,
            worker_id=worker,
            lease_seconds=10,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, ["worker-a", "worker-b"]))

    assert sum(result is not None for result in results) == 1


@pytest.mark.postgres
def test_claim_does_not_skip_when_sibling_run_row_is_locked(repository) -> None:
    repo, factory, project_id = repository
    run, trials, *_ = seed_run(repo, cases=[rag_case(), agent_case()])

    with factory() as lock_session, lock_session.begin():
        lock_session.execute(
            select(EvaluationRunRow).where(EvaluationRunRow.id == run.id).with_for_update()
        )
        with ThreadPoolExecutor(max_workers=1) as pool:
            claim = pool.submit(
                PostgresRepository(factory, project_id).claim_trial,
                trial_id=trials[0].id,
                worker_id="worker-a",
                lease_seconds=10,
            ).result(timeout=5)

    assert claim is not None


@pytest.mark.postgres
def test_concurrent_run_summary_save_is_idempotent(repository) -> None:
    repo, factory, project_id = repository
    run, *_ = seed_run(repo)
    summary = RunSummary(
        run_id=run.id,
        total_trials=1,
        target_success_count=1,
        target_failure_count=0,
        task_success_count=1,
        task_failure_count=0,
        cancelled_count=0,
        infrastructure_error_count=0,
        evaluator_error_count=0,
        judge_error_count=0,
        incomplete_count=0,
    )
    workers = 16
    barrier = Barrier(workers)

    def save() -> None:
        barrier.wait()
        PostgresRepository(factory, project_id).save_summary(summary)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(save) for _ in range(workers)]
        for future in futures:
            future.result(timeout=5)

    assert repo.get_summary(run.id) == summary


@pytest.mark.postgres
def test_postgres_advisory_slots_enforce_run_and_provider_limits(repository) -> None:
    repo, _factory, _project_id = repository

    with repo.resource_slot(key="run:test", limit=1) as first:
        assert first is True
        with repo.resource_slot(key="run:test", limit=1) as blocked:
            assert blocked is False

    with repo.resource_slot(key="run:test", limit=1) as released:
        assert released is True


@pytest.mark.postgres
def test_execution_slots_serialize_duplicate_trial_work(repository) -> None:
    repo, factory, project_id = repository
    run, trials, *_ = seed_run(repo)
    entered = Event()
    release = Event()
    acquired_results: list[bool] = []

    def worker() -> None:
        local = PostgresRepository(factory, project_id)
        with _execution_slots(local, run.id, trials[0].id) as acquired:
            acquired_results.append(acquired)
            if acquired:
                entered.set()
                assert release.wait(timeout=5)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(worker)
        assert entered.wait(timeout=5)
        second = pool.submit(worker)
        second.result(timeout=5)
        release.set()
        first.result(timeout=5)

    assert sorted(acquired_results) == [False, True]


@pytest.mark.postgres
def test_concurrent_main_batch_start_returns_single_batch(repository) -> None:
    repo, factory, project_id = repository
    run, trials, *_ = seed_run(repo)
    claim = repo.claim_trial(
        trial_id=trials[0].id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None
    execution = execution_for_claim(claim)
    repo.commit_execution(claim, execution)
    barrier = Barrier(2)

    def start() -> EvaluationBatch:
        local = PostgresRepository(factory, project_id)
        batch = EvaluationBatch(
            execution_result_id=execution.id,
            trial_id=trials[0].id,
            status=EvaluationBatchStatus.INCOMPLETE,
            evaluator_version_ids=["eval-1"],
        )
        barrier.wait()
        return local.start_evaluation_batch(batch)

    with ThreadPoolExecutor(max_workers=2) as pool:
        batches = list(pool.map(lambda _: start(), range(2)))

    assert batches[0].id == batches[1].id
    assert len(repo.list_batches(execution.id)) == 1


@pytest.mark.postgres
def test_concurrent_evaluation_attempt_allocation_is_unique(repository) -> None:
    repo, factory, project_id = repository
    run, trials, *_ = seed_run(repo)
    claim = repo.claim_trial(
        trial_id=trials[0].id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None
    execution = execution_for_claim(claim)
    repo.commit_execution(claim, execution)
    batch = repo.start_evaluation_batch(
        EvaluationBatch(
            execution_result_id=execution.id,
            trial_id=trials[0].id,
            status=EvaluationBatchStatus.INCOMPLETE,
            evaluator_version_ids=["eval-1"],
        )
    )
    barrier = Barrier(2)

    def allocate():
        barrier.wait()
        return PostgresRepository(factory, project_id).allocate_evaluation_attempt(
            batch_id=batch.id,
            evaluator_version_id="eval-1",
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(lambda _: allocate(), range(2)))

    assert sorted(attempt.attempt_no for attempt in attempts) == [1, 2]


@pytest.mark.postgres
def test_concurrent_result_commit_keeps_one_result_per_evaluator(repository) -> None:
    repo, factory, project_id = repository
    run, trials, *_ = seed_run(repo)
    claim = repo.claim_trial(
        trial_id=trials[0].id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None
    execution = execution_for_claim(claim)
    repo.commit_execution(claim, execution)
    batch = repo.start_evaluation_batch(
        EvaluationBatch(
            execution_result_id=execution.id,
            trial_id=trials[0].id,
            status=EvaluationBatchStatus.COMPLETED,
            evaluator_version_ids=["eval-1"],
        )
    )
    attempt_one = repo.allocate_evaluation_attempt(
        batch_id=batch.id,
        evaluator_version_id="eval-1",
    )
    attempt_two = repo.allocate_evaluation_attempt(
        batch_id=batch.id,
        evaluator_version_id="eval-1",
    )
    barrier = Barrier(2)

    def commit(attempt_no: int, attempt_id: str):
        result = EvaluationResult(
            evaluation_batch_id=batch.id,
            evaluation_attempt_id=attempt_id,
            execution_result_id=execution.id,
            evaluator_version_id="eval-1",
            status=MetricStatus.PASSED,
            score=Score(
                metric_key="recall",
                metric_name="recall",
                value=ScoreValue(
                    value_type=MetricValueType.NUMERIC,
                    numeric=float(attempt_no),
                ),
                status=MetricStatus.PASSED,
                normalized=1.0,
            ),
        )
        barrier.wait()
        return PostgresRepository(factory, project_id).commit_evaluation_results(
            batch,
            [result],
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(commit, 1, attempt_one.id),
            pool.submit(commit, 2, attempt_two.id),
        ]
        returned = [future.result(timeout=5) for future in futures]

    assert returned[0][0].id == returned[1][0].id
    assert len(repo.list_results(batch.id)) == 1


@pytest.mark.postgres
def test_expired_fence_is_rejected(repository) -> None:
    repo, factory, _ = repository
    run, *_ = seed_run(repo)
    claim = repo.claim_next_trial(
        run_id=run.id,
        worker_id="worker-a",
        lease_seconds=0.01,
    )
    assert claim is not None
    time.sleep(0.03)

    with pytest.raises(LeaseError):
        repo.commit_execution(claim, execution_for_claim(claim))


@pytest.mark.postgres
def test_trial_initialization_failure_is_terminal_and_not_recovered(repository) -> None:
    repo, _factory, _project_id = repository
    run, trials, *_ = seed_run(repo, cases=[rag_case(), agent_case()])
    claim = repo.claim_trial(
        trial_id=trials[0].id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None

    repo.fail_trial_initialization(
        run_id=run.id,
        trial_id=trials[0].id,
        error=ErrorInfo(
            error_class=ErrorClass.PLATFORM_INFRA,
            code="WORKER_INITIALIZATION_ERROR",
            message="runner configuration is invalid",
        ),
    )
    _finalize_failed_initialization(repo, run.id)

    trial = next(item for item in repo.list_trials(run.id) if item.id == trials[0].id)
    assert trial.status == TrialStatus.PLATFORM_FAILED
    assert repo.get_run(run.id).status.value == "QUEUED"

    repo.fail_trial_initialization(
        run_id=run.id,
        trial_id=trials[1].id,
        error=ErrorInfo(
            error_class=ErrorClass.PLATFORM_INFRA,
            code="WORKER_INITIALIZATION_ERROR",
            message="runner configuration is invalid",
        ),
    )
    _finalize_failed_initialization(repo, run.id)
    assert repo.get_run(run.id).status.value == "COMPLETED_WITH_ERRORS"
    assert repo.recover_expired_attempts() == 0


@pytest.mark.postgres
@pytest.mark.parametrize(
    ("usage", "collected", "names"),
    [
        pytest.param(None, None, [], id="missing"),
        pytest.param({"input_tokens": 7}, False, [], id="input-only"),
        pytest.param(
            {"input_tokens": 0, "output_tokens": 0, "latency_ms": 0},
            True,
            [],
            id="zero-empty-tools",
        ),
        pytest.param(
            {"output_tokens": 3, "latency_ms": 12},
            True,
            ["lookup_order", "cancel_order"],
            id="multiple-tools",
        ),
    ],
)
def test_agent_telemetry_round_trip(repository, usage, collected, names) -> None:
    repo, factory, project_id = repository
    case = agent_case()
    run, trials, *_ = seed_run(repo, cases=[case])
    claim = repo.claim_trial(trial_id=trials[0].id, worker_id="worker-a", lease_seconds=10)
    assert claim is not None
    execution = ExecutionResult(
        attempt_id=claim.attempt.id,
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={"answer": "ok"},
        tool_calls_collected=collected,
        tool_calls=[ToolCallRecord(sequence_no=i, tool_name=name) for i, name in enumerate(names)],
        **({"usage": usage} if usage is not None else {}),
    )
    repo.commit_execution(claim, execution)

    restored = PostgresRepository(factory, project_id).get_execution(execution.id)
    assert restored.tool_calls_collected is collected
    assert [call.tool_name for call in restored.tool_calls] == names
    expected = usage or {}
    assert restored.usage.input_tokens == expected.get("input_tokens")
    assert restored.usage.output_tokens == expected.get("output_tokens")
    assert restored.usage.latency_ms == expected.get("latency_ms")
    assert restored.content_sha256 == execution.content_sha256
    repo.save_summary(
        DefaultAggregator().aggregate(
            run=run, trials=repo.list_trials(run.id), executions=[restored], batches=[], results=[]
        )
    )
    service = EvalHubService(repo, settings=Settings(database_url=DATABASE_URL))
    view = service.agent_trace_view(run_id=run.id, execution_result_id=restored.id)
    assert view["collection"]["toolCalls"] is collected
    assert view["usage"]["inputTokens"] == expected.get("input_tokens")
    assert view["usage"]["outputTokens"] == expected.get("output_tokens")
    report = service.run_agent_report(run.id)
    assert report["totalInputTokens"] == expected.get("input_tokens")
    assert report["totalOutputTokens"] == expected.get("output_tokens")
    assert report["averageTargetLatencyMs"] == expected.get("latency_ms")
    assert report["p95TargetLatencyMs"] == expected.get("latency_ms")


@pytest.mark.postgres
def test_grouped_trace_records_include_the_canonical_run_title(repository) -> None:
    repo, factory, project_id = repository
    case = agent_case()
    run, trials, *_ = seed_run(repo, cases=[case])
    claim = repo.claim_trial(trial_id=trials[0].id, worker_id="worker-a", lease_seconds=10)
    assert claim is not None
    started = datetime.now(UTC)
    execution = ExecutionResult(
        attempt_id=claim.attempt.id,
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={"answer": "ok"},
        trace=Trace(
            trace_id="trace-canonical-title",
            spans=[
                Span(
                    span_id="root",
                    span_type="AGENT",
                    name="任务执行",
                    started_at=started,
                    ended_at=started + timedelta(milliseconds=20),
                )
            ],
        ),
    )
    repo.commit_execution(claim, execution)

    service = EvalHubService(
        PostgresRepository(factory, project_id),
        settings=Settings(database_url=DATABASE_URL),
    )
    page = service.list_trace_records(
        page=1,
        page_size=20,
        query=None,
        group_by="run",
        lane="AGENT",
    )

    assert len(page["data"]) == 1
    row = page["data"][0]
    assert row["runName"] == "pg-run"
    assert row["canonicalName"] != row["runName"]
    assert row["displayName"].startswith("PL-0001 · ")

    other_lane = service.list_trace_records(
        page=1,
        page_size=20,
        query=None,
        group_by="run",
        lane="RAG",
    )
    assert other_lane["data"] == []
    assert other_lane["pagination"]["total"] == 0


@pytest.mark.postgres
def test_legacy_http_empty_mapping_is_unknown_and_immutable(repository) -> None:
    from evalhub.adapters.http import _map_response
    repo, factory, _ = repository
    case = agent_case()
    run, trials, *_ = seed_run(
        repo,
        cases=[case],
        adapter_name="configurable-http",
        adapter_config={"response_mapping": {"toolCalls": "calls"}},
    )
    target = repo.get_target(run.spec.target_version_id)
    missing = _map_response({}, target.adapter_config)
    assert missing.tool_calls_collected is None

    claim = repo.claim_trial(trial_id=trials[0].id, worker_id="worker-a", lease_seconds=10)
    assert claim is not None
    execution = ExecutionResult(
        attempt_id=claim.attempt.id,
        status=ExecutionStatus.TARGET_FAILED,
        target_input=case.target_input,
        tool_calls_collected=True,
        result_schema_version=2,
    )
    repo.commit_execution(claim, execution)
    batch = EvaluationBatch(
        execution_result_id=execution.id,
        trial_id=trials[0].id,
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["legacy-evaluator"],
    )
    repo.start_evaluation_batch(batch)
    result = EvaluationResult(
        evaluation_batch_id=batch.id,
        execution_result_id=execution.id,
        evaluator_version_id="legacy-evaluator",
        status=MetricStatus.FAILED,
        score=Score(
            metric_key="legacy",
            metric_name="legacy",
            value=ScoreValue(value_type=MetricValueType.NUMERIC, numeric=0),
            status=MetricStatus.FAILED,
        ),
    )
    repo.commit_evaluation_results(batch, [result])
    with factory() as session:
        execution_row = session.get(ExecutionResultRow, execution.id)
        batch_row = session.get(EvaluationBatchRow, batch.id)
        result_row = session.get(EvaluationResultRow, result.id)
        score_row = session.scalar(
            select(ScoreRow).where(ScoreRow.evaluation_result_id == result.id)
        )
        original = (
            dict(execution_row.payload),
            execution_row.content_sha256,
            batch_row.status,
            batch_row.config_sha256,
            dict(result_row.usage_json),
            score_row.numeric_value,
        )

    service = EvalHubService(repo, settings=Settings(database_url=DATABASE_URL))
    trace = service.agent_trace_view(run_id=run.id, execution_result_id=execution.id)
    stability = service.run_agent_stability(run.id)
    assert trace["collection"]["toolCalls"] is None
    assert stability["cases"][0]["toolCallCountDistribution"] == {}
    with factory() as session:
        execution_row = session.get(ExecutionResultRow, execution.id)
        batch_row = session.get(EvaluationBatchRow, batch.id)
        result_row = session.get(EvaluationResultRow, result.id)
        score_row = session.scalar(
            select(ScoreRow).where(ScoreRow.evaluation_result_id == result.id)
        )
        assert (
            dict(execution_row.payload),
            execution_row.content_sha256,
            batch_row.status,
            batch_row.config_sha256,
            dict(result_row.usage_json),
            score_row.numeric_value,
        ) == original


@pytest.mark.postgres
def test_execution_commit_and_batch_append(repository) -> None:
    repo, factory, _ = repository
    run, trials, *_ = seed_run(repo)
    claim = repo.claim_trial(
        trial_id=trials[0].id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None
    execution = execution_for_claim(claim)
    repo.commit_execution(claim, execution)
    trial = repo.list_trials(run.id)[0]
    trial.status = TrialStatus.COMPLETED
    batch = EvaluationBatch(
        execution_result_id=execution.id,
        trial_id=trial.id,
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["eval-1"],
    )
    repo.start_evaluation_batch(batch)
    attempt = EvaluationAttempt(
        evaluation_batch_id=batch.id,
        evaluator_version_id="eval-1",
        attempt_no=2,
    )
    repo.save_evaluation_attempt(attempt)
    result = EvaluationResult(
        evaluation_batch_id=batch.id,
        evaluation_attempt_id=attempt.id,
        execution_result_id=execution.id,
        evaluator_version_id="eval-1",
        status=MetricStatus.PASSED,
        score=Score(
            metric_key="recall",
            metric_name="recall",
            value=ScoreValue(value_type=MetricValueType.NUMERIC, numeric=1.0),
            status=MetricStatus.PASSED,
            normalized=1.0,
        ),
    )
    repo.commit_evaluation_results(batch, [result])
    trial.evaluation_batch_id = batch.id
    repo.complete_claim(claim, trial)

    restored = repo.get_execution(execution.id)
    assert restored.content_sha256 == execution.content_sha256
    assert repo.get_trace(execution.id).spans[0].name == "bm25"
    saved = repo.list_saved_traces()
    assert [item[0].spans[0].name for item in saved] == ["bm25"]
    assert saved[0][2] == run.id
    assert repo.get_saved_trace(saved[0][0].trace_id)[1].id == execution.id
    other_project = repo.create_project(
        name=f"trace-other-{time.time_ns()}",
        token_hash=f"{time.time_ns():064x}"[-64:],
    )
    other = PostgresRepository(factory, other_project.id)
    assert other.list_saved_traces() == []
    assert other.get_saved_trace(saved[0][0].trace_id) is None
    assert repo.list_batches(execution.id) == [batch]
    assert repo.list_results(batch.id) == [result]
    with factory() as session:
        assert session.get(EvaluationResultRow, result.id).attempt_no == 2


@pytest.mark.postgres
def test_outbox_claim_and_expired_lease_recovery(repository) -> None:
    repo, factory, project_id = repository
    run, *_ = seed_run(repo)
    claimed = repo.claim_outbox_batch(
        dispatcher_id="d1",
        limit=10,
        lease_seconds=0.01,
    )
    assert claimed
    assert repo.claim_outbox_batch(dispatcher_id="d2", limit=10) == []
    time.sleep(0.03)
    assert repo.recover_expired_outbox() == len(claimed)
    reclaimed = repo.claim_outbox_batch(
        dispatcher_id="d2",
        limit=10,
        lease_seconds=10,
    )
    assert reclaimed
    repo.mark_outbox_failed(
        reclaimed[0].id,
        reclaimed[0].lease_token,
        "redis unavailable",
        max_attempts=10,
    )
    retryable = repo.claim_outbox_batch(dispatcher_id="d3", limit=10, lease_seconds=10)
    assert retryable == []


@pytest.mark.postgres
def test_recover_unscored_trial_after_execution_commit(repository) -> None:
    repo, factory, _ = repository
    run, trials, *_ = seed_run(repo)
    claim = repo.claim_trial(
        trial_id=trials[0].id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None
    repo.commit_execution(claim, execution_for_claim(claim))

    assert repo.recover_unscored_trials() == 1
    pending = repo.list_pending_outbox(run.id)
    assert trials[0].id in pending
