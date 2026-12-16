from __future__ import annotations

DETERMINISTIC_ADAPTERS = frozenset(
    {
        "deterministic-bm25-rag",
        "scripted-agent",
    }
)
EXTERNAL_ADAPTERS = frozenset(
    {
        "configurable-http",
        "openai-compatible-agent",
        "advanced-rag",
        "customs-gateway",
        "electric-kb",
    }
)
LIBRARY_ONLY_ADAPTERS = frozenset(
    {
        "python-function",
        "offline-result",
        "offline-execution",
    }
)
WORKER_EXECUTABLE_ADAPTERS = DETERMINISTIC_ADAPTERS | EXTERNAL_ADAPTERS | {"retrieval-replay"}


def execution_class_for_adapter(adapter_name: str, config: dict | None = None) -> str:
    """Classify a frozen adapter without inferring that a model name is real."""
    if adapter_name == "retrieval-replay":
        return "OFFLINE_REPLAY"
    if adapter_name == "advanced-rag" and config == {}:
        return "DETERMINISTIC_TEST_DOUBLE"
    if adapter_name in DETERMINISTIC_ADAPTERS:
        return "DETERMINISTIC_TEST_DOUBLE"
    if adapter_name in EXTERNAL_ADAPTERS:
        return "EXTERNAL_UNVALIDATED"
    if adapter_name in LIBRARY_ONLY_ADAPTERS:
        return "LIBRARY_ONLY"
    return "UNKNOWN"


def worker_can_execute(adapter_name: str) -> bool:
    return adapter_name in WORKER_EXECUTABLE_ADAPTERS


def public_secret_ref(secret_ref: str) -> str:
    if secret_ref.startswith(("env://", "secret://")):
        return secret_ref
    return "<redacted>"
