from evalhub.domain.models import ExecutionResult, ExecutionStatus, TargetInput, Trace


def test_missing_trace_and_collected_empty_trace_are_distinct() -> None:
    missing = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="hello"),
        trace=None,
    )
    empty = ExecutionResult(
        attempt_id="attempt-2",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="hello"),
        trace=Trace(spans=[]),
    )

    assert missing.trace is None
    assert empty.trace is not None
    assert empty.trace.spans == []
