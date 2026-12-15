from __future__ import annotations

import httpx
import pytest

from evalhub.adapters.http import ConfigurableHTTPAdapter, EndpointPolicy, _map_response
from evalhub.adapters.offline import OfflineExecutionAdapter
from evalhub.domain.models import (
    EnvironmentSnapshot,
    ExecutionResult,
    ExecutionStatus,
    FinishReason,
    TargetInput,
    TargetVersion,
    ToolCallRecord,
    Usage,
    content_hash,
)
from evalhub.judges.openai_compatible import EnvironmentSecretResolver
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


def _request(
    *,
    adapter_name: str,
    config: dict,
    target_input: TargetInput | None = None,
) -> TargetExecutionRequest:
    value = target_input or TargetInput(query="cancel order")
    return TargetExecutionRequest(
        run_id="run",
        trial_id="trial",
        attempt_id="attempt",
        target_version=TargetVersion(
            version=1,
            adapter_name=adapter_name,
            adapter_config=config,
        ),
        target_input=value,
    )


@pytest.mark.asyncio
async def test_black_box_http_agent_does_not_fabricate_missing_trace() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"answer": "done", "latency_ms": 12},
            )
        )
    )
    adapter = ConfigurableHTTPAdapter(
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"localhost"}),
            allow_private_networks=True,
        ),
        secret_resolver=EnvironmentSecretResolver({}),
        client=client,
    )

    observation = await adapter.execute(
        _request(
            adapter_name=adapter.name,
            config={
                "endpoint": "http://localhost/agent",
                "allow_private_networks": True,
                "response_mapping": {
                    "answer": "answer",
                    "latencyMs": "latency_ms",
                },
            },
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.output == {"answer": "done"}
    assert observation.tool_calls == []
    assert observation.trace is None
    assert observation.tool_calls_collected is None
    assert observation.trace_collected is None
    assert observation.environment_snapshot is None
    await client.aclose()


@pytest.mark.parametrize(
    ("payload", "collected", "expected"),
    [
        ({}, None, (None, None, None)),
        ({"calls": None, "ms": None, "usage": None}, None, (None, None, None)),
        ({"calls": [], "ms": 0, "usage": {"inputTokens": 0}}, True, (0, None, 0)),
        ({"usage": {"outputTokens": 0, "latencyMs": 9}}, None, (None, 0, 9)),
    ],
)
def test_http_optional_observations(payload, collected, expected) -> None:
    observation = _map_response(
        payload,
        {"response_mapping": {"toolCalls": "calls", "usage": "usage", "latencyMs": "ms"}},
    )
    assert observation.error is None
    assert observation.tool_calls_collected is collected
    usage = observation.usage
    assert (usage.input_tokens, usage.output_tokens, usage.latency_ms) == expected


def test_http_preserves_multiple_calls_and_measured_zero_latency() -> None:
    payload = {
        "calls": [
            {"toolCallId": f"call-{i}", "sequenceNo": i, "toolName": "lookup", "status": "OK"}
            for i in range(2)
        ],
        "samples": [],
        "ms": 0,
        "usage": {"latencyMs": 9},
    }
    mapping = {"toolCalls": "calls", "usage": "usage", "latencyMs": "ms"}
    observation = _map_response(payload, {"response_mapping": mapping})
    assert observation.tool_calls_collected is True
    assert len(observation.tool_calls) == 2
    assert observation.usage.latency_ms == 0
    mapping["latencyMs"] = "samples.0.ms"
    assert _map_response(payload, {"response_mapping": mapping}).usage.latency_ms == 9


def test_missing_paths_are_not_collection_evidence() -> None:
    mapping = {"traceId": "id", "environmentSnapshot": "state"}
    observation = _map_response({}, {"response_mapping": mapping})
    assert observation.trace is None
    assert observation.trace_collected is None
    assert observation.environment_snapshot_collected is None


def test_http_malformed_calls_are_not_an_empty_collection() -> None:
    observation = _map_response({"calls": {}}, {"response_mapping": {"toolCalls": "calls"}})
    assert observation.error is not None
    assert observation.error.code == "HTTP_TOOL_MAPPING"


@pytest.mark.asyncio
async def test_white_box_http_agent_maps_observable_agent_evidence() -> None:
    payload = {
        "answer": "cancelled",
        "tool_calls": [
            {
                "toolCallId": "call-1",
                "sequenceNo": 0,
                "toolName": "cancel_order",
                "arguments": {"order_id": "1"},
                "result": {"status": "cancelled"},
                "status": "OK",
                "sideEffect": "WRITE",
            }
        ],
        "llm_calls": [
            {
                "callId": "llm-1",
                "sequenceNo": 0,
                "modelId": "agent-model",
                "responseText": "calling cancel_order",
                "usage": {"inputTokens": 10, "outputTokens": 3},
            }
        ],
        "steps": [
            {
                "stepId": "step-1",
                "sequenceNo": 0,
                "stepType": "TOOL",
                "toolCallId": "call-1",
            }
        ],
        "initial_state": {"status": "active"},
        "terminal_state": {"status": "cancelled"},
        "state_diff": {"status": {"before": "active", "after": "cancelled"}},
        "trace": {
            "traceId": "trace-1",
            "spans": [
                {
                    "spanId": "root",
                    "spanType": "AGENT",
                    "name": "agent",
                },
                {
                    "spanId": "tool",
                    "parentSpanId": "root",
                    "spanType": "TOOL",
                    "name": "cancel_order",
                },
            ],
        },
        "finish_reason": "COMPLETED",
    }
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    )
    adapter = ConfigurableHTTPAdapter(
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"localhost"}),
            allow_private_networks=True,
        ),
        secret_resolver=EnvironmentSecretResolver({}),
        client=client,
    )

    observation = await adapter.execute(
        _request(
            adapter_name=adapter.name,
            config={
                "endpoint": "http://localhost/agent",
                "allow_private_networks": True,
                "response_mapping": {
                    "answer": "answer",
                    "toolCalls": "tool_calls",
                    "llmCalls": "llm_calls",
                    "agentSteps": "steps",
                    "initialEnvironmentSnapshot": "initial_state",
                    "environmentSnapshot": "terminal_state",
                    "stateDiff": "state_diff",
                    "trace": "trace",
                    "finishReason": "finish_reason",
                    "latencyMs": "trace.spans.0.durationMs",
                },
            },
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.tool_calls_collected is True
    assert observation.trace_collected is True
    assert observation.environment_snapshot_collected is True
    assert observation.finish_reason == FinishReason.COMPLETED
    assert observation.tool_calls[0].tool_call_id == "call-1"
    assert observation.llm_calls[0].call_id == "llm-1"
    assert observation.agent_steps[0].tool_call_id == "call-1"
    assert observation.environment_snapshot.state["status"] == "cancelled"
    assert observation.environment_state_diff["status"]["after"] == "cancelled"
    await client.aclose()


@pytest.mark.asyncio
async def test_offline_execution_adapter_replays_result_without_target_call() -> None:
    target_input = TargetInput(query="offline")
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=target_input,
        output={"answer": "offline result"},
        usage=Usage(input_tokens=5, output_tokens=2, latency_ms=9),
        environment_snapshot=EnvironmentSnapshot(state={"status": "done"}),
        tool_calls=[
            ToolCallRecord(
                tool_call_id="call-offline",
                sequence_no=0,
                tool_name="query_order",
                arguments={"order_id": "1"},
            )
        ],
        tool_calls_collected=True,
        environment_snapshot_collected=True,
    )
    adapter = OfflineExecutionAdapter(
        {content_hash(target_input.model_dump(mode="json")): execution}
    )

    observation = await adapter.execute(
        _request(
            adapter_name=adapter.name,
            config={},
            target_input=target_input,
        ),
        TargetRuntime(),
    )

    assert observation.output == execution.output
    assert observation.tool_calls[0].tool_call_id == "call-offline"
    assert observation.environment_snapshot == execution.environment_snapshot
