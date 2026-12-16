from __future__ import annotations

import json
import re
from typing import Any

from evalhub.domain.models import EvaluationResult, ExecutionResult, Span

_SENSITIVE_KEY_NAMES = {
    "authorization",
    "apikey",
    "accesstoken",
    "authtoken",
    "bearertoken",
    "clientsecret",
    "password",
    "passwd",
    "secret",
    "token",
    "credential",
    "credentials",
}
_SENSITIVE_KEY_SUFFIXES = (
    "apikey",
    "accesstoken",
    "authtoken",
    "bearertoken",
    "clientsecret",
    "password",
)
_TOKEN_USAGE_SUFFIXES = (
    "tokens",
    "tokencount",
    "tokencost",
    "tokenusage",
)


def build_agent_trace_view(
    execution: ExecutionResult,
    results: list[EvaluationResult],
) -> dict[str, Any]:
    spans = execution.trace.spans if execution.trace is not None else []
    tree = _span_tree(spans)
    return {
        "executionId": execution.id,
        "status": execution.status.value,
        "input": execution_input_payload(execution),
        "output": sanitize_value(execution.output) if execution.output is not None else None,
        "messages": [
            sanitize_value(message.model_dump(mode="json"))
            for message in execution.messages
        ],
        "retrieval": (
            sanitize_value(execution.retrieval.model_dump(mode="json"))
            if execution.retrieval is not None
            else None
        ),
        "error": (
            sanitize_value(execution.error.model_dump(mode="json"))
            if execution.error is not None
            else None
        ),
        "finishReason": (
            execution.finish_reason.value if execution.finish_reason is not None else None
        ),
        "trace": {
            "traceId": execution.trace.trace_id if execution.trace else None,
            "externalTraceId": (execution.trace.external_trace_id if execution.trace else None),
            "schema": execution.trace.trace_schema if execution.trace else None,
            "status": execution.trace.status if execution.trace else None,
            "roots": tree,
            "timeline": _timeline(spans),
            "errors": [
                sanitize_value(
                    {
                        "spanId": span.span_id,
                        "parentSpanId": span.parent_span_id,
                        "name": span.name,
                        "spanType": span.span_type,
                    }
                )
                for span in spans
                if span.status == "ERROR"
            ],
        },
        "agentSteps": [
            sanitize_value(step.model_dump(mode="json")) for step in execution.agent_steps
        ],
        "llmCalls": [
            sanitize_value(call.model_dump(mode="json")) for call in execution.llm_calls
        ],
        "toolCalls": [
            sanitize_value(call.model_dump(mode="json")) for call in execution.tool_calls
        ],
        "handoffs": [
            sanitize_value(handoff.model_dump(mode="json"))
            for handoff in execution.handoffs
        ],
        "usage": execution.observed_usage.model_dump(mode="json"),
        "environment": {
            "initial": (
                sanitize_value(
                    execution.initial_environment_snapshot.model_dump(mode="json")
                )
                if execution.initial_environment_snapshot is not None
                else None
            ),
            "terminal": (
                sanitize_value(
                    execution.environment_snapshot.model_dump(mode="json")
                )
                if execution.environment_snapshot is not None
                else None
            ),
            "diff": sanitize_value(execution.environment_state_diff),
        },
        "scores": [_score_view(result) for result in results],
        "collection": {
            "toolCalls": execution.tool_calls_collected,
            "trace": execution.trace_collected,
            "environmentSnapshot": execution.environment_snapshot_collected,
        },
    }


def execution_input_payload(execution: ExecutionResult) -> dict[str, Any] | None:
    payload = execution.target_input.model_dump(mode="json", exclude_defaults=True)
    if not payload:
        return None
    return sanitize_value(payload)


def _span_tree(spans: list[Span]) -> list[dict[str, Any]]:
    nodes = {
        span.span_id: {
            **sanitize_value(span.model_dump(mode="json")),
            "children": [],
        }
        for span in spans
    }
    roots = []
    for span in sorted(spans, key=lambda item: item.started_at):
        node = nodes[span.span_id]
        if span.parent_span_id and span.parent_span_id in nodes:
            nodes[span.parent_span_id]["children"].append(node)
        else:
            roots.append(node)
    return roots


def _timeline(spans: list[Span]) -> list[dict[str, Any]]:
    timeline = []
    for span in sorted(spans, key=lambda item: item.started_at):
        duration_ms = (
            max(0.0, (span.ended_at - span.started_at).total_seconds() * 1000)
            if span.ended_at is not None
            else None
        )
        timeline.append(
            {
                "spanId": span.span_id,
                "parentSpanId": span.parent_span_id,
                "spanType": span.span_type,
                "name": span.name,
                "status": span.status,
                "startedAt": span.started_at.isoformat(),
                "endedAt": span.ended_at.isoformat() if span.ended_at else None,
                "durationMs": duration_ms,
                "parallelGroup": span.parallel_group,
                "attributes": sanitize_value(span.attributes),
            }
        )
    return timeline


def _score_view(result: EvaluationResult) -> dict[str, Any]:
    evidence = sanitize_value(result.score.evidence)
    return {
        "metricKey": result.score.metric_key,
        "status": result.status.value,
        "value": result.score.value.model_dump(mode="json"),
        "threshold": result.score.threshold,
        "reason": result.score.reason,
        "evidence": evidence,
        "relatedSpanIds": list(evidence.get("spanIds", [])),
        "relatedToolCallIds": list(evidence.get("toolCallIds", [])),
    }


def sanitize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: (
                "<redacted>"
                if _is_sensitive_key(key)
                else sanitize_value(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                return value
            return json.dumps(
                sanitize_value(parsed),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
    return value


def _is_sensitive_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", key.casefold())
    if normalized.endswith("ref") or normalized.endswith(_TOKEN_USAGE_SUFFIXES):
        return False
    return (
        normalized in _SENSITIVE_KEY_NAMES
        or normalized.startswith("authorization")
        or normalized.endswith(_SENSITIVE_KEY_SUFFIXES)
    )
