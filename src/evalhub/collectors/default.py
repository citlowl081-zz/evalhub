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
            retrieval=observation.retrieval,
            tool_calls=observation.tool_calls,
            environment_snapshot=observation.environment_snapshot,
            trace=observation.trace,
            usage=observation.usage,
            error=observation.error,
            counts_as_task_failure=observation.counts_as_task_failure,
        )
