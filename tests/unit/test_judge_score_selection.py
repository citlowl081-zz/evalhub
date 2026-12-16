from __future__ import annotations

from datetime import UTC, datetime, timedelta

from evalhub.domain.models import (
    EvaluationBatch,
    EvaluationBatchStatus,
    EvaluationResult,
    MetricStatus,
    MetricValueType,
    Score,
    ScoreValue,
    Trial,
)
from evalhub.services.evalhub import EvalHubService


class _Repository:
    def __init__(self, trial: Trial, batches: list[EvaluationBatch], results: dict) -> None:
        self._trial = trial
        self._batches = batches
        self._results = results

    def list_trials(self, run_id: str) -> list[Trial]:
        return [self._trial]

    def list_batches(self, execution_result_id: str) -> list[EvaluationBatch]:
        return self._batches

    def list_results(self, batch_id: str) -> list[EvaluationResult]:
        return self._results[batch_id]


def _result(batch_id: str, key: str, status: MetricStatus, reason: str, score: float | None):
    return EvaluationResult(
        evaluation_batch_id=batch_id,
        execution_result_id="execution-1",
        evaluator_version_id=key,
        status=status,
        score=Score(
            metric_key=key,
            metric_name=key,
            value=ScoreValue(value_type=MetricValueType.NUMERIC, numeric=score),
            status=status,
            reason=reason,
            normalized=score,
        ),
    )


def test_a_process_metric_rescore_does_not_replace_the_prompt_score() -> None:
    started = datetime(2026, 12, 15, tzinfo=UTC)
    judge = EvaluationBatch(
        id="judge-batch",
        execution_result_id="execution-1",
        trial_id="trial-1",
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["rubric"],
        judge_config_version_ids=["judge-config"],
        created_at=started,
    )
    process = EvaluationBatch(
        id="process-batch",
        execution_result_id="execution-1",
        trial_id="trial-1",
        status=EvaluationBatchStatus.COMPLETED,
        evaluator_version_ids=["recovery"],
        judge_config_version_ids=["judge-config"],
        created_at=started + timedelta(minutes=5),
    )
    trial = Trial(
        id="trial-1",
        run_id="run-1",
        case_key="ny-terminal",
        trial_index=0,
        seed=1,
        execution_result_id="execution-1",
    )
    service = EvalHubService(
        _Repository(
            trial,
            [judge, process],
            {
                "judge-batch": [
                    _result(
                        "judge-batch",
                        "rubric_judge",
                        MetricStatus.PASSED,
                        "报告核对通过",
                        1.0,
                    )
                ],
                "process-batch": [
                    _result(
                        "process-batch",
                        "recovery_success_rate",
                        MetricStatus.NOT_APPLICABLE,
                        "这次没有失败的工具，不适用",
                        None,
                    )
                ],
            },
        ),
        settings=None,  # type: ignore[arg-type]
    )

    row = service.judge_scores("run-1")[0]

    assert row["batchId"] == "judge-batch"
    assert row["status"] == "PASSED"
    assert row["score"] == 1.0
    assert row["reason"] == "报告核对通过"
