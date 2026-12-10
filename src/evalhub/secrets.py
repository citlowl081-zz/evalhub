from __future__ import annotations

import json
import os
import re
from typing import Any

_SECRET_KEYS = {
    "accesstoken",
    "apikey",
    "authorization",
    "authtoken",
    "clientsecret",
    "credential",
    "credentials",
    "password",
    "passwd",
    "secret",
    "token",
}


def reject_inline_secrets(value: Any, *, path: str = "config") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
            if not normalized.endswith("ref") and (
                normalized in _SECRET_KEYS
                or normalized.endswith(
                    ("apikey", "password", "accesstoken", "authtoken", "clientsecret")
                )
            ):
                raise ValueError(
                    f"inline secret is not allowed at {path}.{key}; use a SecretRef"
                )
            reject_inline_secrets(item, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            reject_inline_secrets(item, path=f"{path}[{index}]")


class EnvSecretResolver:
    """Development SecretRef resolver.

    Supported forms:
    - env://ENV_VAR
    - secret://name, resolved from EVALHUB_SECRETS_JSON
    """

    def resolve(self, secret_ref: str) -> str:
        if secret_ref.startswith("env://"):
            name = secret_ref.removeprefix("env://")
            value = os.getenv(name)
            if not value:
                raise KeyError(f"environment secret {name!r} is not configured")
            return value
        if secret_ref.startswith("secret://"):
            payload = json.loads(os.getenv("EVALHUB_SECRETS_JSON", "{}"))
            key = secret_ref.removeprefix("secret://")
            if key not in payload:
                raise KeyError(f"secret {key!r} is not configured")
            return str(payload[key])
        raise ValueError("secret_ref must use env:// or secret://")
