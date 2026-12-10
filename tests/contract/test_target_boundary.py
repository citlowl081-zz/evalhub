from __future__ import annotations

import json

import httpx
import pytest

from evalhub.adapters.http import ConfigurableHTTPAdapter, EndpointPolicy
from evalhub.domain.models import (
    EvaluationContext,
    RagExpected,
    TargetInput,
    TargetVersion,
    TestCase,
)
from evalhub.judges.openai_compatible import EnvironmentSecretResolver
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


@pytest.mark.asyncio
async def test_http_adapter_receives_no_hidden_gold_fields() -> None:
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={"data": {"answer": "ok"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = ConfigurableHTTPAdapter(
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"localhost"}),
            allow_private_networks=True,
        ),
        secret_resolver=EnvironmentSecretResolver({"secret://target": "target-token"}),
        client=client,
    )
    case = TestCase(
        case_key="hidden",
        case_type="RAG",
        target_input=TargetInput(query="question"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(answer="gold answer", answer_claims=["gold claim"])
        ),
    )
    request = TargetExecutionRequest(
        run_id="run",
        trial_id="trial",
        attempt_id="attempt",
        target_version=TargetVersion(
            version=1,
            adapter_name=adapter.name,
            adapter_config={
                "endpoint": "http://localhost/query",
                "allow_private_networks": True,
                "secret_ref": "secret://target",
                "request_mapping": {"query": "query", "messages": "messages"},
                "response_mapping": {"answer": "data.answer"},
            },
        ),
        target_input=case.target_input,
    )

    observation = await adapter.execute(request, TargetRuntime(timeout_seconds=5))

    assert observation.output == {"answer": "ok"}
    assert captured == [{"query": "question", "messages": []}]
    assert "expected" not in captured[0]
    assert "gold" not in json.dumps(captured[0]).casefold()
    await client.aclose()


@pytest.mark.asyncio
async def test_http_adapter_blocks_private_endpoint_by_default() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = ConfigurableHTTPAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"})),
        secret_resolver=EnvironmentSecretResolver({}),
        client=client,
    )
    request = TargetExecutionRequest(
        run_id="run",
        trial_id="trial",
        attempt_id="attempt",
        target_version=TargetVersion(
            version=1,
            adapter_name=adapter.name,
            adapter_config={"endpoint": "http://127.0.0.1/query"},
        ),
        target_input=TargetInput(query="hello"),
    )

    observation = await adapter.execute(request, TargetRuntime(timeout_seconds=5))

    assert observation.status.value == "TARGET_FAILED"
    assert observation.error.code == "HTTP_ENDPOINT_BLOCKED"
    assert called is False
    await client.aclose()


@pytest.mark.asyncio
async def test_http_adapter_rejects_redirects() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                302,
                headers={"location": "http://169.254.169.254/latest/meta-data"},
            )
        ),
        follow_redirects=False,
    )
    adapter = ConfigurableHTTPAdapter(
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"localhost"}),
            allow_private_networks=True,
        ),
        secret_resolver=EnvironmentSecretResolver({}),
        client=client,
    )
    request = TargetExecutionRequest(
        run_id="run",
        trial_id="trial",
        attempt_id="attempt",
        target_version=TargetVersion(
            version=1,
            adapter_name=adapter.name,
            adapter_config={
                "endpoint": "http://localhost/query",
                "allow_private_networks": True,
            },
        ),
        target_input=TargetInput(query="hello"),
    )

    observation = await adapter.execute(request, TargetRuntime(timeout_seconds=5))

    assert observation.status.value == "TARGET_FAILED"
    assert observation.error.code == "HTTP_REDIRECT_BLOCKED"
    await client.aclose()


@pytest.mark.asyncio
async def test_http_adapter_rejects_oversized_response() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"data": "0123456789"})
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
    request = TargetExecutionRequest(
        run_id="run",
        trial_id="trial",
        attempt_id="attempt",
        target_version=TargetVersion(
            version=1,
            adapter_name=adapter.name,
            adapter_config={
                "endpoint": "http://localhost/query",
                "allow_private_networks": True,
                "max_response_bytes": 5,
            },
        ),
        target_input=TargetInput(query="hello"),
    )

    observation = await adapter.execute(request, TargetRuntime(timeout_seconds=5))

    assert observation.status.value == "TARGET_FAILED"
    assert observation.error.code == "HTTP_RESPONSE_TOO_LARGE"
    await client.aclose()
