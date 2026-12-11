from __future__ import annotations

from evalhub.domain.models import ExecutionResult, TargetInput, TargetObservation


class DefaultCollector:
    def collect(
        self,
        *,
        attempt_id: str,
        target_input: TargetInput,
        observation: TargetObservation,
    ) -> ExecutionResult:
        return ExecutionResult(
            attempt_id=attempt_id,
            status=observation.status,
            target_input=target_input,
            output=observation.output,
            messages=observation.messages,
            retrieval=observation.retrieval,
            tool_calls=observation.tool_calls,
            llm_calls=observation.llm_calls,
            agent_steps=observation.agent_steps,
            handoffs=observation.handoffs,
            initial_environment_snapshot=observation.initial_environment_snapshot,
            environment_snapshot=observation.environment_snapshot,
            environment_state_diff=observation.environment_state_diff,
            trace=observation.trace,
            usage=observation.usage,
            error=observation.error,
            counts_as_task_failure=observation.counts_as_task_failure,
            finish_reason=observation.finish_reason,
            execution_duration_ms=observation.execution_duration_ms,
            tool_calls_collected=observation.tool_calls_collected,
            trace_collected=observation.trace_collected,
            environment_snapshot_collected=observation.environment_snapshot_collected,
        )
