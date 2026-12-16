from evalhub.application.comparison import compare_batches, compare_runs, comparison_factors
from evalhub.domain.models import (
    EvaluationBatch,
    EvaluationBatchStatus,
    ExperimentSpec,
    RunSpec,
)


def run_spec(*, target: str, evaluators: list[str]) -> RunSpec:
    return RunSpec(
        name="experiment",
        dataset_version_id="dataset-1",
        benchmark_version_id="benchmark-1",
        target_version_id=target,
        evaluator_version_ids=evaluators,
        experiment=ExperimentSpec(name="ab"),
    )


def test_target_version_change_is_declared_ab_variable() -> None:
    left = run_spec(target="target-a", evaluators=["eval-a"])
    right = run_spec(target="target-b", evaluators=["eval-a"])

    result = compare_runs(left, right)

    assert result.comparable is True
    assert result.allowed_changes == ["target_version_id"]


def test_evaluator_change_is_undeclared_for_black_box_experiment() -> None:
    left = run_spec(target="target-a", evaluators=["eval-a"])
    right = run_spec(target="target-a", evaluators=["eval-b"])

    result = compare_runs(left, right)

    assert result.comparable is False
    assert "evaluator_set_hash" in result.undeclared_changes


def test_factor_table_matches_the_comparability_verdict() -> None:
    left = run_spec(target="target-a", evaluators=["eval-a"])
    right = run_spec(target="target-b", evaluators=["eval-b"])

    rows = {row["factor"]: row for row in comparison_factors(left, right)}

    assert rows["dataset_version_id"]["status"] == "SAME"
    assert rows["target_version_id"]["status"] == "ALLOWED_CHANGE"
    assert rows["target_version_id"]["left"] == "target-a"
    assert rows["target_version_id"]["right"] == "target-b"
    assert rows["evaluator_set_hash"]["status"] == "UNDECLARED_CHANGE"
    undeclared = sorted(
        factor for factor, row in rows.items() if row["status"] == "UNDECLARED_CHANGE"
    )
    assert undeclared == compare_runs(left, right).undeclared_changes


def test_rescore_batches_compare_on_same_execution_result() -> None:
    left = EvaluationBatch(
        execution_result_id="execution-1",
        trial_id="trial-1",
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["eval-v1"],
    )
    right = EvaluationBatch(
        execution_result_id="execution-1",
        trial_id="trial-1",
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["eval-v2"],
    )

    result = compare_batches(left, right)

    assert result.comparable is True
    assert result.allowed_changes == ["evaluator_version_ids"]
