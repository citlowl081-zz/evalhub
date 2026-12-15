from __future__ import annotations

import re
from typing import Any

from evalhub.domain.models import (
    ExecutionResult,
    ExecutionStatus,
    RetrievalObservation,
    Span,
    TargetObservation,
    Trace,
    content_hash,
)
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


class OfflineResultAdapter:
    name = "offline-result"

    def __init__(self, observations: dict[str, TargetObservation]) -> None:
        self.observations = dict(observations)

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        del config
        return []

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        del runtime
        key = content_hash(request.target_input.model_dump(mode="json"))
        try:
            return self.observations[key]
        except KeyError as exc:
            raise KeyError(f"offline observation not found for target input hash {key}") from exc


class OfflineExecutionAdapter:
    name = "offline-execution"

    def __init__(self, executions: dict[str, ExecutionResult]) -> None:
        self.executions = dict(executions)

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        del config
        return []

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        del runtime
        key = content_hash(request.target_input.model_dump(mode="json"))
        try:
            execution = self.executions[key]
        except KeyError as exc:
            raise KeyError(f"offline execution not found for target input hash {key}") from exc
        return TargetObservation(
            status=execution.status,
            output=execution.output,
            messages=execution.messages,
            retrieval=execution.retrieval,
            tool_calls=execution.tool_calls,
            llm_calls=execution.llm_calls,
            agent_steps=execution.agent_steps,
            handoffs=execution.handoffs,
            initial_environment_snapshot=execution.initial_environment_snapshot,
            environment_snapshot=execution.environment_snapshot,
            environment_state_diff=execution.environment_state_diff,
            trace=execution.trace,
            usage=execution.usage,
            error=execution.error,
            counts_as_task_failure=execution.counts_as_task_failure,
            finish_reason=execution.finish_reason,
            execution_duration_ms=execution.execution_duration_ms,
            tool_calls_collected=execution.tool_calls_collected,
            trace_collected=execution.trace_collected,
            environment_snapshot_collected=execution.environment_snapshot_collected,
        )


RETRIEVAL_REPLAY = "retrieval-replay"


def retrieval_replay(config: dict[str, Any]) -> OfflineResultAdapter:
    """Only replay ranked observations, never a supplied score or generated answer."""

    rows = config.get("observations")
    if not isinstance(rows, dict) or not 1 <= len(rows) <= 30:
        raise ValueError("Expected 1–30 retrieval captures")
    observations = {}
    for key, row in rows.items():
        if not re.fullmatch("[0-9a-f]{64}", key) or not isinstance(row, dict) or "items" not in row:
            raise ValueError("Missing input hash or ranked items")
        retrieval = RetrievalObservation(items=row["items"], top_k=3)
        if len(retrieval.items) > 5 or any(
            not i.chunk_id or not i.document_id or not i.document_version or i.rank != n
            for n, i in enumerate(retrieval.items, 1)
        ):
            raise ValueError("Invalid ranked items")
        retrieval.items = retrieval.items[:3]
        if (
            not row.get("sourceTraceId")
            or not isinstance(row.get("spans"), list)
            or len(row["spans"]) != 1
        ):
            raise ValueError("Expected a single retrieval span with source trace ID")
        span = Span.model_validate(row["spans"][0])
        if (
            span.span_type != "RETRIEVER"
            or span.parent_span_id
            or not span.ended_at
            or "started_at" not in span.model_fields_set
            or span.status != "OK"
        ):
            raise ValueError("Expected a completed retrieval span")
        # Source span IDs are globally unique primary keys; allocate new IDs on replay.
        trace = Trace(
            spans=[Span(**span.model_dump(by_alias=False, exclude={"span_id"}))],
            external_trace_id=row["sourceTraceId"],
        )
        observations[key] = TargetObservation(
            status=ExecutionStatus.SUCCEEDED, retrieval=retrieval, trace=trace, trace_collected=True
        )
    return OfflineResultAdapter(observations)
