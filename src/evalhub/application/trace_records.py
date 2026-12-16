from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from evalhub.application.agent_observability import sanitize_value
from evalhub.domain.models import ExecutionResult, LLMCallRecord, Span, ToolCallRecord, Trace, Usage

_PREVIEW_LIMIT = 160


def trace_record_summary(
    trace: Trace,
    execution: ExecutionResult,
    run_id: str,
    case_key: str,
    trial_index: int,
) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for span in trace.spans:
        kind = _observation_type(span)
        counts[kind] = counts.get(kind, 0) + 1
    return {
        "id": trace.trace_id,
        "name": _trace_name(trace, case_key),
        "status": trace.status,
        "timestamp": execution.recorded_at.isoformat(),
        "latencyMs": _latency_ms(execution),
        "inputPreview": _preview(_input_text(execution)),
        "outputPreview": _preview(_output_text(execution)),
        "observationCount": len(trace.spans),
        "observationCounts": {key: counts[key] for key in sorted(counts)},
        **_token_fields(execution),
        "runId": run_id,
        "caseKey": case_key,
        "trialIndex": trial_index,
        "executionResultId": execution.id,
        "externalTraceId": trace.external_trace_id,
        "schema": trace.trace_schema,
        "legacy": bool(trace.spans)
        and not any("observationType" in span.attributes for span in trace.spans),
    }


def group_trace_records(
    items: list[dict[str, Any]],
    run_label: Callable[[str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fold trace summaries into one row per run, newest run first."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        groups.setdefault(str(item["runId"]), []).append(item)
    rows = []
    for run_id, traces in groups.items():
        ordered = sorted(traces, key=_trace_order)
        latencies = [item["latencyMs"] for item in ordered if item.get("latencyMs") is not None]
        counts: dict[str, int] = {}
        for item in ordered:
            for kind, count in item["observationCounts"].items():
                counts[kind] = counts.get(kind, 0) + count
        rows.append(
            {
                "runId": run_id,
                **run_label(run_id),
                "pipelineCode": ordered[0].get("pipelineCode"),
                "defaultTraceId": ordered[0].get("id"),
                "timestamp": max(item["timestamp"] for item in ordered),
                "traceCount": len(ordered),
                "failedCount": sum(item["status"] == "ERROR" for item in ordered),
                "avgLatencyMs": round(sum(latencies) / len(latencies)) if latencies else None,
                "observationCounts": {key: counts[key] for key in sorted(counts)},
                "legacy": all(item["legacy"] for item in ordered),
                "traces": ordered,
            }
        )
    return rows


def _trace_order(item: dict[str, Any]) -> tuple[int, str, str]:
    trial = item.get("trialIndex")
    trial_index = trial if isinstance(trial, int) else 10**9
    return (trial_index, str(item.get("timestamp") or ""), str(item.get("id") or ""))


def trace_record_detail(
    trace: Trace,
    execution: ExecutionResult,
    run_id: str,
    case_key: str,
    trial_index: int,
) -> dict[str, Any]:
    summary = trace_record_summary(trace, execution, run_id, case_key, trial_index)
    observations = [
        _observation(span, execution)
        for span in sorted(trace.spans, key=lambda item: (item.started_at, item.span_id))
    ]
    return {
        **summary,
        "input": _input_payload(execution),
        "output": sanitize_value(execution.output) if execution.output is not None else None,
        "finalState": (
            sanitize_value(execution.environment_snapshot.state)
            if execution.environment_snapshot is not None
            else None
        ),
        "observations": observations,
    }


def matches_trace_query(summary: dict[str, Any], query: str) -> bool:
    needle = query.strip().casefold()
    if not needle:
        return True
    fields = (
        summary.get("id"),
        summary.get("name"),
        summary.get("inputPreview"),
        summary.get("outputPreview"),
        summary.get("caseKey"),
        summary.get("runId"),
        summary.get("pipelineCode"),
        summary.get("externalTraceId"),
        summary.get("executionResultId"),
    )
    return any(needle in str(field).casefold() for field in fields if field is not None)


def _trace_name(trace: Trace, case_key: str) -> str:
    known = {span.span_id for span in trace.spans}
    roots = [
        span
        for span in trace.spans
        if span.parent_span_id is None or span.parent_span_id not in known
    ]
    if roots:
        return min(roots, key=lambda span: (span.started_at, span.span_id)).name
    if trace.external_trace_id:
        return trace.external_trace_id
    return case_key or trace.trace_id


def _latency_ms(execution: ExecutionResult) -> int | None:
    if execution.execution_duration_ms is not None:
        return execution.execution_duration_ms
    if execution.usage.latency_ms > 0:
        return execution.usage.latency_ms
    spans = execution.trace.spans if execution.trace is not None else []
    ended = [span.ended_at for span in spans if span.ended_at is not None]
    if not spans or not ended:
        return None
    start = min(span.started_at for span in spans)
    finish = max(ended)
    return max(0, int((finish - start).total_seconds() * 1000))


def _token_fields(execution: ExecutionResult) -> dict[str, int | float | None]:
    usage = execution.usage
    if _usage_present(usage):
        return {
            "inputTokens": usage.input_tokens,
            "outputTokens": usage.output_tokens,
            "cost": usage.cost,
        }
    calls = execution.llm_calls
    if calls and any(_usage_present(call.usage) for call in calls):
        costs = [call.usage.cost for call in calls if call.usage.cost is not None]
        return {
            "inputTokens": sum(call.usage.input_tokens for call in calls),
            "outputTokens": sum(call.usage.output_tokens for call in calls),
            "cost": sum(costs) if costs else None,
        }
    return {"inputTokens": None, "outputTokens": None, "cost": None}


def _usage_present(usage: Usage) -> bool:
    return usage.input_tokens > 0 or usage.output_tokens > 0 or usage.cost is not None


def _input_text(execution: ExecutionResult) -> str | None:
    if execution.target_input.query:
        return execution.target_input.query
    for message in reversed(execution.target_input.messages):
        if message.content:
            return message.content
    return None


def _output_text(execution: ExecutionResult) -> str | None:
    output = execution.output
    if output is None:
        return None
    if isinstance(output, dict):
        for key in ("answer", "text", "content", "output", "message"):
            value = output.get(key)
            if isinstance(value, str) and value.strip():
                return value
    rendered = json.dumps(sanitize_value(output), ensure_ascii=False, sort_keys=True)
    return rendered


def _input_payload(execution: ExecutionResult) -> dict[str, Any] | str | None:
    if execution.target_input.query:
        return execution.target_input.query
    if execution.target_input.messages:
        return sanitize_value(
            [message.model_dump(mode="json") for message in execution.target_input.messages]
        )
    return None


def _preview(value: str | None) -> str | None:
    if value is None:
        return None
    compact = " ".join(value.split())
    if not compact:
        return None
    if len(compact) <= _PREVIEW_LIMIT:
        return compact
    return f"{compact[: _PREVIEW_LIMIT - 1]}…"


def _observation(span: Span, execution: ExecutionResult) -> dict[str, Any]:
    metadata = sanitize_value(dict(span.attributes))
    explicit_input = metadata.pop("input", None) if isinstance(metadata, dict) else None
    explicit_output = metadata.pop("output", None) if isinstance(metadata, dict) else None
    if isinstance(metadata, dict):
        metadata.pop("observationType", None)
        metadata.pop("level", None)
    tool = _match_tool(span, execution.tool_calls, metadata if isinstance(metadata, dict) else {})
    llm = _match_llm(span, execution.llm_calls)
    observed_input = explicit_input
    observed_output = explicit_output
    if tool is not None:
        if observed_input is None:
            observed_input = sanitize_value(tool.arguments)
        if observed_output is None and tool.result is not None:
            observed_output = sanitize_value(tool.result)
    if llm is not None:
        if observed_input is None and llm.messages:
            observed_input = sanitize_value(
                [message.model_dump(mode="json") for message in llm.messages]
            )
        if observed_output is None and llm.response_text is not None:
            observed_output = llm.response_text
    duration_ms = (
        max(0, int((span.ended_at - span.started_at).total_seconds() * 1000))
        if span.ended_at is not None
        else None
    )
    return {
        "id": span.span_id,
        "parentId": span.parent_span_id,
        "type": span.span_type,
        "observationType": _observation_type(span),
        "level": _level(span),
        "name": span.name,
        "status": span.status,
        "startedAt": span.started_at.isoformat(),
        "endedAt": span.ended_at.isoformat() if span.ended_at else None,
        "durationMs": duration_ms,
        "input": observed_input,
        "output": observed_output,
        "metadata": metadata,
    }


_OBSERVATION_TYPES = {
    "SPAN",
    "EVENT",
    "GENERATION",
    "AGENT",
    "TOOL",
    "CHAIN",
    "RETRIEVER",
    "EVALUATOR",
    "EMBEDDING",
    "GUARDRAIL",
}
_SPAN_TYPE_DEFAULTS = {
    "LLM": "GENERATION",
    "TOOL": "TOOL",
    "RETRIEVER": "RETRIEVER",
    "AGENT": "AGENT",
}
_LEVELS = {"DEBUG", "DEFAULT", "WARNING", "ERROR"}


def _observation_type(span: Span) -> str:
    declared = str(span.attributes.get("observationType") or "").upper()
    if declared in _OBSERVATION_TYPES:
        return declared
    return _SPAN_TYPE_DEFAULTS.get(span.span_type, "SPAN")


def _level(span: Span) -> str:
    declared = str(span.attributes.get("level") or "").upper()
    if declared in _LEVELS:
        return declared
    return "ERROR" if span.status == "ERROR" else "DEFAULT"


def _match_tool(
    span: Span,
    tool_calls: list[ToolCallRecord],
    metadata: dict[str, Any],
) -> ToolCallRecord | None:
    tool_call_id = metadata.get("toolCallId")
    if isinstance(tool_call_id, str):
        return next((call for call in tool_calls if call.tool_call_id == tool_call_id), None)
    named = [call for call in tool_calls if call.tool_name == span.name]
    if len(named) == 1:
        return named[0]
    return None


def _match_llm(span: Span, llm_calls: list[LLMCallRecord]) -> LLMCallRecord | None:
    return next((call for call in llm_calls if call.span_id == span.span_id), None)
