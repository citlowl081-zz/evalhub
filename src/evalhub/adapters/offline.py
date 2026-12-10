from __future__ import annotations

from typing import Any

from evalhub.domain.models import TargetObservation, content_hash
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
