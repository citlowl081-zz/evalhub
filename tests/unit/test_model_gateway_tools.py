from __future__ import annotations

import json

import httpx
import pytest

from evalhub.domain.models import (
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
)
from evalhub.judges.openai_compatible import EnvironmentSecretResolver
from evalhub.models.gateway import ModelGatewayError, OpenAICompatibleGateway


def _gateway(transport: httpx.AsyncBaseTransport) -> OpenAICompatibleGateway:
    config = ModelProviderVersion(
        name="agent-target",
        purpose=ModelProviderPurpose.TARGET,
        base_url="http://127.0.0.1:19090/v1",
        model_id="agent-model",
        secret_ref="env://AGENT_KEY",
        allowed_hosts={"127.0.0.1"},
        capabilities={
            ModelProviderCapability.CHAT,
            ModelProviderCapability.USAGE,
        },
        extra_params={"allow_private_networks": True},
    )
    return OpenAICompatibleGateway(
        config,
        secret_resolver=EnvironmentSecretResolver({"env://AGENT_KEY": "test-key"}),
        global_allowed_hosts=frozenset({"127.0.0.1"}),
        allow_private_networks=True,
        client=httpx.AsyncClient(transport=transport),
    )


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, (None, None)),
        ({"usage": None}, (None, None)),
        ({"usage": {"prompt_tokens": 0}}, (0, None)),
        ({"usage": {"completion_tokens": 0}}, (None, 0)),
    ],
)
@pytest.mark.asyncio
async def test_chat_optional_usage(fields, expected) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], **fields})

    gateway = _gateway(httpx.MockTransport(handler))
    result = await gateway.chat([{"role": "user", "content": "test"}])
    usage = result["usage"]
    assert (usage.input_tokens, usage.output_tokens) == expected
    assert usage.latency_ms is not None


@pytest.mark.asyncio
async def test_chat_gateway_round_trips_tool_calling_message() -> None:
    requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "type": "function",
                                    "function": {
                                        "name": "cancel_order",
                                        "arguments": '{"order_id":"1"}',
                                    },
                                }
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 9, "completion_tokens": 3},
            },
        )

    gateway = _gateway(httpx.MockTransport(handler))
    result = await gateway.chat(
        [{"role": "user", "content": "cancel order 1"}],
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "cancel_order",
                    "parameters": {
                        "type": "object",
                        "properties": {"order_id": {"type": "string"}},
                        "required": ["order_id"],
                    },
                },
            }
        ],
        tool_choice="auto",
    )

    assert requests[0]["tools"][0]["function"]["name"] == "cancel_order"
    assert result["content"] is None
    assert result["tool_calls"] == [
        {
            "id": "call-1",
            "name": "cancel_order",
            "arguments": {"order_id": "1"},
        }
    ]
    assert result["message"]["tool_calls"][0]["id"] == "call-1"
    assert result["usage"].input_tokens == 9


@pytest.mark.asyncio
async def test_chat_gateway_rejects_non_object_tool_arguments() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "type": "function",
                                    "function": {
                                        "name": "cancel_order",
                                        "arguments": '["not-an-object"]',
                                    },
                                }
                            ],
                        }
                    }
                ],
                "usage": {},
            },
        )

    gateway = _gateway(httpx.MockTransport(handler))

    with pytest.raises(ModelGatewayError) as exc_info:
        await gateway.chat(
            [{"role": "user", "content": "cancel"}],
            tools=[
                {
                    "type": "function",
                    "function": {"name": "cancel_order", "parameters": {}},
                }
            ],
        )
    assert exc_info.value.code == "MODEL_TOOL_CALL_ARGUMENTS"


@pytest.mark.asyncio
async def test_target_connection_test_does_not_require_structured_output() -> None:
    requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "connection ok",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    gateway = _gateway(httpx.MockTransport(handler))
    result = await gateway.test_connection()

    assert result["status"] == "PASSED"
    assert "response_format" not in requests[0]
