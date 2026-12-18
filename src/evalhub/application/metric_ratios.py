"""Counts behind per-case rate metrics, so a run can report a pooled rate."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_VALID = {"PASSED", "FAILED"}


def metric_ratio(
    metric_key: str, status: str, evidence: Mapping[str, Any] | None
) -> dict[str, int] | None:
    """Good events over all events, in the direction of the shown (normalized) score."""
    if status not in _VALID or not evidence:
        return None
    counts = _counts(metric_key, evidence)
    if counts is None:
        return None
    good, total = counts
    if total <= 0:
        return None
    return {"numerator": max(0, min(good, total)), "denominator": total}


def _counts(metric_key: str, evidence: Mapping[str, Any]) -> tuple[int, int] | None:
    try:
        if metric_key == "tool_execution_success_rate":
            return int(evidence["successfulCalls"]), int(evidence["totalCalls"])
        if metric_key == "invalid_tool_call_rate":
            total = int(evidence["totalCalls"])
            return total - int(evidence["invalidCalls"]), total
        if metric_key == "redundant_tool_call_count":
            total = int(evidence["totalCalls"])
            return total - len(evidence.get("redundantSequences") or []), total
        if metric_key == "recovery_success_rate":
            return len(evidence["recoveredTools"]), len(evidence["failedTools"])
        if metric_key == "step_efficiency":
            steps = int(evidence["stepCount"])
            return steps - int(evidence["redundantCalls"]), steps
    except (KeyError, TypeError, ValueError):
        return None
    return None
