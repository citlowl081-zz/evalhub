from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from evalhub.domain.models import (
    ErrorClass,
    ErrorInfo,
    ExecutionStatus,
    RetrievalItem,
    RetrievalObservation,
    TargetObservation,
    ToolCallRecord,
    Trace,
    Usage,
)
from evalhub.protocols.core import (
    SecretResolver,
    TargetExecutionRequest,
    TargetRuntime,
)


def effective_allowed_hosts(
    configured_hosts,
    global_hosts,
) -> frozenset[str]:
    configured = frozenset(configured_hosts)
    global_hosts = frozenset(global_hosts)
    if global_hosts:
        expanded = configured - global_hosts
        if expanded:
            raise ValueError(
                f"target allowed_hosts expands the global allowlist: {sorted(expanded)}"
            )
        return configured or global_hosts
    return configured


@dataclass(frozen=True, slots=True)
class EndpointPolicy:
    allowed_hosts: frozenset[str]
    allow_private_networks: bool = False
    allowed_schemes: tuple[str, ...] = ("https", "http")

    def validate(self, url: str, config: dict[str, Any] | None = None) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in self.allowed_schemes:
            raise ValueError(f"URL scheme {parsed.scheme!r} is not allowed")
        if not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("URL must contain a host and no userinfo")
        if parsed.hostname not in self.allowed_hosts:
            raise ValueError(f"host {parsed.hostname!r} is not allowlisted")
        allow_private = bool((config or {}).get("allow_private_networks", False))
        if self.allow_private_networks and allow_private:
            return
        default_port = 443 if parsed.scheme == "https" else 80
        for address in _resolve(parsed.hostname, parsed.port or default_port):
            if not ipaddress.ip_address(address).is_global:
                raise ValueError(f"resolved address {address!r} is not public")


class ConfigurableHTTPAdapter:
    name = "configurable-http"

    def __init__(
        self,
        *,
        policy: EndpointPolicy,
        secret_resolver: SecretResolver,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.policy = policy
        self.secret_resolver = secret_resolver
        self.client = client

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        errors = []
        if not config.get("endpoint"):
            errors.append("endpoint is required")
        if config.get("method", "POST").upper() not in {"GET", "POST", "PUT", "PATCH"}:
            errors.append("unsupported HTTP method")
        return errors

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        config = request.target_version.adapter_config
        endpoint = config.get("endpoint")
        if not endpoint:
            return _target_error("HTTP_ENDPOINT_MISSING", "endpoint is not configured")
        try:
            self.policy.validate(endpoint, config)
        except ValueError as exc:
            return _target_error("HTTP_ENDPOINT_BLOCKED", str(exc))
        body = _map_request(request.target_input.model_dump(mode="json"), config)
        headers = dict(config.get("headers", {}))
        secret_ref = config.get("secret_ref")
        if secret_ref:
            token = self.secret_resolver.resolve(secret_ref)
            prefix = config.get("secret_prefix", "Bearer ")
            headers.setdefault(
                config.get("secret_header", "Authorization"),
                f"{prefix}{token}",
            )
        client = self.client or httpx.AsyncClient(
            timeout=runtime.timeout_seconds,
            follow_redirects=False,
        )
        close_client = self.client is None
        try:
            response = await client.request(
                method=config.get("method", "POST").upper(),
                url=endpoint,
                headers=headers,
                json=body if config.get("method", "POST").upper() != "GET" else None,
                params=body if config.get("method", "POST").upper() == "GET" else None,
            )
            max_response_bytes = int(config.get("max_response_bytes", 2_000_000))
            if len(response.content) > max_response_bytes:
                return _target_error(
                    "HTTP_RESPONSE_TOO_LARGE",
                    "target response exceeded configured byte limit",
                )
            if response.is_redirect:
                return TargetObservation(
                    status=ExecutionStatus.TARGET_FAILED,
                    error=ErrorInfo(
                        error_class=ErrorClass.TARGET_EXECUTION,
                        code="HTTP_REDIRECT_BLOCKED",
                        message="target redirects are not followed",
                    ),
                    counts_as_task_failure=True,
                )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            return TargetObservation(
                status=ExecutionStatus.TARGET_FAILED,
                error=ErrorInfo(
                    error_class=ErrorClass.TARGET_EXECUTION,
                    code=f"HTTP_{exc.response.status_code}",
                    message="target returned an HTTP error",
                    retryable=exc.response.status_code in {429, 500, 502, 503, 504},
                ),
                counts_as_task_failure=True,
            )
        except (httpx.RequestError, ValueError) as exc:
            return TargetObservation(
                status=ExecutionStatus.PLATFORM_FAILED,
                error=ErrorInfo(
                    error_class=ErrorClass.PLATFORM_INFRA,
                    code="HTTP_TRANSPORT_ERROR",
                    message=type(exc).__name__,
                    retryable=True,
                ),
            )
        finally:
            if close_client:
                await client.aclose()
        return _map_response(payload, config)


def _map_request(source: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    mapping = config.get("request_mapping", {})
    body = {key: _get_path(source, path) for key, path in mapping.items()}
    body.update(config.get("static_fields", {}))
    return body


def _map_response(payload: dict[str, Any], config: dict[str, Any]) -> TargetObservation:
    mapping = config.get("response_mapping", {})
    output = {}
    if mapping.get("answer"):
        output["answer"] = _get_path(payload, mapping["answer"])
    if mapping.get("citations"):
        output["citations"] = _get_path(payload, mapping["citations"])
    retrieval = None
    if mapping.get("retrieval"):
        try:
            if isinstance(mapping["retrieval"], dict):
                fields = mapping["retrieval"]
                retrieval = RetrievalObservation(
                    items=_retrieval_items(payload, fields.get("items")),
                    initial_items=_retrieval_items(
                        payload, fields.get("initialItems")
                    ),
                    fused_items=_retrieval_items(
                        payload, fields.get("fusedItems")
                    ),
                    reranked_items=_retrieval_items(
                        payload, fields.get("rerankedItems")
                    ),
                    final_context_items=_retrieval_items(
                        payload, fields.get("finalContextItems")
                    ),
                    actual_generation_contexts=list(
                        _get_path(
                            payload,
                            fields.get("actualGenerationContexts", ""),
                        )
                        or []
                    ),
                    top_k=config.get("top_k"),
                )
            else:
                retrieval = RetrievalObservation(
                    items=_retrieval_items(payload, mapping["retrieval"]),
                    top_k=config.get("top_k"),
                )
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_RETRIEVAL_MAPPING", str(exc))
    tool_calls = []
    if mapping.get("tool_calls"):
        try:
            tool_calls = [
                ToolCallRecord.model_validate(item)
                for item in (_get_path(payload, mapping["tool_calls"]) or [])
            ]
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_TOOL_MAPPING", str(exc))
    usage = Usage()
    if mapping.get("usage"):
        usage = Usage.model_validate(_get_path(payload, mapping["usage"]) or {})
    if mapping.get("latencyMs"):
        usage = usage.model_copy(
            update={
                "latency_ms": int(_get_path(payload, mapping["latencyMs"]) or 0)
            }
        )
    trace = None
    if mapping.get("trace"):
        try:
            trace = Trace.model_validate(_get_path(payload, mapping["trace"]))
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_TRACE_MAPPING", str(exc))
    elif mapping.get("traceId"):
        trace = Trace(
            external_trace_id=str(_get_path(payload, mapping["traceId"])),
            trace_schema="CUSTOM",
        )
    return TargetObservation(
        status=ExecutionStatus.SUCCEEDED,
        output=output or None,
        retrieval=retrieval,
        tool_calls=tool_calls,
        trace=trace,
        usage=usage,
    )


def _retrieval_items(payload: dict[str, Any], path: str | None) -> list[RetrievalItem]:
    if not path:
        return []
    return [
        RetrievalItem.model_validate(item)
        for item in (_get_path(payload, path) or [])
    ]


def _get_path(data: Any, path: str) -> Any:
    current = data
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit():
            current = current[int(part)]
        else:
            return None
    return current


def _target_error(code: str, message: str) -> TargetObservation:
    return TargetObservation(
        status=ExecutionStatus.TARGET_FAILED,
        error=ErrorInfo(
            error_class=ErrorClass.TARGET_EXECUTION,
            code=code,
            message=message,
        ),
        counts_as_task_failure=True,
    )


def _resolve(host: str, port: int) -> set[str]:
    try:
        return {
            item[4][0]
            for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        }
    except socket.gaierror as exc:
        raise ValueError(f"host {host!r} could not be resolved") from exc
