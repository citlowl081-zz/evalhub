from __future__ import annotations

from typing import Any

from evalhub.domain.models import (
    ExecutionResult,
    TargetObservation,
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
