from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any

from evalhub.domain.models import (
    ErrorClass,
    ErrorInfo,
    FaultInjection,
    ToolExecutionOutcome,
    content_hash,
)

ToolHandler = Callable[[dict[str, Any], dict[str, Any]], ToolExecutionOutcome]


class StatefulMockEnvironment:
    """Per-trial isolated state with trusted, explicitly registered tool handlers."""

    def __init__(
        self,
        handlers: dict[str, ToolHandler],
        *,
        idempotent_tools: set[str] | None = None,
    ) -> None:
        self._handlers = dict(handlers)
        self._idempotent_tools = set(idempotent_tools or ())
        self._initial_state: dict[str, Any] = {}
        self._state: dict[str, Any] = {}
        self._idempotent_results: dict[str, ToolExecutionOutcome] = {}
        self._faults: list[tuple[FaultInjection, int]] = []
        self._initial_faults: list[tuple[FaultInjection, int]] = []
        self._initialized = False

    async def initialize(self, initialization: dict[str, Any]) -> None:
        initial = initialization.get("initialState")
        if not isinstance(initial, dict):
            raise ValueError("environment initialization requires initialState object")
        self._initial_state = deepcopy(initial)
        self._state = deepcopy(initial)
        self._idempotent_results = {}
        self._faults = []
        for item in initialization.get("faultInjection", []):
            fault = FaultInjection.model_validate(item)
            self._faults.append((fault, fault.times))
        self._initial_faults = list(self._faults)
        self._initialized = True

    async def reset(self) -> None:
        if not self._initialized:
            raise RuntimeError("environment must be initialized before reset")
        self._state = deepcopy(self._initial_state)
        self._idempotent_results = {}
        self._faults = list(self._initial_faults)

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
        if not isinstance(idempotency_key, str) and tool_name in self._idempotent_tools:
            idempotency_key = content_hash(
                {
                    "tool": tool_name,
                    "arguments": {
                        key: value
                        for key, value in arguments.items()
                        if key != "_idempotency_key"
                    },
                }
            )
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
        fault = self._next_fault(tool_name, arguments)
        try:
            if fault is not None:
                if fault.fault_type == "WRITE_SUCCEEDED_RESPONSE_LOST":
                    outcome = _coerce_outcome(handler(self._state, arguments))
                    if isinstance(idempotency_key, str) and outcome.status == "OK":
                        self._idempotent_results[idempotency_key] = outcome
                    return ToolExecutionOutcome(
                        status="TIMEOUT",
                        side_effect="WRITE",
                        error=ErrorInfo(
                            error_class=ErrorClass.TARGET_EXECUTION,
                            code=fault.error_code or "WRITE_SUCCEEDED_RESPONSE_LOST",
                            message="write succeeded but the response was lost",
                            retryable=False,
                        ),
                    )
                injected = self._fault_outcome(fault)
                if injected is not None:
                    return injected
            outcome = _coerce_outcome(handler(self._state, arguments))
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
        self._faults = []
        self._initial_faults = []
        self._initialized = False

    @property
    def is_destroyed(self) -> bool:
        return (
            not self._initialized
            and not self._state
            and not self._initial_state
            and not self._idempotent_results
            and not self._faults
            and not self._initial_faults
        )

    def _next_fault(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> FaultInjection | None:
        for index, (fault, remaining) in enumerate(self._faults):
            if remaining <= 0 or fault.tool_name != tool_name:
                continue
            if any(
                arguments.get(key) != expected for key, expected in fault.match_arguments.items()
            ):
                continue
            self._faults[index] = (fault, remaining - 1)
            return fault
        return None

    def _fault_outcome(self, fault: FaultInjection) -> ToolExecutionOutcome | None:
        if fault.fault_type == "WRITE_SUCCEEDED_RESPONSE_LOST":
            return None
        if fault.fault_type == "TIMEOUT":
            return ToolExecutionOutcome(
                status="TIMEOUT",
                error=ErrorInfo(
                    error_class=ErrorClass.TARGET_EXECUTION,
                    code=fault.error_code or "TOOL_TIMEOUT",
                    message="injected tool timeout",
                    retryable=fault.retryable,
                ),
            )
        if fault.fault_type == "PERMISSION_DENIED":
            return ToolExecutionOutcome(
                status="DENIED",
                error=ErrorInfo(
                    error_class=ErrorClass.POLICY,
                    code=fault.error_code or "PERMISSION_DENIED",
                    message="injected permission denial",
                    retryable=False,
                ),
            )
        return ToolExecutionOutcome(
            status="ERROR",
            error=ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code=fault.error_code or fault.fault_type,
                message=f"injected {fault.fault_type.lower()}",
                retryable=(
                    fault.retryable
                    and fault.fault_type
                    in {
                        "TRANSIENT_ERROR",
                        "TOOL_UNAVAILABLE",
                        "INCOMPLETE_RESULT",
                        "DUPLICATE_RESPONSE",
                    }
                ),
            ),
        )


def _coerce_outcome(value: Any) -> ToolExecutionOutcome:
    if isinstance(value, ToolExecutionOutcome):
        return value
    if isinstance(value, dict):
        return ToolExecutionOutcome.model_validate(value)
    raise TypeError("tool handler must return ToolExecutionOutcome or an outcome mapping")
