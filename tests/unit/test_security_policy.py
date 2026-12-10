from __future__ import annotations

import pytest

from evalhub.adapters.http import effective_allowed_hosts
from evalhub.secrets import reject_inline_secrets


def test_target_hosts_can_only_narrow_the_global_allowlist() -> None:
    global_hosts = frozenset({"api.example.com", "judge.example.com"})

    assert effective_allowed_hosts({"api.example.com"}, global_hosts) == {
        "api.example.com"
    }
    with pytest.raises(ValueError, match="expands"):
        effective_allowed_hosts({"evil.example.com"}, global_hosts)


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
