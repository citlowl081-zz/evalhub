from __future__ import annotations

import asyncio
import json
import os
import sys
from urllib.parse import urlparse

from evalhub.config import settings
from evalhub.domain.models import (
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
)
from evalhub.models.gateway import OpenAICompatibleGateway
from evalhub.secrets import EnvSecretResolver


async def main() -> int:
    common_base_url = os.getenv("EVALHUB_REAL_MODEL_BASE_URL")
    common_secret_env = os.getenv(
        "EVALHUB_REAL_MODEL_SECRET_ENV",
        "EVALHUB_REAL_MODEL_API_KEY",
    )
    specs = {
        "chat": _component(
            purpose=ModelProviderPurpose.TARGET,
            model=os.getenv("EVALHUB_REAL_CHAT_MODEL"),
            base_url=os.getenv("EVALHUB_REAL_CHAT_BASE_URL") or common_base_url,
            secret_env=os.getenv("EVALHUB_REAL_CHAT_SECRET_ENV") or common_secret_env,
            capabilities={
                ModelProviderCapability.CHAT,
                ModelProviderCapability.USAGE,
            },
            required=True,
        ),
        "judge": _component(
            purpose=ModelProviderPurpose.JUDGE,
            model=os.getenv("EVALHUB_REAL_JUDGE_MODEL"),
            base_url=os.getenv("EVALHUB_REAL_JUDGE_BASE_URL") or common_base_url,
            secret_env=os.getenv("EVALHUB_REAL_JUDGE_SECRET_ENV") or common_secret_env,
            capabilities={
                ModelProviderCapability.CHAT,
                ModelProviderCapability.STRUCTURED_OUTPUT,
                ModelProviderCapability.USAGE,
            },
            required=True,
        ),
        "embedding": _component(
            purpose=ModelProviderPurpose.EMBEDDING,
            model=os.getenv("EVALHUB_REAL_EMBEDDING_MODEL"),
            base_url=(os.getenv("EVALHUB_REAL_EMBEDDING_BASE_URL") or common_base_url),
            secret_env=(os.getenv("EVALHUB_REAL_EMBEDDING_SECRET_ENV") or common_secret_env),
            capabilities={ModelProviderCapability.EMBEDDING},
            required=False,
        ),
        "reranker": _component(
            purpose=ModelProviderPurpose.RERANKER,
            model=os.getenv("EVALHUB_REAL_RERANKER_MODEL"),
            base_url=(os.getenv("EVALHUB_REAL_RERANKER_BASE_URL") or common_base_url),
            secret_env=(os.getenv("EVALHUB_REAL_RERANKER_SECRET_ENV") or common_secret_env),
            capabilities={ModelProviderCapability.RERANK},
            required=False,
        ),
    }
    missing = [name for name, item in specs.items() if item["required"] and item["missing"]]
    if missing:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "reason": "required real model environment is incomplete",
                    "missing": {name: specs[name]["missing"] for name in missing},
                    "optional": {
                        name: specs[name]["missing"]
                        for name in ("embedding", "reranker")
                        if specs[name]["missing"]
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    resolver = EnvSecretResolver()
    results = {}
    for name, item in specs.items():
        if item["missing"]:
            results[name] = {
                "status": "SKIPPED",
                "reason": f"optional component not configured: {item['missing']}",
            }
            continue
        config = item["config"]
        assert config is not None
        results[name] = await OpenAICompatibleGateway(
            config,
            secret_resolver=resolver,
            global_allowed_hosts=settings.allowed_model_hosts,
            allow_private_networks=settings.allow_private_targets,
        ).test_connection()
    failed = [name for name, result in results.items() if result["status"] == "FAILED"]
    print(
        json.dumps(
            {
                "status": "FAILED" if failed else "PASSED",
                "results": results,
                "requiredComponents": ["chat", "judge"],
                "optionalComponents": ["embedding", "reranker"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if failed else 0


def _component(
    *,
    purpose: ModelProviderPurpose,
    model: str | None,
    base_url: str | None,
    secret_env: str,
    capabilities: set[ModelProviderCapability],
    required: bool,
) -> dict:
    missing = []
    if not model:
        missing.append(_model_env_name(purpose))
    if not base_url:
        missing.append(_base_url_env_name(purpose))
    if not os.getenv(secret_env):
        missing.append(secret_env)
    if missing:
        return {
            "required": required,
            "missing": missing,
            "config": None,
        }
    host = urlparse(base_url).hostname
    if not host:
        return {
            "required": required,
            "missing": ["valid model base URL hostname"],
            "config": None,
        }
    return {
        "required": required,
        "missing": [],
        "config": ModelProviderVersion(
            name=f"real-{purpose.value.lower()}",
            purpose=purpose,
            base_url=base_url,
            model_id=model,
            secret_ref=f"env://{secret_env}",
            allowed_hosts={host},
            max_tokens=256 if purpose != ModelProviderPurpose.EMBEDDING else None,
            temperature=0 if purpose == ModelProviderPurpose.JUDGE else None,
            capabilities=capabilities,
        ),
    }


def _model_env_name(purpose: ModelProviderPurpose) -> str:
    return {
        ModelProviderPurpose.TARGET: "EVALHUB_REAL_CHAT_MODEL",
        ModelProviderPurpose.JUDGE: "EVALHUB_REAL_JUDGE_MODEL",
        ModelProviderPurpose.EMBEDDING: "EVALHUB_REAL_EMBEDDING_MODEL",
        ModelProviderPurpose.RERANKER: "EVALHUB_REAL_RERANKER_MODEL",
    }[purpose]


def _base_url_env_name(purpose: ModelProviderPurpose) -> str:
    suffix = {
        ModelProviderPurpose.TARGET: "CHAT",
        ModelProviderPurpose.JUDGE: "JUDGE",
        ModelProviderPurpose.EMBEDDING: "EMBEDDING",
        ModelProviderPurpose.RERANKER: "RERANKER",
    }[purpose]
    return f"EVALHUB_REAL_{suffix}_BASE_URL or EVALHUB_REAL_MODEL_BASE_URL"


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
