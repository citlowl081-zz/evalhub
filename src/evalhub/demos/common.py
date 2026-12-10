from __future__ import annotations

from collections.abc import Callable

from evalhub.domain.models import (
    BenchmarkVersion,
    DatasetVersion,
    EvaluationRun,
    ExperimentSpec,
    RunSpec,
    TargetVersion,
    TestCase,
    Trial,
    derive_seed,
)
from evalhub.repositories.memory import InMemoryRepository
from evalhub.runner.engine import EvaluationRunner, RunnerConfig


def build_demo_run(
    *,
    repository: InMemoryRepository,
    name: str,
    cases: list[TestCase],
    evaluators,
    adapter_name: str,
    adapter,
    environment_factory: Callable | None = None,
) -> tuple[EvaluationRunner, EvaluationRun]:
    dataset = DatasetVersion(version=1, cases=cases)
    benchmark = BenchmarkVersion(
        version=1,
        dataset_version_id=dataset.id,
        evaluator_version_ids=[evaluator.version.id for evaluator in evaluators],
        metric_policy={"mode": "deterministic"},
    )
    target = TargetVersion(
        version=1,
        adapter_name=adapter_name,
        adapter_config={"demo": True},
    )
    spec = RunSpec(
        name=name,
        dataset_version_id=dataset.id,
        benchmark_version_id=benchmark.id,
        target_version_id=target.id,
        evaluator_version_ids=[evaluator.version.id for evaluator in evaluators],
        experiment=ExperimentSpec(name=name),
        max_concurrency=2,
        max_attempts=2,
        evaluator_max_attempts=1,
    )
    run = EvaluationRun(spec=spec)
    trials = [
        Trial(
            run_id=run.id,
            case_key=case.case_key,
            trial_index=0,
            seed=derive_seed(spec.seed, case.case_key, 0),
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
        collector=_collector(),
        aggregator=_aggregator(),
        environment_factory=environment_factory,
        judge_provider=None,
        config=RunnerConfig(worker_id=f"{name}-worker", lease_seconds=30),
    )
    return runner, run


def _collector():
    from evalhub.collectors.default import DefaultCollector

    return DefaultCollector()


def _aggregator():
    from evalhub.aggregators.default import DefaultAggregator

    return DefaultAggregator()
