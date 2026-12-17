from __future__ import annotations

from typing import Any

import pytest

from evalhub.demos.llm_agent import (
    ToolCallingAgentAdapter,
    ToolCallingAgentConfig,
)
from evalhub.domain.models import (
    FinishReason,
    TargetInput,
    TargetVersion,
    ToolExecutionOutcome,
    Usage,
)
from evalhub.environments.mock import StatefulMockEnvironment
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


class ScriptedChatClient:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.calls: list[list[dict[str, Any]]] = []

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        del tools, tool_choice, max_tokens, temperature
        self.calls.append([dict(message) for message in messages])
        return self.responses.pop(0)


def _tool_schemas() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "cancel",
                "description": "Cancel an order",
                "parameters": {
                    "type": "object",
                    "required": ["order_id"],
                    "properties": {"order_id": {"type": "string"}},
                    "additionalProperties": False,
                },
            },
        }
    ]


def _environment() -> StatefulMockEnvironment:
    def cancel(state, arguments):
        if arguments["order_id"] != "1":
            return ToolExecutionOutcome(
                status="ERROR",
                result={"error": "ORDER_NOT_FOUND"},
            )
        state["status"] = "cancelled"
        return ToolExecutionOutcome(
            result={"status": "cancelled"},
            status="OK",
            side_effect="WRITE",
        )

    return StatefulMockEnvironment({"cancel": cancel})


async def _execute(
    client: ScriptedChatClient,
    *,
    config: ToolCallingAgentConfig | None = None,
) -> Any:
    environment = _environment()
    await environment.initialize({"initialState": {"status": "active"}})
    adapter = ToolCallingAgentAdapter(
        client=client,
        config=config or ToolCallingAgentConfig(),
    )
    request = TargetExecutionRequest(
        run_id="run-1",
        trial_id="trial-1",
        attempt_id="attempt-1",
        target_version=TargetVersion(
            version=1,
            adapter_name="openai-compatible-agent",
            adapter_config={},
        ),
        target_input=TargetInput(
            query="取消订单 1",
            messages=[{"role": "user", "content": "取消订单 1"}],
            tools=_tool_schemas(),
        ),
    )
    return await adapter.execute(
        request,
        TargetRuntime(environment=environment, seed=7),
    )


@pytest.mark.asyncio
async def test_tool_calling_agent_runs_dynamic_multi_call_loop() -> None:
    client = ScriptedChatClient(
        [
            {
                "content": None,
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": "cancel",
                                "arguments": '{"order_id":"1"}',
                            },
                        }
                    ],
                },
                "tool_calls": [
                    {
                        "id": "call-1",
                        "name": "cancel",
                        "arguments": {"order_id": "1"},
                    }
                ],
                "usage": Usage(input_tokens=10, output_tokens=4, latency_ms=20),
            },
            {
                "content": "订单已取消",
                "message": {
                    "role": "assistant",
                    "content": "订单已取消",
                },
                "tool_calls": [],
                "usage": Usage(input_tokens=12, output_tokens=5, latency_ms=15),
            },
        ]
    )

    observation = await _execute(client)

    assert observation.status.value == "SUCCEEDED"
    assert observation.finish_reason == FinishReason.COMPLETED
    assert observation.output["answer"] == "订单已取消"
    assert [call.tool_name for call in observation.tool_calls] == ["cancel"]
    assert observation.tool_calls[0].tool_call_id == "call-1"
    assert observation.tool_calls[0].result == {"status": "cancelled"}
    assert len(observation.llm_calls) == 2
    assert len(observation.agent_steps) == 2
    assert observation.trace is not None
    assert all(step.sequence_no < 10 for step in observation.agent_steps)
    assert client.calls[1][-1]["role"] == "tool"
    assert client.calls[1][-1]["tool_call_id"] == "call-1"
    assert observation.usage.input_tokens == 22
    assert observation.usage.output_tokens == 9


@pytest.mark.asyncio
async def test_invalid_tool_arguments_are_rejected_before_environment_side_effect() -> None:
    client = ScriptedChatClient(
        [
            {
                "content": None,
                "message": {"role": "assistant", "content": None},
                "tool_calls": [
                    {
                        "id": "bad-call",
                        "name": "cancel",
                        "arguments": {"order_id": 1},
                    }
                ],
                "usage": Usage(input_tokens=5, output_tokens=2),
            },
            {
                "content": "参数无效，未执行取消",
                "message": {
                    "role": "assistant",
                    "content": "参数无效，未执行取消",
                },
                "tool_calls": [],
                "usage": Usage(input_tokens=6, output_tokens=3),
            },
        ]
    )

    observation = await _execute(client)

    assert observation.environment_snapshot.state == {"status": "active"}
    assert observation.tool_calls[0].status == "ERROR"
    assert observation.tool_calls[0].error.code == "TOOL_ARGUMENT_SCHEMA"


@pytest.mark.asyncio
async def test_agent_stops_at_configured_tool_call_limit() -> None:
    client = ScriptedChatClient(
        [
            {
                "content": None,
                "message": {"role": "assistant", "content": None},
                "tool_calls": [
                    {
                        "id": f"call-{index}",
                        "name": "cancel",
                        "arguments": {"order_id": "1"},
                    }
                    for index in range(2)
                ],
                "usage": Usage(input_tokens=5, output_tokens=2),
            }
        ]
    )

    observation = await _execute(
        client,
        config=ToolCallingAgentConfig(max_tool_calls=1),
    )

    assert observation.finish_reason == FinishReason.MAX_TOOL_CALLS
    assert observation.counts_as_task_failure is True
    assert len(observation.tool_calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ({}, {}, (None, None)),
        ({"input_tokens": 0}, {}, (0, None)),
        ({"output_tokens": 3}, {"input_tokens": 4}, (4, 3)),
        ({"output_tokens": 3}, {"output_tokens": 2}, (None, 5)),
    ],
)
async def test_agent_sums_only_observed_tokens(first, second, expected) -> None:
    call = {"id": "call-1", "name": "cancel", "arguments": {"order_id": "1"}}
    client = ScriptedChatClient([
        {"content": None, "tool_calls": [call], "usage": first},
        {"content": "done", "tool_calls": [], "usage": second},
    ])
    observation = await _execute(client)
    assert len(observation.llm_calls) == 2
    assert observation.usage.latency_ms is not None
    assert (observation.usage.input_tokens, observation.usage.output_tokens) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("tokens", [{"input_tokens": 8, "output_tokens": 5}, {"output_tokens": 10}])
async def test_agent_stops_when_token_budget_is_exhausted(tokens) -> None:
    client = ScriptedChatClient(
        [
            {
                "content": None,
                "message": {"role": "assistant", "content": None},
                "tool_calls": [
                    {
                        "id": "call-1",
                        "name": "cancel",
                        "arguments": {"order_id": "1"},
                    }
                ],
                "usage": Usage(**tokens),
            }
        ]
    )

    observation = await _execute(
        client,
        config=ToolCallingAgentConfig(token_budget=10),
    )

    assert observation.finish_reason == FinishReason.TOKEN_BUDGET_EXHAUSTED
    assert observation.counts_as_task_failure is True
    assert observation.output["answer"] is None
