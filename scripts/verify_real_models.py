from __future__ import annotations

import asyncio
import json
import os
import sys

from evalhub.config import settings
from evalhub.domain.models import (
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
)
from evalhub.models.gateway import OpenAICompatibleGateway
from evalhub.secrets import EnvSecretResolver


async def main() -> int:
    base_url = os.getenv("EVALHUB_REAL_MODEL_BASE_URL")
    judge_model = os.getenv("EVALHUB_REAL_JUDGE_MODEL")
    embedding_model = os.getenv("EVALHUB_REAL_EMBEDDING_MODEL")
    secret_env = os.getenv(
        "EVALHUB_REAL_MODEL_SECRET_ENV",
        "EVALHUB_REAL_MODEL_API_KEY",
    )
    if not base_url or not judge_model:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "reason": (
                        "set EVALHUB_REAL_MODEL_BASE_URL and "
                        "EVALHUB_REAL_JUDGE_MODEL to run real model validation"
                    ),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    allowed_hosts = set(settings.allowed_model_hosts)
    resolver = EnvSecretResolver()
    judge = ModelProviderVersion(
        name="real-judge",
        purpose=ModelProviderPurpose.JUDGE,
        base_url=base_url,
        model_id=judge_model,
        secret_ref=f"env://{secret_env}",
        allowed_hosts=allowed_hosts,
        max_tokens=256,
        temperature=0,
        capabilities={
            ModelProviderCapability.CHAT,
            ModelProviderCapability.STRUCTURED_OUTPUT,
            ModelProviderCapability.USAGE,
        },
    )
    results = {
        "judge": await OpenAICompatibleGateway(
            judge,
            secret_resolver=resolver,
            global_allowed_hosts=settings.allowed_model_hosts,
            allow_private_networks=settings.allow_private_targets,
        ).test_connection()
    }
    if embedding_model:
        embedding = ModelProviderVersion(
            name="real-embedding",
            purpose=ModelProviderPurpose.EMBEDDING,
            base_url=base_url,
            model_id=embedding_model,
            secret_ref=f"env://{secret_env}",
            allowed_hosts=allowed_hosts,
            capabilities={ModelProviderCapability.EMBEDDING},
        )
        results["embedding"] = await OpenAICompatibleGateway(
            embedding,
            secret_resolver=resolver,
            global_allowed_hosts=settings.allowed_model_hosts,
            allow_private_networks=settings.allow_private_targets,
        ).test_connection()
    passed = all(item["status"] == "PASSED" for item in results.values())
    print(
        json.dumps(
            {"status": "PASSED" if passed else "FAILED", "results": results},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
