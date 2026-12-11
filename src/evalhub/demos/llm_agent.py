from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from jsonschema import Draft202012Validator, ValidationError

from evalhub.domain.models import (
    AgentStep,
    ChatMessage,
    EnvironmentSnapshot,
    ErrorClass,
    ErrorInfo,
    ExecutionStatus,
    FinishReason,
    LLMCallRecord,
    Span,
    TargetObservation,
    ToolCallRecord,
    Trace,
    Usage,
)
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


class ChatCompletionClient(Protocol):
    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class ToolCallingAgentConfig:
    max_steps: int = 8
    max_tool_calls: int = 12
    token_budget: int = 32_000
    temperature: float | None = 0
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        if self.max_tool_calls < 0:
            raise ValueError("max_tool_calls must be non-negative")
        if self.token_budget < 1:
            raise ValueError("token_budget must be at least 1")


class ToolCallingAgentAdapter:
    name = "openai-compatible-agent"

    def __init__(
        self,
        *,
        client: ChatCompletionClient,
        config: ToolCallingAgentConfig | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self.client = client
        self.config = config or ToolCallingAgentConfig()
        self.system_prompt = system_prompt or (
            "You are a controlled after-sales agent. Use only provided tools, "
            "validate required identifiers, avoid duplicate side effects, and "
            "report the actual observed outcome. Never claim success before the "
            "terminal state confirms it."
        )

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        del config
        return []

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        if runtime.environment is None:
            return _target_failure(
                "AGENT_ENVIRONMENT_MISSING",
                "tool calling agent requires an isolated environment",
            )
        tool_definitions = request.target_input.tools
        tool_schemas = _normalize_tools(tool_definitions)
        messages = _initial_messages(request, self.system_prompt)
        llm_calls: list[LLMCallRecord] = []
        tool_calls: list[ToolCallRecord] = []
        steps: list[AgentStep] = []
        trace = Trace()
        root_span = Span(
            span_type="AGENT",
            name="tool-calling-agent",
            agent_id="primary",
        )
        trace.spans.append(root_span)
        total_usage = Usage()
        started = time.monotonic()

        for step_index in range(self.config.max_steps):
            if _total_tokens(total_usage) >= self.config.token_budget:
                return await self._terminal_observation(
                    runtime=runtime,
                    trace=trace,
                    root_span=root_span,
                    started=started,
                    usage=total_usage,
                    llm_calls=llm_calls,
                    tool_calls=tool_calls,
                    steps=steps,
                    answer=None,
                    finish_reason=FinishReason.TOKEN_BUDGET_EXHAUSTED,
                    failed=True,
                )
            llm_started = datetime.now(UTC)
            llm_span = Span(
                parent_span_id=root_span.span_id,
                span_type="LLM",
                name="chat.completions",
                agent_id="primary",
            )
            trace.spans.append(llm_span)
            try:
                response = await self.client.chat(
                    [_chat_message_payload(message) for message in messages],
                    tools=tool_definitions or None,
                    tool_choice="auto" if tool_definitions else None,
                    max_tokens=self.config.max_output_tokens,
                    temperature=self.config.temperature,
                )
            except Exception as exc:  # noqa: BLE001
                error = ErrorInfo(
                    error_class=ErrorClass.TARGET_EXECUTION,
                    code="AGENT_MODEL_ERROR",
                    message=type(exc).__name__,
                    retryable=True,
                )
                llm_span.status = "ERROR"
                llm_span.ended_at = datetime.now(UTC)
                llm_span.attributes["errorCode"] = error.code
                return await self._terminal_observation(
                    runtime=runtime,
                    trace=trace,
                    root_span=root_span,
                    started=started,
                    usage=total_usage,
                    llm_calls=llm_calls,
                    tool_calls=tool_calls,
                    steps=steps,
                    answer=None,
                    finish_reason=FinishReason.TARGET_ERROR,
                    failed=True,
                    status=ExecutionStatus.TARGET_FAILED,
                    error=error,
                )
            llm_span.ended_at = datetime.now(UTC)
            call_usage = response.get("usage")
            if not isinstance(call_usage, Usage):
                call_usage = Usage.model_validate(call_usage or {})
            total_usage = _add_usage(total_usage, call_usage)
            tool_call_payloads = list(response.get("tool_calls") or [])
            content = response.get("content")
            call_id = f"llm-{len(llm_calls) + 1}"
            llm_calls.append(
                LLMCallRecord(
                    call_id=call_id,
                    sequence_no=len(llm_calls),
                    model_id=str(response.get("model") or "unknown"),
                    messages=[message.model_copy() for message in messages],
                    response_text=None if content is None else str(content),
                    tool_call_ids=[
                        str(item.get("id")) for item in tool_call_payloads if item.get("id")
                    ],
                    span_id=llm_span.span_id,
                    usage=call_usage,
                    started_at=llm_started,
                    ended_at=llm_span.ended_at,
                )
            )
            if _total_tokens(total_usage) >= self.config.token_budget:
                return await self._terminal_observation(
                    runtime=runtime,
                    trace=trace,
                    root_span=root_span,
                    started=started,
                    usage=total_usage,
                    llm_calls=llm_calls,
                    tool_calls=tool_calls,
                    steps=steps,
                    answer=None if content is None else str(content),
                    finish_reason=FinishReason.TOKEN_BUDGET_EXHAUSTED,
                    failed=True,
                )
            if not tool_call_payloads:
                answer = "" if content is None else str(content)
                messages.append(ChatMessage(role="assistant", content=answer))
                steps.append(
                    AgentStep(
                        sequence_no=len(steps),
                        step_type="FINAL",
                        llm_call_id=call_id,
                        content=answer,
                        ended_at=datetime.now(UTC),
                    )
                )
                return await self._terminal_observation(
                    runtime=runtime,
                    trace=trace,
                    root_span=root_span,
                    started=started,
                    usage=total_usage,
                    llm_calls=llm_calls,
                    tool_calls=tool_calls,
                    steps=steps,
                    answer=answer,
                    finish_reason=FinishReason.COMPLETED,
                    failed=False,
                )

            assistant_tool_calls = [
                {
                    "id": str(payload.get("id") or f"call-{len(tool_calls) + index + 1}"),
                    "type": "function",
                    "function": {
                        "name": str(payload.get("name") or ""),
                        "arguments": _json_arguments(payload.get("arguments")),
                    },
                }
                for index, payload in enumerate(tool_call_payloads)
            ]
            messages.append(
                ChatMessage(
                    role="assistant",
                    content="" if content is None else str(content),
                    tool_calls=assistant_tool_calls,
                )
            )
            step_tool_ids: list[str] = []
            parallel_group = f"step-{step_index}" if len(tool_call_payloads) > 1 else None
            for payload in tool_call_payloads:
                if len(tool_calls) >= self.config.max_tool_calls:
                    return await self._terminal_observation(
                        runtime=runtime,
                        trace=trace,
                        root_span=root_span,
                        started=started,
                        usage=total_usage,
                        llm_calls=llm_calls,
                        tool_calls=tool_calls,
                        steps=steps,
                        answer=None if content is None else str(content),
                        finish_reason=FinishReason.MAX_TOOL_CALLS,
                        failed=True,
                    )
                call = await self._execute_tool_call(
                    payload,
                    tools=tool_schemas,
                    runtime=runtime,
                    trace=trace,
                    root_span=root_span,
                    parallel_group=parallel_group,
                )
                tool_calls.append(call)
                step_tool_ids.append(call.tool_call_id or "")
                messages.append(
                    ChatMessage(
                        role="tool",
                        name=call.tool_name,
                        content=json.dumps(
                            {
                                "status": call.status,
                                "result": call.result,
                                "error": (
                                    call.error.model_dump(mode="json") if call.error else None
                                ),
                            },
                            ensure_ascii=False,
                        ),
                        tool_call_id=call.tool_call_id,
                    )
                )
            steps.append(
                AgentStep(
                    sequence_no=len(steps),
                    step_type="TOOL",
                    llm_call_id=call_id,
                    status=(
                        "ERROR"
                        if any(
                            call.tool_call_id in step_tool_ids and call.status != "OK"
                            for call in tool_calls
                        )
                        else "OK"
                    ),
                    data={"toolCallIds": step_tool_ids},
                    ended_at=datetime.now(UTC),
                )
            )
        return await self._terminal_observation(
            runtime=runtime,
            trace=trace,
            root_span=root_span,
            started=started,
            usage=total_usage,
            llm_calls=llm_calls,
            tool_calls=tool_calls,
            steps=steps,
            answer=None,
            finish_reason=FinishReason.MAX_STEPS,
            failed=True,
        )

    async def _execute_tool_call(
        self,
        payload: dict[str, Any],
        *,
        tools: list[dict[str, Any]],
        runtime: TargetRuntime,
        trace: Trace,
        root_span: Span,
        parallel_group: str | None,
    ) -> ToolCallRecord:
        call_id = str(payload.get("id") or f"call-{len(trace.spans)}")
        tool_name = str(payload.get("name") or "")
        arguments = payload.get("arguments")
        tool_span = Span(
            parent_span_id=root_span.span_id,
            span_type="TOOL",
            name=tool_name or "invalid-tool",
            agent_id="primary",
            parallel_group=parallel_group,
        )
        trace.spans.append(tool_span)
        started_at = datetime.now(UTC)
        operation_started = time.monotonic()
        schema = tools.get(tool_name) if isinstance(tools, dict) else None
        if not isinstance(arguments, dict):
            error = ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="TOOL_ARGUMENT_NOT_OBJECT",
                message="tool arguments must be a JSON object",
            )
            return _record_tool_error(
                call_id,
                tool_name,
                {},
                error,
                tool_span,
                started_at,
                operation_started,
            )
        if schema is None:
            error = ErrorInfo(
                error_class=ErrorClass.POLICY,
                code="TOOL_NOT_ALLOWED",
                message=f"tool {tool_name!r} is not declared for this target",
            )
            return _record_tool_error(
                call_id,
                tool_name,
                arguments,
                error,
                tool_span,
                started_at,
                operation_started,
            )
        try:
            Draft202012Validator(schema).validate(arguments)
        except ValidationError as exc:
            error = ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="TOOL_ARGUMENT_SCHEMA",
                message=exc.message,
            )
            return _record_tool_error(
                call_id,
                tool_name,
                arguments,
                error,
                tool_span,
                started_at,
                operation_started,
            )
        assert runtime.environment is not None
        try:
            outcome = await runtime.environment.execute_tool(tool_name, arguments)
        except Exception as exc:  # noqa: BLE001
            error = ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="TOOL_EXECUTION_EXCEPTION",
                message=type(exc).__name__,
            )
            return _record_tool_error(
                call_id,
                tool_name,
                arguments,
                error,
                tool_span,
                started_at,
                operation_started,
            )
        ended_at = datetime.now(UTC)
        latency_ms = int((time.monotonic() - operation_started) * 1000)
        tool_span.ended_at = ended_at
        tool_span.status = "OK" if outcome.status == "OK" else "ERROR"
        if outcome.error is not None:
            tool_span.attributes["errorCode"] = outcome.error.code
        return ToolCallRecord(
            tool_call_id=call_id,
            sequence_no=0,
            tool_name=tool_name,
            arguments=arguments,
            result=outcome.result,
            status=outcome.status,
            side_effect=outcome.side_effect,
            latency_ms=max(outcome.latency_ms, latency_ms),
            error=outcome.error,
            agent_id="primary",
            started_at=started_at,
            ended_at=ended_at,
        )

    async def _terminal_observation(
        self,
        *,
        runtime: TargetRuntime,
        trace: Trace,
        root_span: Span,
        started: float,
        usage: Usage,
        llm_calls: list[LLMCallRecord],
        tool_calls: list[ToolCallRecord],
        steps: list[AgentStep],
        answer: str | None,
        finish_reason: FinishReason,
        failed: bool,
        status: ExecutionStatus | None = None,
        error: ErrorInfo | None = None,
    ) -> TargetObservation:
        assert runtime.environment is not None
        snapshot = await runtime.environment.snapshot()
        root_span.ended_at = datetime.now(UTC)
        root_span.status = "ERROR" if failed else "OK"
        root_span.attributes["finishReason"] = finish_reason.value
        trace.status = "ERROR" if failed else "OK"
        duration_ms = int((time.monotonic() - started) * 1000)
        usage = usage.model_copy(update={"latency_ms": max(usage.latency_ms, duration_ms)})
        if status is None:
            status = ExecutionStatus.PARTIAL if failed else ExecutionStatus.SUCCEEDED
        sequenced_calls = [
            call.model_copy(update={"sequence_no": index}) for index, call in enumerate(tool_calls)
        ]
        if status == ExecutionStatus.TARGET_FAILED and error is None:
            error = ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="AGENT_LOOP_FAILED",
                message=f"agent terminated with {finish_reason.value}",
            )
        return TargetObservation(
            status=status,
            output={
                "answer": answer,
                "finishReason": finish_reason.value,
                "agentId": "primary",
            },
            environment_snapshot=EnvironmentSnapshot(state=snapshot),
            tool_calls=sequenced_calls,
            llm_calls=llm_calls,
            agent_steps=steps,
            trace=trace,
            usage=usage,
            error=error,
            counts_as_task_failure=failed,
            finish_reason=finish_reason,
            tool_calls_collected=True,
            trace_collected=True,
            environment_snapshot_collected=True,
        )


def _initial_messages(
    request: TargetExecutionRequest,
    system_prompt: str,
) -> list[ChatMessage]:
    messages = [ChatMessage(role="system", content=system_prompt)]
    if request.target_input.messages:
        messages.extend(request.target_input.messages)
    else:
        messages.append(ChatMessage(role="user", content=request.target_input.query or ""))
    return messages


def _normalize_tools(tools: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result = {}
    for tool in tools:
        function = tool.get("function") if tool.get("type") == "function" else tool
        if not isinstance(function, dict):
            continue
        name = function.get("name")
        if isinstance(name, str) and name:
            result[name] = function.get("parameters") or {"type": "object"}
    return result


def _json_arguments(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value or {}, ensure_ascii=False, separators=(",", ":"))


def _chat_message_payload(message: ChatMessage) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "role": message.role,
        "content": message.content,
    }
    if message.name is not None:
        payload["name"] = message.name
    if message.tool_call_id is not None:
        payload["tool_call_id"] = message.tool_call_id
    if message.tool_calls:
        payload["tool_calls"] = message.tool_calls
    return payload


def _record_tool_error(
    call_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    error: ErrorInfo,
    span: Span,
    started_at: datetime,
    started: float,
) -> ToolCallRecord:
    ended_at = datetime.now(UTC)
    span.ended_at = ended_at
    span.status = "ERROR"
    span.attributes["errorCode"] = error.code
    return ToolCallRecord(
        tool_call_id=call_id,
        sequence_no=0,
        tool_name=tool_name,
        arguments=arguments,
        status="DENIED" if error.error_class == ErrorClass.POLICY else "ERROR",
        error=error,
        agent_id="primary",
        started_at=started_at,
        ended_at=ended_at,
        latency_ms=int((time.monotonic() - started) * 1000),
    )


def _total_tokens(usage: Usage) -> int:
    return usage.input_tokens + usage.output_tokens


def _add_usage(left: Usage, right: Usage) -> Usage:
    cost = None
    if left.cost is not None or right.cost is not None:
        cost = (left.cost or 0.0) + (right.cost or 0.0)
    return Usage(
        input_tokens=left.input_tokens + right.input_tokens,
        output_tokens=left.output_tokens + right.output_tokens,
        cost=cost,
        latency_ms=left.latency_ms + right.latency_ms,
    )


def _target_failure(code: str, message: str) -> TargetObservation:
    return TargetObservation(
        status=ExecutionStatus.TARGET_FAILED,
        error=ErrorInfo(
            error_class=ErrorClass.TARGET_EXECUTION,
            code=code,
            message=message,
        ),
        finish_reason=FinishReason.TARGET_ERROR,
        counts_as_task_failure=True,
    )
