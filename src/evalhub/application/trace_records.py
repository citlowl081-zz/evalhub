from __future__ import annotations

import json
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
        counts[span.span_type] = counts.get(span.span_type, 0) + 1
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
    }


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
        "name": span.name,
        "status": span.status,
        "startedAt": span.started_at.isoformat(),
        "endedAt": span.ended_at.isoformat() if span.ended_at else None,
        "durationMs": duration_ms,
        "input": observed_input,
        "output": observed_output,
        "metadata": metadata,
    }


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
