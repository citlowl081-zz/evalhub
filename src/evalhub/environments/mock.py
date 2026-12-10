from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any

from evalhub.domain.models import (
    ErrorClass,
    ErrorInfo,
    ToolExecutionOutcome,
)

ToolHandler = Callable[[dict[str, Any], dict[str, Any]], ToolExecutionOutcome]


class StatefulMockEnvironment:
    """Per-trial isolated state with trusted, explicitly registered tool handlers."""

    def __init__(self, handlers: dict[str, ToolHandler]) -> None:
        self._handlers = dict(handlers)
        self._initial_state: dict[str, Any] = {}
        self._state: dict[str, Any] = {}
        self._idempotent_results: dict[str, ToolExecutionOutcome] = {}
        self._initialized = False

    async def initialize(self, initialization: dict[str, Any]) -> None:
        initial = initialization.get("initialState")
        if not isinstance(initial, dict):
            raise ValueError("environment initialization requires initialState object")
        self._initial_state = deepcopy(initial)
        self._state = deepcopy(initial)
        self._idempotent_results = {}
        self._initialized = True

    async def reset(self) -> None:
        if not self._initialized:
            raise RuntimeError("environment must be initialized before reset")
        self._state = deepcopy(self._initial_state)
        self._idempotent_results = {}

    async def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> ToolExecutionOutcome:
        if not self._initialized:
            return ToolExecutionOutcome(
                status="ERROR",
                error=ErrorInfo(
                    error_class=ErrorClass.PLATFORM_INFRA,
                    code="ENV_NOT_INITIALIZED",
                    message="environment is not initialized",
                ),
            )
        idempotency_key = arguments.get("_idempotency_key")
        if isinstance(idempotency_key, str) and idempotency_key in self._idempotent_results:
            return self._idempotent_results[idempotency_key]
        handler = self._handlers.get(tool_name)
        if handler is None:
            return ToolExecutionOutcome(
                status="DENIED",
                error=ErrorInfo(
                    error_class=ErrorClass.POLICY,
                    code="TOOL_NOT_ALLOWED",
                    message=f"tool {tool_name!r} is not registered",
                ),
            )
        try:
            outcome = handler(self._state, arguments)
            if isinstance(idempotency_key, str) and outcome.status == "OK":
                self._idempotent_results[idempotency_key] = outcome
            return outcome
        except Exception as exc:  # noqa: BLE001
            return ToolExecutionOutcome(
                status="ERROR",
                error=ErrorInfo(
                    error_class=ErrorClass.TARGET_EXECUTION,
                    code="TOOL_HANDLER_ERROR",
                    message=type(exc).__name__,
                ),
            )

    async def snapshot(self) -> dict[str, Any]:
        return deepcopy(self._state)

    async def destroy(self) -> None:
        self._state = {}
        self._initial_state = {}
        self._idempotent_results = {}
        self._initialized = False

    @property
    def is_destroyed(self) -> bool:
        return (
            not self._initialized
            and not self._state
            and not self._initial_state
            and not self._idempotent_results
        )
