from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from evalhub.domain.models import TargetInput, TargetObservation
from evalhub.protocols.core import (
    TargetExecutionRequest,
    TargetRuntime,
)

PythonTarget = Callable[
    [TargetInput, TargetRuntime],
    TargetObservation | Awaitable[TargetObservation],
]


class PythonFunctionAdapter:
    name = "python-function"

    def __init__(self, function: PythonTarget) -> None:
        self.function = function

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        del config
        return []

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        result = self.function(request.target_input, runtime)
        if inspect.isawaitable(result):
            result = await result
        if not isinstance(result, TargetObservation):
            raise TypeError("Python target must return TargetObservation")
        return result
