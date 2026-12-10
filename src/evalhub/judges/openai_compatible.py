from __future__ import annotations

import json
from typing import Any

import httpx
from jsonschema import Draft202012Validator, ValidationError

from evalhub.domain.models import (
    ErrorClass,
    ErrorInfo,
    JudgeRequest,
    JudgeResponse,
    Usage,
)
from evalhub.protocols.core import EvaluationRuntime, SecretResolver


class OpenAICompatibleJudgeProvider:
    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        secret_ref: str,
        secret_resolver: SecretResolver,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must use http or https")
        self.base_url = base_url.rstrip("/")
        self.secret_ref = secret_ref
        self.secret_resolver = secret_resolver
        self._client = client

    async def invoke(
        self,
        request: JudgeRequest,
        runtime: EvaluationRuntime,
    ) -> JudgeResponse:
        del runtime
        api_key = self.secret_resolver.resolve(self.secret_ref)
        if not api_key:
            return JudgeResponse(
                status="SCHEMA_ERROR",
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_SECRET_MISSING",
                    message="judge secret could not be resolved",
                ),
            )
        timeout = float(request.generation_params.get("timeout_seconds", 60))
        body: dict[str, Any] = {
            "model": request.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "temperature": request.generation_params.get("temperature", 0),
            "max_tokens": request.generation_params.get("max_tokens", 1024),
        }
        if request.response_schema:
            body["response_format"] = {"type": "json_object"}
        client = self._client or httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
        )
        close_client = self._client is None
        try:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=body,
            )
            max_response_bytes = int(
                request.generation_params.get("max_response_bytes", 2_000_000)
            )
            if len(response.content) > max_response_bytes:
                return JudgeResponse(
                    status="SCHEMA_ERROR",
                    error=ErrorInfo(
                        error_class=ErrorClass.JUDGE,
                        code="JUDGE_RESPONSE_TOO_LARGE",
                        message="judge response exceeded configured byte limit",
                    ),
                )
            response.raise_for_status()
            payload = response.json()
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            return JudgeResponse(
                status="TIMEOUT",
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_TRANSPORT_ERROR",
                    message=type(exc).__name__,
                    retryable=True,
                ),
            )
        except httpx.HTTPStatusError as exc:
            return JudgeResponse(
                status="SCHEMA_ERROR",
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code=f"JUDGE_HTTP_{exc.response.status_code}",
                    message="judge provider returned an HTTP error",
                    retryable=exc.response.status_code in {429, 500, 502, 503, 504},
                ),
            )
        finally:
            if close_client:
                await client.aclose()

        try:
            raw_text = payload["choices"][0]["message"]["content"]
            usage = _extract_usage(payload)
        except (KeyError, IndexError, TypeError):
            return JudgeResponse(
                status="SCHEMA_ERROR",
                raw_text=json.dumps(payload, ensure_ascii=False),
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_RESPONSE_SHAPE",
                    message="provider response did not match OpenAI-compatible shape",
                ),
            )
        if not isinstance(raw_text, str) or not raw_text.strip():
            return JudgeResponse(
                status="REFUSED",
                raw_text=str(raw_text),
                usage=usage,
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_EMPTY_RESPONSE",
                    message="judge returned empty output",
                ),
            )
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            return JudgeResponse(
                status="INVALID_JSON",
                raw_text=raw_text,
                usage=usage,
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_INVALID_JSON",
                    message=str(exc),
                ),
            )
        if not isinstance(parsed, dict):
            return JudgeResponse(
                status="SCHEMA_ERROR",
                raw_text=raw_text,
                usage=usage,
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_NON_OBJECT_JSON",
                    message="judge output must be a JSON object",
                ),
            )
        try:
            Draft202012Validator(request.response_schema).validate(parsed)
        except ValidationError as exc:
            return JudgeResponse(
                status="SCHEMA_ERROR",
                parsed=parsed,
                raw_text=raw_text,
                usage=usage,
                error=ErrorInfo(
                    error_class=ErrorClass.JUDGE,
                    code="JUDGE_SCHEMA_ERROR",
                    message=exc.message,
                ),
            )
        return JudgeResponse(
            status="PARSED",
            parsed=parsed,
            raw_text=raw_text,
            usage=usage,
        )


def _extract_usage(payload: dict[str, Any]) -> Usage:
    usage = payload.get("usage", {})
    return Usage(
        input_tokens=int(usage.get("prompt_tokens", 0) or 0),
        output_tokens=int(usage.get("completion_tokens", 0) or 0),
    )


class EnvironmentSecretResolver:
    """Development-only resolver with an explicit mapping."""

    def __init__(self, values: dict[str, str]) -> None:
        self._values = dict(values)

    def resolve(self, secret_ref: str) -> str:
        return self._values[secret_ref]
