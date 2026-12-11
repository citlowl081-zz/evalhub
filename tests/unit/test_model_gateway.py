from __future__ import annotations

import json
import os
import subprocess
import sys

import httpx
import pytest

from evalhub.domain.models import (
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
)
from evalhub.judges.openai_compatible import EnvironmentSecretResolver
from evalhub.models.gateway import ModelGatewayError, OpenAICompatibleGateway


def provider_config(
    purpose: ModelProviderPurpose,
    *,
    allowed_hosts: set[str] | None = None,
) -> ModelProviderVersion:
    return ModelProviderVersion(
        name="model",
        purpose=purpose,
        base_url="https://llm.example/v1",
        model_id="model-v1",
        secret_ref="secret://model",
        allowed_hosts=allowed_hosts or {"llm.example"},
        capabilities={
            ModelProviderCapability.CHAT,
            ModelProviderCapability.EMBEDDING,
        },
    )


def test_model_provider_hash_is_stable_across_python_hash_seeds() -> None:
    script = """
from evalhub.domain.models import (
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
)
version = ModelProviderVersion(
    id="provider-version",
    provider_id="provider",
    name="judge",
    purpose=ModelProviderPurpose.JUDGE,
    base_url="https://judge.example/v1",
    model_id="judge-v1",
    secret_ref="env://JUDGE_KEY",
    allowed_hosts={"judge.example", "llm.example"},
    capabilities={
        ModelProviderCapability.CHAT,
        ModelProviderCapability.STRUCTURED_OUTPUT,
    },
)
print(version.config_sha256)
"""
    hashes = []
    for seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        hashes.append(
            subprocess.check_output(
                [sys.executable, "-c", script],
                text=True,
                env=env,
            ).strip()
        )

    assert hashes[0] == hashes[1]


def test_embedding_request_mapping_and_usage(monkeypatch) -> None:
    monkeypatch.setattr(
        "evalhub.adapters.http.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ],
    )
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = request.read().decode()
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 0, "embedding": [1.0, 2.0, 3.0]},
                    {"index": 1, "embedding": [2.0, 3.0, 4.0]},
                ]
            },
        )

    async def run() -> None:
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = OpenAICompatibleGateway(
            provider_config(ModelProviderPurpose.EMBEDDING),
            secret_resolver=EnvironmentSecretResolver(
                {"secret://model": "test-token"}
            ),
            global_allowed_hosts=frozenset({"llm.example"}),
            client=client,
        )
        vectors = await gateway.embed(["one", "two"])
        assert vectors == [[1.0, 2.0, 3.0], [2.0, 3.0, 4.0]]
        await client.aclose()

    import asyncio

    asyncio.run(run())
    assert seen["path"] == "/v1/embeddings"
    assert '"input": ["one", "two"]'.replace(" ", "") in seen["body"].replace(
        " ", ""
    )


def test_extra_params_cannot_override_reserved_or_control_fields(monkeypatch) -> None:
    monkeypatch.setattr(
        "evalhub.adapters.http.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ],
    )
    seen: dict = {}
    config = ModelProviderVersion(
        name="model",
        purpose=ModelProviderPurpose.JUDGE,
        base_url="https://llm.example/v1",
        model_id="model-v1",
        secret_ref="secret://model",
        allowed_hosts={"llm.example"},
        capabilities={ModelProviderCapability.CHAT},
        extra_params={
            "model": "overridden",
            "allow_private_networks": True,
            "max_response_bytes": 1_000_000,
            "top_p": 0.5,
        },
    )

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.read()))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {},
            },
        )

    async def run() -> None:
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = OpenAICompatibleGateway(
            config,
            secret_resolver=EnvironmentSecretResolver(
                {"secret://model": "test-token"}
            ),
            global_allowed_hosts=frozenset({"llm.example"}),
            client=client,
        )
        await gateway.chat([{"role": "user", "content": "hello"}])
        await client.aclose()

    import asyncio

    asyncio.run(run())
    assert seen["model"] == "model-v1"
    assert seen["top_p"] == 0.5
    assert "allow_private_networks" not in seen
    assert "max_response_bytes" not in seen


def test_gateway_rejects_unallowlisted_host() -> None:
    with pytest.raises(ValueError, match="allowlist"):
        OpenAICompatibleGateway(
            provider_config(ModelProviderPurpose.JUDGE),
            secret_resolver=EnvironmentSecretResolver({}),
            global_allowed_hosts=frozenset({"other.example"}),
        )


def test_gateway_maps_http_error_without_leaking_secret(monkeypatch) -> None:
    monkeypatch.setattr(
        "evalhub.adapters.http.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ],
    )
    async def run() -> None:
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(500, json={"error": "bad"})
            )
        )
        gateway = OpenAICompatibleGateway(
            provider_config(ModelProviderPurpose.JUDGE),
            secret_resolver=EnvironmentSecretResolver(
                {"secret://model": "super-secret"}
            ),
            global_allowed_hosts=frozenset({"llm.example"}),
            client=client,
        )
        with pytest.raises(ModelGatewayError) as exc:
            await gateway.chat([{"role": "user", "content": "hello"}])
        assert exc.value.code == "MODEL_HTTP_500"
        assert "super-secret" not in str(exc.value)
        await client.aclose()

    import asyncio

    asyncio.run(run())


def test_connection_test_rejects_invalid_structured_output(monkeypatch) -> None:
    monkeypatch.setattr(
        "evalhub.adapters.http.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ],
    )

    async def run() -> None:
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    json={
                        "choices": [{"message": {"content": "not-json"}}],
                        "usage": {},
                    },
                )
            )
        )
        gateway = OpenAICompatibleGateway(
            provider_config(ModelProviderPurpose.JUDGE),
            secret_resolver=EnvironmentSecretResolver(
                {"secret://model": "test-token"}
            ),
            global_allowed_hosts=frozenset({"llm.example"}),
            client=client,
        )
        result = await gateway.test_connection()
        assert result["status"] == "FAILED"
        assert result["code"] == "MODEL_STRUCTURED_OUTPUT_INVALID"
        await client.aclose()

    import asyncio

    asyncio.run(run())
