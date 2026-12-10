from __future__ import annotations

from threading import RLock
from typing import Any, TypeVar

T = TypeVar("T")


class RegistryError(LookupError):
    pass


class InMemoryPluginRegistry:
    """Controlled in-process registry.

    Plugins are registered by trusted package code. This intentionally does not
    load or execute arbitrary uploaded modules.
    """

    def __init__(self) -> None:
        self._plugins: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def register(self, kind: str, name: str, plugin: T) -> None:
        with self._lock:
            bucket = self._plugins.setdefault(kind, {})
            if name in bucket:
                raise RegistryError(f"{kind} plugin {name!r} is already registered")
            bucket[name] = plugin

    def get(self, kind: str, name: str) -> T:
        with self._lock:
            try:
                return self._plugins[kind][name]
            except KeyError as exc:
                raise RegistryError(f"{kind} plugin {name!r} is not registered") from exc

    def list(self, kind: str) -> list[str]:
        with self._lock:
            return sorted(self._plugins.get(kind, {}))
