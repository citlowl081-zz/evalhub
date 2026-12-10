from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select, text

from evalhub.domain.models import (
    AgentExpected,
    BenchmarkVersion,
    CaseType,
    CompletionCheck,
    DatasetVersion,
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
    RagExpected,
    RelevantEvidence,
    RunSpec,
    RunSummary,
    Score,
    ScoreValue,
    TargetInput,
    TargetVersion,
    TestCase,
    ToolExpectation,
    Trial,
    TrialStatus,
)
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository
from evalhub.persistence.tables import Base, EvaluationRunRow
from evalhub.repositories.memory import LeaseError, RepositoryError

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


def agent_case() -> TestCase:
    return TestCase(
        case_key="agent-1",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[
                    CompletionCheck(path="orders.1.status", equals="cancelled")
                ],
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=[["cancel_order"]]
                ),
            )
        ),
    )


def seed_run(repository: PostgresRepository, *, cases=None):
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
    target = TargetVersion(version=1, adapter_name="python")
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
        experiment=ExperimentSpec(name="pg"),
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
    )


@pytest.mark.postgres
def test_asset_immutability_and_project_isolation(repository) -> None:
    repo, factory, project_id = repository
    run, trials, dataset, *_ = seed_run(repo)

    assert repo.get_dataset(dataset.id) == dataset
    assert repo.list_trials(run.id) == trials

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
            select(EvaluationRunRow)
            .where(EvaluationRunRow.id == run.id)
            .with_for_update()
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
    result = EvaluationResult(
        evaluation_batch_id=batch.id,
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
    assert repo.list_batches(execution.id) == [batch]
    assert repo.list_results(batch.id) == [result]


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
    retryable = repo.claim_outbox_batch(
        dispatcher_id="d3", limit=10, lease_seconds=10
    )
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
