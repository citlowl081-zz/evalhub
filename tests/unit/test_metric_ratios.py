from evalhub.application.metric_ratios import metric_ratio


def test_call_rates_carry_the_counts_behind_the_shown_score() -> None:
    assert metric_ratio(
        "tool_execution_success_rate", "PASSED", {"successfulCalls": 5, "totalCalls": 7}
    ) == {"numerator": 5, "denominator": 7}
    assert metric_ratio(
        "invalid_tool_call_rate", "PASSED", {"invalidCalls": 2, "totalCalls": 7}
    ) == {"numerator": 5, "denominator": 7}
    assert metric_ratio(
        "redundant_tool_call_count", "FAILED", {"redundantSequences": [3], "totalCalls": 4}
    ) == {"numerator": 3, "denominator": 4}
    assert metric_ratio(
        "recovery_success_rate",
        "PASSED",
        {"failedTools": ["a", "b"], "recoveredTools": ["a"]},
    ) == {"numerator": 1, "denominator": 2}
    assert metric_ratio(
        "step_efficiency", "PASSED", {"stepCount": 10, "redundantCalls": 12}
    ) == {"numerator": 0, "denominator": 10}


def test_no_ratio_without_a_valid_score_or_counts() -> None:
    assert metric_ratio("tool_execution_success_rate", "DATA_MISSING", {"totalCalls": 7}) is None
    assert metric_ratio("tool_execution_success_rate", "PASSED", {}) is None
    assert metric_ratio("tool_execution_success_rate", "PASSED", {"totalCalls": 0}) is None
    assert metric_ratio("rubric_judge", "PASSED", {"totalCalls": 7}) is None
