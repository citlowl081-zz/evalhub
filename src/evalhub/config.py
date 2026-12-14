from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str = os.getenv(
        "EVALHUB_DATABASE_URL",
        "postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub",
    )
    redis_url: str = os.getenv("EVALHUB_REDIS_URL", "redis://127.0.0.1:56379/0")
    admin_token: str = os.getenv("EVALHUB_ADMIN_TOKEN", "dev-admin-token")
    login_username: str = os.getenv("EVALHUB_LOGIN_USERNAME", "admin")
    login_password: str = os.getenv("EVALHUB_LOGIN_PASSWORD", "admin")
    allowed_target_hosts: frozenset[str] = frozenset(
        item.strip()
        for item in os.getenv("EVALHUB_ALLOWED_TARGET_HOSTS", "").split(",")
        if item.strip()
    )
    allowed_model_hosts: frozenset[str] = frozenset(
        item.strip()
        for item in os.getenv("EVALHUB_ALLOWED_MODEL_HOSTS", "").split(",")
        if item.strip()
    )
    allow_private_targets: bool = (
        os.getenv("EVALHUB_ALLOW_PRIVATE_TARGETS", "false").lower() == "true"
    )
    judge_base_url: str | None = os.getenv("EVALHUB_JUDGE_BASE_URL")
    judge_secret_ref: str = os.getenv("EVALHUB_JUDGE_SECRET_REF", "env://EVALHUB_JUDGE_API_KEY")
    dispatcher_poll_seconds: float = float(
        os.getenv("EVALHUB_DISPATCHER_POLL_SECONDS", "1")
    )


settings = Settings()

