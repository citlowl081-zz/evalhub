from evalhub.aggregators.default import task_success_rate
from evalhub.domain.models import RunSummary


def test_task_success_rate_is_unknown_when_no_task_outcome_is_applicable() -> None:
    assert task_success_rate(0, 0) is None
    assert task_success_rate(0, 2) == 0.0
    assert task_success_rate(3, 1) == 0.75


def test_stored_summary_does_not_turn_not_applicable_tasks_into_zero() -> None:
    summary = RunSummary.from_storage(
        {
            "runId": "run-1",
            "totalTrials": 5,
            "targetSuccessCount": 5,
            "targetFailureCount": 0,
            "taskSuccessCount": 0,
            "taskFailureCount": 0,
            "cancelledCount": 0,
            "infrastructureErrorCount": 0,
            "evaluatorErrorCount": 0,
            "judgeErrorCount": 0,
            "incompleteCount": 0,
            "endToEndTaskSuccessRate": 0.0,
            "telemetryVersion": 2,
        }
    )

    assert summary.end_to_end_task_success_rate is None
