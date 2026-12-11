from __future__ import annotations

import pytest

from evalhub.adapters.http import EndpointPolicy, effective_allowed_hosts
from evalhub.domain.models import (
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
)
from evalhub.evaluators.ragas_adapter import build_ragas_runtime
from evalhub.models.gateway import OpenAICompatibleGateway
from evalhub.protocols.core import SecretResolver
from evalhub.secrets import reject_inline_secrets


def test_target_hosts_can_only_narrow_the_global_allowlist() -> None:
    global_hosts = frozenset({"api.example.com", "judge.example.com"})

    assert effective_allowed_hosts({"api.example.com"}, global_hosts) == {
        "api.example.com"
    }
    with pytest.raises(ValueError, match="expands"):
        effective_allowed_hosts({"evil.example.com"}, global_hosts)


def test_empty_global_allowlist_fails_closed_even_when_version_declares_hosts() -> None:
    with pytest.raises(ValueError, match="allowlist is empty"):
        effective_allowed_hosts({"attacker.example"}, frozenset())


def test_empty_global_and_empty_version_hosts_fail_closed() -> None:
    with pytest.raises(ValueError, match="allowlist is empty"):
        effective_allowed_hosts([], frozenset())


def test_empty_version_hosts_inherit_a_non_empty_global_allowlist() -> None:
    global_hosts = frozenset({"api.example.com", "judge.example.com"})

    assert effective_allowed_hosts([], global_hosts) == global_hosts


def test_version_subset_is_accepted_and_expansion_is_rejected() -> None:
    global_hosts = frozenset({"api.example.com", "judge.example.com"})

    assert effective_allowed_hosts({"judge.example.com"}, global_hosts) == {
        "judge.example.com"
    }
    with pytest.raises(ValueError, match="expands"):
        effective_allowed_hosts(
            {"judge.example.com", "attacker.example"},
            global_hosts,
        )


def test_private_network_permission_does_not_bypass_the_host_ceiling() -> None:
    policy = EndpointPolicy(
        allowed_hosts=frozenset({"api.example.com"}),
        allow_private_networks=True,
    )

    with pytest.raises(ValueError, match="not allowlisted"):
        policy.validate(
            "http://evil.example.com/run",
            {"allow_private_networks": True},
        )


class _Resolver(SecretResolver):
    def resolve(self, reference: str) -> str:
        return "unused"


def _embedding_provider() -> ModelProviderVersion:
    return ModelProviderVersion(
        name="embed",
        purpose=ModelProviderPurpose.EMBEDDING,
        base_url="https://embed.example/v1",
        model_id="embed-v1",
        secret_ref="env://EMBED_KEY",
        allowed_hosts={"embed.example"},
        capabilities={ModelProviderCapability.EMBEDDING},
    )


def test_model_gateway_rejects_an_empty_global_allowlist() -> None:
    with pytest.raises(ValueError, match="allowlist is empty"):
        OpenAICompatibleGateway(
            _embedding_provider(),
            secret_resolver=_Resolver(),
            global_allowed_hosts=frozenset(),
            allow_private_networks=True,
        )


def test_ragas_embedding_rejects_an_empty_global_allowlist() -> None:
    pytest.importorskip("ragas")
    with pytest.raises(ValueError, match="allowlist is empty"):
        build_ragas_runtime(
            judge_provider=object(),
            judge_model="judge",
            judge_timeout_seconds=1,
            embedding_provider=_embedding_provider(),
            secret_resolver=_Resolver(),
            global_allowed_hosts=frozenset(),
            allow_private_networks=True,
        )


def test_inline_secrets_are_rejected_but_secret_refs_are_allowed() -> None:
    reject_inline_secrets(
        {
            "secret_ref": "env://EVALHUB_TARGET_TOKEN",
            "max_tokens": 512,
            "headers": {"X-Tenant": "tenant-a"},
        }
    )

    with pytest.raises(ValueError, match="inline secret"):
        reject_inline_secrets({"headers": {"Authorization": "Bearer plaintext"}})
