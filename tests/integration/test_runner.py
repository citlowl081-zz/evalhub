from __future__ import annotations

import asyncio

import pytest

from evalhub.adapters.python import PythonFunctionAdapter
from evalhub.aggregators.default import DefaultAggregator
from evalhub.collectors.default import DefaultCollector
from evalhub.domain.models import (
    AgentExpected,
    BenchmarkVersion,
    Capability,
    CaseType,
    CompletionCheck,
    DatasetVersion,
    EnvironmentInitialization,
    EnvironmentSnapshot,
    ErrorClass,
    ErrorInfo,
    EvaluationAttempt,
    EvaluationBatch,
    EvaluationBatchStatus,
    EvaluationContext,
    EvaluationRun,
    EvidenceLocator,
    ExecutionResult,
    ExecutionStatus,
    ExperimentSpec,
    FinishReason,
    RagExpected,
    RelevantEvidence,
    RetrievalItem,
    RetrievalObservation,
    RunSpec,
    TargetInput,
    TargetObservation,
    TargetVersion,
    TestCase,
    ToolCallRecord,
    ToolExpectation,
    Trial,
    TrialStatus,
    Usage,
    derive_seed,
)
from evalhub.environments.mock import StatefulMockEnvironment
from evalhub.evaluators.agent import (
    CriticalRuleComplianceEvaluator,
    EnvironmentStateEvaluator,
    TaskCompletionEvaluator,
    ToolArgumentCorrectnessEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.evaluators.base import non_applicable, numeric_score
from evalhub.evaluators.common import ExactMatchEvaluator
from evalhub.evaluators.rag import RecallAtKEvaluator
from evalhub.repositories.memory import InMemoryRepository, LeaseError
from evalhub.runner.engine import EvaluationRunner, RunnerConfig


def build_runner(
    *,
    cases: list[TestCase],
    evaluators,
    adapter,
    max_attempts: int = 1,
    evaluator_max_attempts: int = 1,
    timeout_seconds: float = 30.0,
    environment_factory=None,
    target_config: dict | None = None,
    metric_policy: dict | None = None,
) -> tuple[InMemoryRepository, EvaluationRunner, str]:
    repository = InMemoryRepository()
    dataset = DatasetVersion(version=1, cases=cases)
    benchmark = BenchmarkVersion(
        version=1,
        dataset_version_id=dataset.id,
        evaluator_version_ids=[evaluator.version.id for evaluator in evaluators],
        metric_policy=metric_policy or {},
    )
    target = TargetVersion(
        version=1,
        adapter_name="python",
        adapter_config=target_config or {},
        capabilities=set(),
    )
    run = EvaluationRun(
        spec=RunSpec(
            name="integration-run",
            dataset_version_id=dataset.id,
            benchmark_version_id=benchmark.id,
            target_version_id=target.id,
            evaluator_version_ids=[evaluator.version.id for evaluator in evaluators],
            experiment=ExperimentSpec(name="integration"),
            max_attempts=max_attempts,
            evaluator_max_attempts=evaluator_max_attempts,
            timeout_seconds=timeout_seconds,
            seed=7,
        )
    )
    trials = [
        Trial(
            run_id=run.id,
            case_key=case.case_key,
            trial_index=0,
            seed=7,
        )
        for case in cases
    ]
    repository.save_dataset(dataset)
    repository.save_benchmark(benchmark)
    repository.save_target(target)
    for evaluator in evaluators:
        repository.save_evaluator(evaluator)
    repository.create_run(run, trials)
    runner = EvaluationRunner(
        repository=repository,
        target_adapter=adapter,
        evaluators={evaluator.version.id: evaluator for evaluator in evaluators},
        collector=DefaultCollector(),
        aggregator=DefaultAggregator(),
        environment_factory=environment_factory,
        config=RunnerConfig(worker_id="test-worker", lease_seconds=5),
    )
    return repository, runner, run.id


def rag_case() -> TestCase:
    return TestCase(
        case_key="rag",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="policy"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                answer="30 days",
                evidence=[
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id="doc",
                            document_version="v1",
                            chunk_id="chunk-1",
                        )
                    )
                ],
            )
        ),
    )


def agent_case() -> TestCase:
    return TestCase(
        case_key="agent",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel order 1"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[CompletionCheck(path="orders.1.status", equals="cancelled")],
                required_information=["refund"],
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=[["get_order"], ["cancel_order"]],
                    required_arguments={"cancel_order": ["order_id"]},
                    forbidden_tools=["delete_account"],
                ),
            )
        ),
        environment_initialization=EnvironmentInitialization(
            initial_state={"orders": {"1": {"status": "active"}}}
        ),
    )


def agent_environment(_):
    def get_order(state, arguments):
        order = state["orders"][arguments["order_id"]]
        return _tool_ok({"status": order["status"]})

    def cancel_order(state, arguments):
        order = state["orders"][arguments["order_id"]]
        order["status"] = "cancelled"
        return _tool_ok({"status": "cancelled"}, side_effect="WRITE")

    return StatefulMockEnvironment({"get_order": get_order, "cancel_order": cancel_order})


def _tool_ok(payload: dict, side_effect: str = "READ"):
    from evalhub.domain.models import ToolExecutionOutcome

    return ToolExecutionOutcome(result=payload, side_effect=side_effect)


@pytest.mark.asyncio
async def test_same_runner_executes_rag_and_agent_and_rescore_does_not_rerun_target() -> None:
    calls = 0
    seen_inputs: list[dict] = []

    async def target_execution(input_value: TargetInput, runtime):
        nonlocal calls
        calls += 1
        seen_inputs.append(input_value.model_dump(mode="json"))
        if input_value.query == "policy":
            return TargetObservation(
                status=ExecutionStatus.SUCCEEDED,
                output={"answer": "30 days"},
                retrieval=RetrievalObservation(
                    items=[
                        RetrievalItem(
                            item_id="i1",
                            document_id="doc",
                            document_version="v1",
                            chunk_id="chunk-1",
                            rank=1,
                        )
                    ],
                    top_k=1,
                ),
                usage=Usage(latency_ms=5),
            )
        assert runtime.environment is not None
        first = await runtime.environment.execute_tool("get_order", {"order_id": "1"})
        second = await runtime.environment.execute_tool("cancel_order", {"order_id": "1"})
        snapshot = await runtime.environment.snapshot()
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "refund scheduled"},
            environment_snapshot=EnvironmentSnapshot(state=snapshot),
            tool_calls=[
                ToolCallRecord(
                    sequence_no=0,
                    tool_name="get_order",
                    arguments={"order_id": "1"},
                    result=first.result,
                ),
                ToolCallRecord(
                    sequence_no=1,
                    tool_name="cancel_order",
                    arguments={"order_id": "1"},
                    result=second.result,
                    side_effect="WRITE",
                ),
            ],
            usage=Usage(latency_ms=7),
        )

    task_evaluator = TaskCompletionEvaluator()
    evaluators = [
        RecallAtKEvaluator(top_k=1, threshold=1.0),
        task_evaluator,
        EnvironmentStateEvaluator(threshold=1.0),
        ToolSelectionEvaluator(threshold=1.0),
        ToolArgumentCorrectnessEvaluator(threshold=1.0),
        CriticalRuleComplianceEvaluator(),
    ]
    repository, runner, run_id = build_runner(
        cases=[rag_case(), agent_case()],
        evaluators=evaluators,
        adapter=PythonFunctionAdapter(target_execution),
        environment_factory=agent_environment,
    )

    run = await runner.run(run_id)

    assert run.status.value == "COMPLETED"
    assert calls == 2
    assert all("expected" not in payload for payload in seen_inputs)
    summary = repository.get_summary(run_id)
    assert summary.task_success_count == 2
    assert summary.execution_success_rate == 1.0

    agent_trial = next(
        trial for trial in repository.list_trials(run_id) if trial.case_key == "agent"
    )
    execution = repository.get_execution(agent_trial.execution_result_id)
    old_results = repository.list_results(agent_trial.evaluation_batch_id)
    old_snapshot = [(result.id, result.score) for result in old_results]
    calls_before_rescore = calls

    batch, new_results = await runner.rescore_execution(
        run_id=run_id,
        execution_result_id=execution.id,
        evaluator_version_ids=[task_evaluator.version.id],
    )

    assert calls == calls_before_rescore
    assert batch.id != agent_trial.evaluation_batch_id
    assert repository.list_results(agent_trial.evaluation_batch_id) == old_results
    assert [(result.id, result.score) for result in old_results] == old_snapshot
    assert new_results


@pytest.mark.asyncio
async def test_rescore_refuses_a_failed_execution_and_keeps_the_target_failure() -> None:
    async def target_execution(input_value: TargetInput, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.TARGET_FAILED,
            output={},
            error=ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="ELECTRIC_HTTP",
                message="会话不存在",
            ),
        )

    evaluator = ExactMatchEvaluator()
    repository, runner, run_id = build_runner(
        cases=[rag_case()],
        evaluators=[evaluator],
        adapter=PythonFunctionAdapter(target_execution),
    )
    await runner.run(run_id)
    trial = repository.list_trials(run_id)[0]
    assert trial.status == TrialStatus.TARGET_FAILED

    with pytest.raises(ValueError, match="执行失败"):
        await runner.rescore_execution(
            run_id=run_id,
            execution_result_id=trial.execution_result_id,
            evaluator_version_ids=[evaluator.version.id],
        )

    assert repository.list_trials(run_id)[0].status == TrialStatus.TARGET_FAILED
    assert repository.list_batches(trial.execution_result_id) == []

    redelivered = await runner.evaluate_existing_trial(run_id=run_id, trial_id=trial.id)

    assert redelivered.status == TrialStatus.TARGET_FAILED
    assert repository.list_trials(run_id)[0].status == TrialStatus.TARGET_FAILED
    assert repository.list_batches(trial.execution_result_id) == []


@pytest.mark.asyncio
async def test_rescore_with_a_judge_records_that_judge_without_rerunning_target() -> None:
    from evalhub.domain.models import EvaluatorVersion

    calls = 0

    async def target_execution(input_value: TargetInput, runtime):
        nonlocal calls
        del input_value, runtime
        calls += 1
        return TargetObservation(status=ExecutionStatus.SUCCEEDED, output={"answer": "ok"})

    class JudgeLike:
        name = "rubric_judge"
        version = EvaluatorVersion(name="rubric_judge", applies_to={CaseType.AGENT})

        def applies_to(self, case) -> bool:
            return True

        async def evaluate(self, case, execution, runtime):
            return numeric_score(metric_key=self.name, value=0.8, threshold=None, reason="ok")

    case = TestCase(
        case_key="customs",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="进口需要哪些单证"),
        evaluation_context=EvaluationContext(),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[],
        adapter=PythonFunctionAdapter(target_execution),
    )
    await runner.run(run_id)
    judge = JudgeLike()
    repository.save_evaluator(judge.version)
    runner.evaluators[judge.version.id] = judge
    trial = repository.list_trials(run_id)[0]

    batch, results = await runner.rescore_execution(
        run_id=run_id,
        execution_result_id=trial.execution_result_id,
        evaluator_version_ids=[judge.version.id],
        judge_config_version_ids=["judge-qwen"],
    )

    assert calls == 1
    assert batch.judge_config_version_ids == ["judge-qwen"]
    assert results[0].judge_config_version_id == "judge-qwen"
    assert results[0].score.normalized == 0.8
    assert repository.get_run(run_id).spec.judge_config_version_ids == []


@pytest.mark.asyncio
async def test_generation_only_case_gold_context_injection_is_explicit() -> None:
    seen = []

    async def target(input_value, runtime):
        del runtime
        seen.append(input_value.context_injection)
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "ok"},
        )

    case = rag_case().model_copy(
        update={
            "evaluation_context": EvaluationContext(
                expected=RagExpected(
                    answer="30 days",
                    gold_contexts=["policy: refund within 30 days"],
                )
            )
        }
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[ExactMatchEvaluator()],
        adapter=PythonFunctionAdapter(target),
        target_config={
            "context_mode": "GOLD",
            "context_source": "case_gold",
            "allow_gold_context_injection": True,
        },
    )

    await runner.run(run_id)

    assert seen[0].mode == "GOLD"
    assert seen[0].contexts == ["policy: refund within 30 days"]


@pytest.mark.asyncio
async def test_expired_worker_cannot_commit_execution() -> None:
    repository, _runner, run_id = build_runner(
        cases=[rag_case()],
        evaluators=[RecallAtKEvaluator(top_k=1)],
        adapter=PythonFunctionAdapter(_unused_target),
    )
    claim = repository.claim_next_trial(
        run_id=run_id,
        worker_id="stale-worker",
        lease_seconds=0.01,
    )
    assert claim is not None
    await asyncio.sleep(0.02)
    from evalhub.domain.models import ExecutionResult

    execution = ExecutionResult(
        attempt_id=claim.attempt.id,
        status=ExecutionStatus.SUCCEEDED,
        target_input=rag_case().target_input,
    )
    with pytest.raises(LeaseError):
        repository.commit_execution(claim, execution)


@pytest.mark.asyncio
async def test_lease_loss_does_not_raise_secondary_claim_error(monkeypatch) -> None:
    async def target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "ok"},
        )

    case = TestCase(
        case_key="llm",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="hello"),
        evaluation_context=EvaluationContext(expected={"answer": "ok"}),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[ExactMatchEvaluator()],
        adapter=PythonFunctionAdapter(target),
    )

    def reject_claim(*args, **kwargs):
        del args, kwargs
        raise LeaseError("claim is expired or fenced")

    monkeypatch.setattr(repository, "complete_claim", reject_claim)
    monkeypatch.setattr(repository, "retry_claim", reject_claim)

    trial = await runner.run_trial(run_id, repository.list_trials(run_id)[0].id)

    assert trial is not None
    assert trial.status == TrialStatus.EXECUTED


@pytest.mark.asyncio
async def test_evaluate_existing_resumes_attempt_number_after_crash() -> None:
    case = TestCase(
        case_key="llm",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="hello"),
        evaluation_context=EvaluationContext(expected={"answer": "ok"}),
    )
    evaluator = ExactMatchEvaluator()
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[evaluator],
        adapter=PythonFunctionAdapter(_unused_target),
    )
    trial = repository.list_trials(run_id)[0]
    claim = repository.claim_trial(
        trial_id=trial.id,
        worker_id="worker-a",
        lease_seconds=10,
    )
    assert claim is not None
    execution = ExecutionResult(
        attempt_id=claim.attempt.id,
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={"answer": "ok"},
    )
    repository.commit_execution(claim, execution)
    batch = repository.start_evaluation_batch(
        EvaluationBatch(
            execution_result_id=execution.id,
            trial_id=trial.id,
            status=EvaluationBatchStatus.INCOMPLETE,
            evaluator_version_ids=[evaluator.version.id],
        )
    )
    repository.save_evaluation_attempt(
        EvaluationAttempt(
            evaluation_batch_id=batch.id,
            evaluator_version_id=evaluator.version.id,
            attempt_no=1,
        )
    )

    await runner.evaluate_existing_trial(run_id=run_id, trial_id=trial.id)

    attempts = repository.list_evaluation_attempts(batch.id)
    assert [attempt.attempt_no for attempt in attempts] == [1, 2]
    assert len(repository.list_results(batch.id)) == 1


@pytest.mark.asyncio
async def test_duplicate_message_claim_and_recovery_outbox() -> None:
    repository, _runner, run_id = build_runner(
        cases=[rag_case()],
        evaluators=[RecallAtKEvaluator(top_k=1)],
        adapter=PythonFunctionAdapter(_unused_target),
    )
    first = repository.claim_next_trial(
        run_id=run_id,
        worker_id="worker-a",
        lease_seconds=5,
    )
    duplicate = repository.claim_next_trial(
        run_id=run_id,
        worker_id="worker-b",
        lease_seconds=5,
    )

    assert first is not None
    assert duplicate is None

    restored = InMemoryRepository.load_state(repository.dump_state())

    assert restored.list_trials(run_id)[0].status.value == "PENDING"
    assert restored.list_pending_outbox(run_id) == [first.trial.id]
    assert restored.attempts[first.attempt.id].status.value == "LOST"


@pytest.mark.asyncio
async def test_target_adapter_exception_retries_with_new_attempt() -> None:
    attempts = 0

    async def flaky_target(input_value, runtime):
        del input_value, runtime
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("transient")
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "ok"},
        )

    case = TestCase(
        case_key="llm",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="hello"),
        evaluation_context=EvaluationContext(expected={"answer": "ok"}),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[ExactMatchEvaluator()],
        adapter=PythonFunctionAdapter(flaky_target),
        max_attempts=2,
    )

    run = await runner.run(run_id)

    assert run.status.value == "COMPLETED"
    assert attempts == 2
    assert len(repository.attempts) == 2


@pytest.mark.asyncio
async def test_evaluator_failure_is_isolated_and_trial_incomplete() -> None:
    class BrokenEvaluator(ExactMatchEvaluator):
        name = "broken"

        def __init__(self):
            super().__init__()
            self.version.name = "broken"

        async def evaluate(self, case, execution, runtime):
            raise RuntimeError("broken evaluator")

    case = TestCase(
        case_key="llm",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="hello"),
        evaluation_context=EvaluationContext(expected={"answer": "ok"}),
    )

    async def target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "ok"},
        )

    broken = BrokenEvaluator()
    exact = ExactMatchEvaluator()
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[broken, exact],
        adapter=PythonFunctionAdapter(target),
    )

    run = await runner.run(run_id)
    trial = repository.list_trials(run_id)[0]
    results = repository.list_results(trial.evaluation_batch_id)

    assert run.status.value == "COMPLETED_WITH_ERRORS"
    assert trial.status.value == "INCOMPLETE"
    assert {result.status.value for result in results} == {"EVALUATOR_ERROR", "PASSED"}


@pytest.mark.asyncio
async def test_benchmark_threshold_policy_applies_to_evaluator_output() -> None:
    class LowScoreEvaluator(ExactMatchEvaluator):
        name = "low_score"

        def __init__(self):
            super().__init__()
            self.version.name = self.name

        async def evaluate(self, case, execution, runtime):
            del case, execution, runtime
            return numeric_score(
                metric_key=self.name,
                value=0.0,
                threshold=None,
            )

    case = TestCase(
        case_key="llm",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="hello"),
        evaluation_context=EvaluationContext(expected={"answer": "ok"}),
    )

    async def target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "ok"},
        )

    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[LowScoreEvaluator()],
        adapter=PythonFunctionAdapter(target),
        metric_policy={"low_score": 0.5},
    )

    await runner.run(run_id)

    trial = repository.list_trials(run_id)[0]
    result = repository.list_results(trial.evaluation_batch_id)[0]
    assert result.status == result.score.status
    assert result.status.value == "FAILED"
    assert result.score.threshold == 0.5


@pytest.mark.asyncio
async def test_not_applicable_only_does_not_make_run_incomplete() -> None:
    class NotApplicableEvaluator(ExactMatchEvaluator):
        name = "not_applicable"

        def __init__(self):
            super().__init__()
            self.version.name = self.name

        async def evaluate(self, case, execution, runtime):
            del case, execution, runtime
            return non_applicable(self.name, "not applicable for this sample")

    case = TestCase(
        case_key="unanswerable",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="unknown"),
        evaluation_context=EvaluationContext(expected={}),
    )

    async def target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "unavailable"},
        )

    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[NotApplicableEvaluator()],
        adapter=PythonFunctionAdapter(target),
    )

    run = await runner.run(run_id)
    summary = repository.get_summary(run_id)

    assert run.status.value == "COMPLETED"
    assert summary.incomplete_count == 0


@pytest.mark.asyncio
async def test_target_failure_remains_in_end_to_end_denominator() -> None:
    async def target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.TARGET_FAILED,
            error={"error_class": "TARGET_EXECUTION", "code": "AGENT_FAILED", "message": "loop"},
            counts_as_task_failure=True,
        )

    case = TestCase(
        case_key="agent",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="fail"),
        evaluation_context=EvaluationContext(expected=AgentExpected()),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[TaskCompletionEvaluator()],
        adapter=PythonFunctionAdapter(target),
    )

    await runner.run(run_id)
    summary = repository.get_summary(run_id)

    assert summary.target_failure_count == 1
    assert summary.end_to_end_task_success_rate == 0.0


@pytest.mark.asyncio
async def test_target_timeout_is_recorded_and_counted_as_task_failure() -> None:
    async def slow_target(input_value, runtime):
        del input_value, runtime
        await asyncio.sleep(0.1)
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "late"},
        )

    case = TestCase(
        case_key="slow",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="slow"),
        evaluation_context=EvaluationContext(expected={"answer": "late"}),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[ExactMatchEvaluator()],
        adapter=PythonFunctionAdapter(slow_target),
        timeout_seconds=0.01,
    )

    await runner.run(run_id)
    trial = repository.list_trials(run_id)[0]
    summary = repository.get_summary(run_id)

    assert trial.status.value == "TIMED_OUT"
    assert summary.target_failure_count == 1
    assert summary.end_to_end_task_success_rate == 0.0


@pytest.mark.asyncio
async def test_agent_forced_task_failure_cannot_be_overridden_by_passing_metrics() -> None:
    async def stopped_target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.PARTIAL,
            output={"answer": "done"},
            finish_reason=FinishReason.MAX_STEPS,
            counts_as_task_failure=True,
        )

    case = TestCase(
        case_key="forced-failure",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="loop forever"),
        evaluation_context=EvaluationContext(expected={"answer": "done"}),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[ExactMatchEvaluator()],
        adapter=PythonFunctionAdapter(stopped_target),
    )

    await runner.run(run_id)
    summary = repository.get_summary(run_id)

    assert summary.task_success_count == 0
    assert summary.task_failure_count == 1
    assert summary.end_to_end_task_success_rate == 0.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("collected", "expected_tool_distribution"),
    [(True, {"1": 3}), (False, {})],
)
async def test_agent_repeated_trials_report_observed_stability(
    collected, expected_tool_distribution
) -> None:
    case = agent_case()
    evaluator = TaskCompletionEvaluator()
    repository = InMemoryRepository()
    dataset = DatasetVersion(version=1, cases=[case])
    benchmark = BenchmarkVersion(
        version=1,
        dataset_version_id=dataset.id,
        evaluator_version_ids=[evaluator.version.id],
        trials_per_case=3,
    )
    target = TargetVersion(
        version=1,
        adapter_name="python",
        capabilities={Capability.TOOLS},
    )
    spec = RunSpec(
        name="agent-stability",
        dataset_version_id=dataset.id,
        benchmark_version_id=benchmark.id,
        target_version_id=target.id,
        evaluator_version_ids=[evaluator.version.id],
        experiment=ExperimentSpec(name="agent-stability"),
        seed=17,
    )
    run = EvaluationRun(spec=spec)
    seeds = [derive_seed(spec.seed, case.case_key, index) for index in range(3)]
    failed_seed = seeds[0]
    trials = [
        Trial(
            run_id=run.id,
            case_key=case.case_key,
            trial_index=index,
            seed=seed,
        )
        for index, seed in enumerate(seeds)
    ]

    async def target_execution(input_value: TargetInput, runtime):
        del input_value
        assert runtime.environment is not None
        if runtime.seed != failed_seed:
            await runtime.environment.execute_tool(
                "cancel_order",
                {"order_id": "1"},
            )
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "refund scheduled"},
            tool_calls=[
                ToolCallRecord(
                    tool_call_id=f"call-{runtime.seed}",
                    sequence_no=0,
                    tool_name="cancel_order",
                    arguments={"order_id": "1"},
                    side_effect="WRITE",
                )
            ],
            tool_calls_collected=collected,
        )

    repository.save_dataset(dataset)
    repository.save_benchmark(benchmark)
    repository.save_target(target)
    repository.save_evaluator(evaluator)
    repository.create_run(run, trials)
    runner = EvaluationRunner(
        repository=repository,
        target_adapter=PythonFunctionAdapter(target_execution),
        evaluators={evaluator.version.id: evaluator},
        collector=DefaultCollector(),
        aggregator=DefaultAggregator(),
        environment_factory=agent_environment,
        config=RunnerConfig(worker_id="stability-worker", lease_seconds=5),
    )

    await runner.run(run.id)
    stability = repository.get_summary(run.id).stability

    assert stability is not None
    assert stability.k == 3
    assert stability.valid_trials == 3
    assert stability.pass_at_k == pytest.approx(1.0)
    assert stability.pass_hat_k == pytest.approx(0.0)
    assert stability.average_task_completion == pytest.approx(2 / 3)
    assert stability.cases[0].tool_call_count_distribution == expected_tool_distribution
    assert {
        repository.get_execution(trial.execution_result_id).tool_calls_collected
        for trial in repository.list_trials(run.id)
    } == {collected}
    state = repository.dump_state()
    result = next(iter(state["results"].values()))[0]
    result["usage"]["inputTokens"] = 0
    assert (
        InMemoryRepository.load_state(state)
        .list_results(result["evaluationBatchId"])[0]
        .usage.input_tokens
        == 0
    )
    state.pop("telemetryVersion", None)
    assert (
        InMemoryRepository.load_state(state)
        .list_results(result["evaluationBatchId"])[0]
        .usage.input_tokens
        is None
    )


@pytest.mark.asyncio
async def test_cancel_during_target_marks_cancelled_and_cleans_environment() -> None:
    created: list[StatefulMockEnvironment] = []
    run_holder: dict[str, str] = {}

    def factory(_):
        environment = agent_environment(_)
        created.append(environment)
        return environment

    async def cancelling_target(input_value, runtime):
        del input_value
        assert runtime.environment is not None
        await runtime.environment.execute_tool("get_order", {"order_id": "1"})
        repository.cancel_run(run_holder["run_id"])
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "cancelled by user"},
        )

    case = agent_case()
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[TaskCompletionEvaluator()],
        adapter=PythonFunctionAdapter(cancelling_target),
        environment_factory=factory,
        max_attempts=1,
    )
    run_holder["run_id"] = run_id

    await runner.run(run_id)
    trial = repository.list_trials(run_id)[0]

    assert trial.status.value == "CANCELLED"
    assert len(created) == 1
    assert created[0].is_destroyed is True


@pytest.mark.asyncio
async def test_evaluator_retries_independently_without_rerunning_target() -> None:
    target_calls = 0
    evaluator_calls = 0

    class FlakyEvaluator(ExactMatchEvaluator):
        name = "flaky_evaluator"

        def __init__(self):
            super().__init__()
            self.version.name = self.name

        async def evaluate(self, case, execution, runtime):
            nonlocal evaluator_calls
            evaluator_calls += 1
            if evaluator_calls == 1:
                raise RuntimeError("retry evaluator")
            return await super().evaluate(case, execution, runtime)

    async def target(input_value, runtime):
        del input_value, runtime
        nonlocal target_calls
        target_calls += 1
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "ok"},
        )

    case = TestCase(
        case_key="llm",
        case_type=CaseType.LLM,
        target_input=TargetInput(query="hello"),
        evaluation_context=EvaluationContext(expected={"answer": "ok"}),
    )
    repository, runner, run_id = build_runner(
        cases=[case],
        evaluators=[FlakyEvaluator()],
        adapter=PythonFunctionAdapter(target),
        evaluator_max_attempts=2,
    )

    await runner.run(run_id)

    assert target_calls == 1
    assert evaluator_calls == 2
    trial = repository.list_trials(run_id)[0]
    attempts = repository.list_evaluation_attempts(trial.evaluation_batch_id)
    results = repository.list_results(trial.evaluation_batch_id)
    assert trial.status.value == "COMPLETED"
    assert [attempt.status.value for attempt in attempts] == ["ERROR", "SUCCEEDED"]
    assert attempts[-1].evaluator_version_id == results[0].evaluator_version_id


@pytest.mark.asyncio
async def test_runner_overrides_agent_supplied_environment_snapshot() -> None:
    async def lying_target(input_value, runtime):
        del input_value, runtime
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": "refund created"},
            environment_snapshot=EnvironmentSnapshot(
                state={"orders": {"1": {"status": "cancelled", "refund_status": "pending"}}}
            ),
        )

    repository, runner, run_id = build_runner(
        cases=[agent_case()],
        evaluators=[TaskCompletionEvaluator()],
        adapter=PythonFunctionAdapter(lying_target),
        environment_factory=agent_environment,
    )

    await runner.run(run_id)
    trial = repository.list_trials(run_id)[0]
    execution = repository.get_execution(trial.execution_result_id)
    result = repository.list_results(trial.evaluation_batch_id)[0]

    assert execution.environment_snapshot.state["orders"]["1"]["status"] == "active"
    assert result.status.value == "FAILED"


async def _unused_target(input_value, runtime):
    del input_value, runtime
    return TargetObservation(status=ExecutionStatus.SUCCEEDED, output={"answer": "unused"})
