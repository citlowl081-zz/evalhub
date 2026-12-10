from __future__ import annotations

import pytest

from evalhub.registry import InMemoryPluginRegistry, RegistryError


def test_controlled_registry_rejects_duplicate_and_unknown_plugins() -> None:
    registry = InMemoryPluginRegistry()
    registry.register("evaluator", "exact", object())

    with pytest.raises(RegistryError, match="already registered"):
        registry.register("evaluator", "exact", object())
    with pytest.raises(RegistryError, match="not registered"):
        registry.get("evaluator", "missing")

    assert registry.list("evaluator") == ["exact"]
