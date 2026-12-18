from datetime import UTC, datetime, timedelta

from evalhub.aggregators.default import fold_metric_results
from evalhub.domain.models import (
    EvaluationBatch,
    EvaluationBatchKind,
    EvaluationBatchStatus,
    EvaluationResult,
    MetricStatus,
    MetricValueType,
    Score,
    ScoreValue,
)


def _batch(kind: str, when: datetime, evaluators: list[str]) -> EvaluationBatch:
    return EvaluationBatch(
        execution_result_id="execution-1",
        trial_id="trial-1",
        status=EvaluationBatchStatus.COMPLETED,
        kind=EvaluationBatchKind(kind),
        evaluator_version_ids=evaluators,
        created_at=when,
    )


def _result(batch_id: str, key: str, status: MetricStatus) -> EvaluationResult:
    return EvaluationResult(
        evaluation_batch_id=batch_id,
        execution_result_id="execution-1",
        evaluator_version_id=key,
        status=status,
        score=Score(
            metric_key=key,
            metric_name=key,
            value=ScoreValue(value_type=MetricValueType.NUMERIC, numeric=1),
            status=status,
        ),
        created_at=datetime.now(UTC),
    )


def test_a_later_rescore_replaces_the_original_missing_score() -> None:
    start = datetime(2026, 12, 16, tzinfo=UTC)
    main = _batch("MAIN", start, ["goals", "tools"])
    rescore = _batch("RESCORE", start + timedelta(minutes=5), ["goals"])
    grouped = {
        main.id: [
            _result(main.id, "mandatory_goal_coverage", MetricStatus.DATA_MISSING),
            _result(main.id, "tool_execution_success_rate", MetricStatus.PASSED),
        ],
        rescore.id: [_result(rescore.id, "mandatory_goal_coverage", MetricStatus.PASSED)],
    }

    expected, latest = fold_metric_results([rescore, main], grouped)

    assert expected == ["goals", "tools"]
    assert {item.score.metric_key: item.status for item in latest} == {
        "mandatory_goal_coverage": MetricStatus.PASSED,
        "tool_execution_success_rate": MetricStatus.PASSED,
    }
