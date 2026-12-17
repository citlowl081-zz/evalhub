from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from evalhub.domain.models import ExecutionResult, Span

StageGroups = Mapping[str, tuple[str, str]]


def execution_stages(
    execution: ExecutionResult, stage_groups: StageGroups | None = None
) -> list[dict[str, Any]]:
    """Stage spans when the target reports them, otherwise one stage per tool name.

    A span's own ``stageGroup`` attribute wins; ``stage_groups`` maps stage ids of
    older traces (recorded before the adapter emitted groups) to ``(key, label)``.
    """
    spans = execution.trace.spans if execution.trace is not None else []
    staged = [
        span
        for span in spans
        if span.span_type == "AGENT" and str(span.attributes.get("stageId") or "").strip()
    ]
    if staged:
        keyed = [(*_stage_key(span, stage_groups or {}), span) for span in staged]
    else:
        keyed = [(span.name, span.name, span) for span in spans if span.span_type == "TOOL"]
    stages: dict[str, dict[str, Any]] = {}
    for key, label, span in sorted(keyed, key=lambda item: (item[2].started_at, item[2].span_id)):
        current = stages.setdefault(
            key,
            {"key": key, "label": label, "durationMs": None, "status": "OK", "runs": 0},
        )
        current["runs"] += 1
        duration = _duration_ms(span)
        if duration is not None:
            current["durationMs"] = (current["durationMs"] or 0) + duration
        if span.status == "ERROR":
            current["status"] = "ERROR"
    for stage in stages.values():
        stage["repeated"] = _repeats(stage["key"], stage["runs"], keyed)
    return list(stages.values())


def case_trace_row(
    execution: ExecutionResult | None,
    *,
    trial_id: str,
    case_key: str,
    trial_index: int,
    trial_status: str,
    stage_groups: StageGroups | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "trialId": trial_id,
        "caseKey": case_key,
        "trialIndex": trial_index,
        "trialStatus": trial_status,
        "executionResultId": None,
        "traceId": None,
        "durationMs": None,
        "toolCalls": None,
        "failedSteps": None,
        "tokens": None,
        "stages": [],
    }
    if execution is None:
        return row
    spans = execution.trace.spans if execution.trace is not None else []
    usage = execution.usage
    token_parts = [
        value
        for value in (
            usage.input_tokens if usage is not None else None,
            usage.output_tokens if usage is not None else None,
        )
        if value is not None
    ]
    tokens = sum(token_parts) if token_parts else None
    collected = execution.tool_calls_collected is not False
    row.update(
        executionResultId=execution.id,
        traceId=execution.trace.trace_id if execution.trace is not None else None,
        durationMs=_latency_ms(execution, spans),
        toolCalls=len(execution.tool_calls) if collected else None,
        failedSteps=sum(1 for span in spans if span.status == "ERROR") if spans else None,
        tokens=tokens if tokens is not None and tokens > 0 else None,
        stages=execution_stages(execution, stage_groups),
    )
    return row


def stage_order(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Stages ordered by where they usually appear, labelled by their first seen name."""
    positions: dict[str, list[int]] = {}
    labels: dict[str, str] = {}
    for row in rows:
        for index, stage in enumerate(row["stages"]):
            positions.setdefault(stage["key"], []).append(index)
            labels.setdefault(stage["key"], stage["label"])
    ordered = sorted(positions, key=lambda key: (sum(positions[key]) / len(positions[key]), key))
    return [{"key": key, "label": labels[key]} for key in ordered]


def _stage_key(span: Span, stage_groups: StageGroups) -> tuple[str, str]:
    stage_id = str(span.attributes.get("stageId")).strip()
    group = str(span.attributes.get("stageGroup") or "").strip()
    if group:
        return group, str(span.attributes.get("stageGroupLabel") or span.name)
    return stage_groups.get(stage_id, (stage_id, span.name))


def _repeats(key: str, runs: int, keyed: list[tuple[str, str, Span]]) -> int:
    """Distinct sub-stages folded into one group are one pass, not a repeat."""
    names = {span.attributes.get("stageId") for item_key, _label, span in keyed if item_key == key}
    return max(0, runs - max(len(names), 1))


def _duration_ms(span: Span) -> int | None:
    if span.ended_at is None:
        return None
    return max(0, int((span.ended_at - span.started_at).total_seconds() * 1000))


def _latency_ms(execution: ExecutionResult, spans: list[Span]) -> int | None:
    if execution.execution_duration_ms is not None:
        return execution.execution_duration_ms
    ended = [span.ended_at for span in spans if span.ended_at is not None]
    if not spans or not ended:
        return None
    start = min(span.started_at for span in spans)
    return max(0, int((max(ended) - start).total_seconds() * 1000))
