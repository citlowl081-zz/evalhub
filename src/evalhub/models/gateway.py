from __future__ import annotations

import json as jsonlib
import time
from typing import Any

import httpx
from jsonschema import Draft202012Validator, ValidationError

from evalhub.adapters.http import EndpointPolicy, effective_allowed_hosts
from evalhub.domain.models import (
    ModelProviderPurpose,
    ModelProviderVersion,
    Usage,
)
from evalhub.protocols.core import SecretResolver
from evalhub.secrets import reject_inline_secrets

_CONTROL_PARAMS = {"allow_private_networks", "max_response_bytes"}
_RESERVED_REQUEST_PARAMS = {
    "model",
    "messages",
    "input",
    "dimensions",
    "response_format",
    "query",
    "documents",
    "top_n",
}


class ModelGatewayError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class OpenAICompatibleGateway:
    def __init__(
        self,
        config: ModelProviderVersion,
        *,
        secret_resolver: SecretResolver,
        global_allowed_hosts: frozenset[str],
        allow_private_networks: bool = False,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.config = config
        self.secret_resolver = secret_resolver
        reject_inline_secrets(config.extra_params, path="extraParams")
        allowed_hosts = effective_allowed_hosts(
            config.allowed_hosts,
            global_allowed_hosts,
        )
        self.policy = EndpointPolicy(
            allowed_hosts=allowed_hosts,
            allow_private_networks=allow_private_networks,
        )
        self.policy.validate(config.base_url, config.extra_params)
        self.client = client

    async def test_connection(self) -> dict[str, Any]:
        try:
            if self.config.purpose == ModelProviderPurpose.EMBEDDING:
                vectors = await self.embed(["EvalHub connection test"])
                return {
                    "status": "PASSED",
                    "dimensions": len(vectors[0]),
                    "model": self.config.model_id,
                }
            if self.config.purpose == ModelProviderPurpose.RERANKER:
                results = await self.rerank(
                    "connection test",
                    ["connection test document"],
                    top_n=1,
                )
                return {
                    "status": "PASSED",
                    "results": len(results),
                    "model": self.config.model_id,
                }
            if self.config.purpose == ModelProviderPurpose.TARGET:
                response = await self.chat(
                    [
                        {
                            "role": "user",
                            "content": "Reply with one short sentence.",
                        }
                    ],
                    max_tokens=32,
                )
                if not response["content"]:
                    raise ModelGatewayError(
                        "MODEL_EMPTY_RESPONSE",
                        "target chat connection test returned empty content",
                    )
                return {
                    "status": "PASSED",
                    "model": self.config.model_id,
                    "usage": response["usage"].model_dump(mode="json"),
                }
            response = await self.chat(
                [
                    {
                        "role": "user",
                        "content": 'Reply with JSON object {"ok":true}.',
                    }
                ],
                response_schema={
                    "type": "object",
                    "required": ["ok"],
                    "properties": {"ok": {"type": "boolean"}},
                },
                max_tokens=32,
            )
            try:
                parsed = jsonlib.loads(response["content"])
                Draft202012Validator(
                    {
                        "type": "object",
                        "required": ["ok"],
                        "properties": {"ok": {"type": "boolean"}},
                    }
                ).validate(parsed)
            except (jsonlib.JSONDecodeError, ValidationError, TypeError) as exc:
                raise ModelGatewayError(
                    "MODEL_STRUCTURED_OUTPUT_INVALID",
                    f"model connection test returned invalid JSON: {type(exc).__name__}",
                ) from exc
            return {
                "status": "PASSED",
                "model": self.config.model_id,
                "usage": response["usage"].model_dump(mode="json"),
            }
        except ModelGatewayError as exc:
            return {
                "status": "FAILED",
                "code": exc.code,
                "message": str(exc),
            }

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        response_schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if self.config.purpose not in {
            ModelProviderPurpose.JUDGE,
            ModelProviderPurpose.TARGET,
        }:
            raise ModelGatewayError(
                "MODEL_PURPOSE_MISMATCH",
                "chat endpoint requires TARGET or JUDGE provider",
            )
        if "CHAT" not in {item.value for item in self.config.capabilities}:
            raise ModelGatewayError(
                "MODEL_CAPABILITY_MISMATCH",
                "chat endpoint requires CHAT capability",
            )
        body: dict[str, Any] = {
            "model": self.config.model_id,
            "messages": messages,
            "temperature": (self.config.temperature if temperature is None else temperature),
            "max_tokens": (self.config.max_tokens if max_tokens is None else max_tokens),
            **self._extra_request_params(),
        }
        body = {key: value for key, value in body.items() if value is not None}
        if response_schema:
            body["response_format"] = {"type": "json_object"}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = tool_choice or "auto"
        started = time.monotonic()
        payload = await self._post_json("/chat/completions", body)
        latency_ms = int((time.monotonic() - started) * 1000)
        try:
            message = payload["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError(
                "MODEL_RESPONSE_SHAPE",
                "chat response did not match OpenAI-compatible shape",
            ) from exc
        content = message.get("content")
        parsed_tool_calls = _parse_tool_calls(message.get("tool_calls") or [])
        usage_payload = payload.get("usage")
        if usage_payload is None:
            usage_payload = {}
        if not isinstance(usage_payload, dict):
            raise ModelGatewayError("MODEL_RESPONSE_SHAPE", "usage must be an object")
        usage = Usage(
            input_tokens=usage_payload.get("prompt_tokens"),
            output_tokens=usage_payload.get("completion_tokens"),
            latency_ms=latency_ms,
        )
        return {
            "content": None if content is None else str(content),
            "message": message,
            "tool_calls": parsed_tool_calls,
            "usage": usage,
            "raw": payload,
        }

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.config.purpose != ModelProviderPurpose.EMBEDDING:
            raise ModelGatewayError(
                "MODEL_PURPOSE_MISMATCH",
                "embedding endpoint requires EMBEDDING provider",
            )
        if "EMBEDDING" not in {item.value for item in self.config.capabilities}:
            raise ModelGatewayError(
                "MODEL_CAPABILITY_MISMATCH",
                "embedding endpoint requires EMBEDDING capability",
            )
        body: dict[str, Any] = {
            "model": self.config.model_id,
            "input": texts,
            **self._extra_request_params(),
        }
        if self.config.embedding_dimensions:
            body["dimensions"] = self.config.embedding_dimensions
        payload = await self._post_json("/embeddings", body)
        try:
            rows = sorted(payload["data"], key=lambda item: item["index"])
            vectors = [row["embedding"] for row in rows]
        except (KeyError, TypeError) as exc:
            raise ModelGatewayError(
                "MODEL_EMBEDDING_SHAPE",
                "embedding response did not match OpenAI-compatible shape",
            ) from exc
        if len(vectors) != len(texts) or any(not isinstance(vector, list) for vector in vectors):
            raise ModelGatewayError(
                "MODEL_EMBEDDING_SHAPE",
                "embedding response vector count or shape is invalid",
            )
        return vectors

    async def rerank(
        self,
        query: str,
        documents: list[str],
        *,
        top_n: int | None = None,
    ) -> list[dict[str, Any]]:
        if self.config.purpose != ModelProviderPurpose.RERANKER:
            raise ModelGatewayError(
                "MODEL_PURPOSE_MISMATCH",
                "rerank endpoint requires RERANKER provider",
            )
        if "RERANK" not in {item.value for item in self.config.capabilities}:
            raise ModelGatewayError(
                "MODEL_CAPABILITY_MISMATCH",
                "rerank endpoint requires RERANK capability",
            )
        payload = await self._post_json(
            "/rerank",
            {
                "model": self.config.model_id,
                "query": query,
                "documents": documents,
                "top_n": top_n or len(documents),
                **self._extra_request_params(),
            },
        )
        results = payload.get("results")
        if not isinstance(results, list):
            raise ModelGatewayError(
                "MODEL_RERANK_SHAPE",
                "rerank response must contain a results list",
            )
        return results

    async def _post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            api_key = self.secret_resolver.resolve(self.config.secret_ref)
        except KeyError as exc:
            raise ModelGatewayError(
                "MODEL_SECRET_MISSING",
                "model SecretRef could not be resolved",
            ) from exc
        client = self.client or httpx.AsyncClient(
            timeout=self.config.timeout_seconds,
            follow_redirects=False,
        )
        close_client = self.client is None
        try:
            response = await client.post(
                f"{self.config.base_url.rstrip('/')}{path}",
                headers={"Authorization": f"Bearer {api_key}"},
                json=body,
            )
            if len(response.content) > int(
                self.config.extra_params.get("max_response_bytes", 2_000_000)
            ):
                raise ModelGatewayError(
                    "MODEL_RESPONSE_TOO_LARGE",
                    "model response exceeded configured byte limit",
                )
            response.raise_for_status()
            payload = response.json()
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise ModelGatewayError(
                "MODEL_TRANSPORT_ERROR",
                type(exc).__name__,
                retryable=True,
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ModelGatewayError(
                f"MODEL_HTTP_{exc.response.status_code}",
                "model provider returned an HTTP error",
                retryable=exc.response.status_code in {429, 500, 502, 503, 504},
            ) from exc
        finally:
            if close_client:
                await client.aclose()
        if not isinstance(payload, dict):
            raise ModelGatewayError(
                "MODEL_RESPONSE_SHAPE",
                "model response must be a JSON object",
            )
        return payload

    def _extra_request_params(self) -> dict[str, Any]:
        return {
            key: value
            for key, value in self.config.extra_params.items()
            if key not in _CONTROL_PARAMS and key not in _RESERVED_REQUEST_PARAMS
        }


class OpenAICompatibleTextGenerator:
    def __init__(self, gateway: OpenAICompatibleGateway) -> None:
        self.gateway = gateway

    async def generate(self, prompt: str) -> tuple[str, Usage]:
        response = await self.gateway.chat(
            [{"role": "user", "content": prompt}],
        )
        return str(response["content"]), response["usage"]


class OpenAICompatibleEmbeddingProvider:
    def __init__(self, gateway: OpenAICompatibleGateway) -> None:
        self.gateway = gateway

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await self.gateway.embed(texts)


class OpenAICompatibleReranker:
    def __init__(self, gateway: OpenAICompatibleGateway) -> None:
        self.gateway = gateway

    async def rerank(self, query: str, items: list[Any]) -> list[Any]:
        documents = [item.content or "" for item in items]
        results = await self.gateway.rerank(
            query,
            documents,
            top_n=len(documents),
        )
        ordered = []
        for rank, result in enumerate(results, start=1):
            try:
                index = int(result["index"])
                score = float(result["relevance_score"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ModelGatewayError(
                    "MODEL_RERANK_SHAPE",
                    "rerank result requires index and relevance_score",
                ) from exc
            if index < 0 or index >= len(items):
                raise ModelGatewayError(
                    "MODEL_RERANK_SHAPE",
                    "rerank result index is out of range",
                )
            ordered.append(items[index].model_copy(update={"rank": rank, "score": score}))
        return ordered


def _parse_tool_calls(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ModelGatewayError(
            "MODEL_TOOL_CALL_SHAPE",
            "chat tool_calls must be a list",
        )
    parsed = []
    for item in value:
        try:
            call_id = str(item["id"])
            function = item["function"]
            name = str(function["name"])
            raw_arguments = function.get("arguments", "{}")
        except (KeyError, TypeError) as exc:
            raise ModelGatewayError(
                "MODEL_TOOL_CALL_SHAPE",
                "chat tool call did not match OpenAI-compatible shape",
            ) from exc
        try:
            arguments = (
                jsonlib.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
            )
        except jsonlib.JSONDecodeError as exc:
            raise ModelGatewayError(
                "MODEL_TOOL_CALL_ARGUMENTS",
                "chat tool call arguments are not valid JSON",
            ) from exc
        if not isinstance(arguments, dict):
            raise ModelGatewayError(
                "MODEL_TOOL_CALL_ARGUMENTS",
                "chat tool call arguments must be a JSON object",
            )
        parsed.append(
            {
                "id": call_id,
                "name": name,
                "arguments": arguments,
            }
        )
    return parsed
