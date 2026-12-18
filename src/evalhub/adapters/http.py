from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from evalhub.domain.models import (
    AgentStep,
    ChatMessage,
    EnvironmentSnapshot,
    ErrorClass,
    ErrorInfo,
    ExecutionStatus,
    FinishReason,
    HandoffRecord,
    LLMCallRecord,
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
    """Return the host ceiling shared by Target, Judge, and model providers.

    An empty global allowlist fails closed. A non-empty global set is an upper
    bound: an empty version set inherits it, and a version set may only narrow it.
    """
    configured = frozenset(configured_hosts)
    allowed = frozenset(global_hosts)
    if not allowed:
        raise ValueError("global host allowlist is empty")
    expanded = configured - allowed
    if expanded:
        raise ValueError(f"target allowed_hosts expands the global allowlist: {sorted(expanded)}")
    return configured or allowed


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
    if "retrieval" in mapping:
        try:
            path = mapping["retrieval"]
            if isinstance(path, dict):
                path = path.get("items")
            stages_only = (
                isinstance(mapping["retrieval"], dict)
                and "items" not in mapping["retrieval"]
                and mapping["retrieval"].get("actualGenerationContexts")
            )
            if not stages_only and (not isinstance(path, str) or not path.strip()):
                raise ValueError("Missing ranked retrieval items path")
            if isinstance(mapping["retrieval"], dict):
                fields = mapping["retrieval"]
                retrieval = RetrievalObservation(
                    items=_retrieval_items(payload, fields.get("items")),
                    initial_items=_retrieval_items(payload, fields.get("initialItems")),
                    fused_items=_retrieval_items(payload, fields.get("fusedItems")),
                    reranked_items=_retrieval_items(payload, fields.get("rerankedItems")),
                    final_context_items=_retrieval_items(payload, fields.get("finalContextItems")),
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
        except Exception:  # noqa: BLE001
            return _target_error(
                "HTTP_RETRIEVAL_MAPPING", "Invalid retrieval data or field mapping"
            )
    tool_calls = []
    tool_calls_collected = None
    tool_calls_path = mapping.get("toolCalls") or mapping.get("tool_calls")
    if tool_calls_path:
        try:
            raw_calls = _optional_path(payload, tool_calls_path)
            if raw_calls is not None:
                if not isinstance(raw_calls, list):
                    raise ValueError("tool calls must be an array")
                tool_calls = [ToolCallRecord.model_validate(item) for item in raw_calls]
                tool_calls_collected = True
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_TOOL_MAPPING", str(exc))
    llm_calls = []
    if mapping.get("llmCalls"):
        try:
            llm_calls = [
                LLMCallRecord.model_validate(item)
                for item in (_get_path(payload, mapping["llmCalls"]) or [])
            ]
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_LLM_MAPPING", str(exc))
    agent_steps = []
    if mapping.get("agentSteps"):
        try:
            agent_steps = [
                AgentStep.model_validate(item)
                for item in (_get_path(payload, mapping["agentSteps"]) or [])
            ]
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_AGENT_STEP_MAPPING", str(exc))
    handoffs = []
    if mapping.get("handoffs"):
        try:
            handoffs = [
                HandoffRecord.model_validate(item)
                for item in (_get_path(payload, mapping["handoffs"]) or [])
            ]
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_HANDOFF_MAPPING", str(exc))
    messages = []
    if mapping.get("messages"):
        try:
            messages = [
                ChatMessage.model_validate(item)
                for item in (_get_path(payload, mapping["messages"]) or [])
            ]
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_MESSAGE_MAPPING", str(exc))
    try:
        raw_usage = _optional_path(payload, mapping.get("usage"))
        usage = Usage.model_validate({} if raw_usage is None else raw_usage)
        latency = _optional_path(payload, mapping.get("latencyMs"))
        if latency is not None:
            usage = Usage.model_validate(
                {**usage.model_dump(by_alias=False, exclude_unset=True), "latency_ms": latency}
            )
    except (TypeError, ValueError):
        return _target_error("HTTP_USAGE_MAPPING", "invalid usage or latency")
    trace = None
    if mapping.get("trace"):
        try:
            raw_trace = _optional_path(payload, mapping["trace"])
            if raw_trace is not None:
                trace = Trace.model_validate(raw_trace)
        except Exception as exc:  # noqa: BLE001
            return _target_error("HTTP_TRACE_MAPPING", str(exc))
    elif mapping.get("traceId"):
        trace_id = _optional_path(payload, mapping["traceId"])
        if trace_id is not None and str(trace_id).strip():
            trace = Trace(external_trace_id=str(trace_id), trace_schema="CUSTOM")
    trace_collected = True if trace is not None else None
    try:
        initial_snapshot = _environment_snapshot(
            payload,
            mapping.get("initialEnvironmentSnapshot"),
        )
        terminal_snapshot = _environment_snapshot(
            payload,
            mapping.get("environmentSnapshot"),
        )
    except (TypeError, ValueError) as exc:
        return _target_error("HTTP_ENVIRONMENT_MAPPING", str(exc))
    environment_collected = (
        True if terminal_snapshot is not None or initial_snapshot is not None else None
    )
    finish_reason = None
    if mapping.get("finishReason"):
        raw_finish_reason = _get_path(payload, mapping["finishReason"])
        if raw_finish_reason:
            try:
                finish_reason = FinishReason(raw_finish_reason)
            except ValueError as exc:
                return _target_error("HTTP_FINISH_REASON_MAPPING", str(exc))
    return TargetObservation(
        status=ExecutionStatus.SUCCEEDED,
        output=output or None,
        messages=messages,
        retrieval=retrieval,
        tool_calls=tool_calls,
        llm_calls=llm_calls,
        agent_steps=agent_steps,
        handoffs=handoffs,
        initial_environment_snapshot=initial_snapshot,
        environment_snapshot=terminal_snapshot,
        environment_state_diff=(
            _get_path(payload, mapping["stateDiff"]) or {} if mapping.get("stateDiff") else {}
        ),
        trace=trace,
        usage=usage,
        finish_reason=finish_reason,
        tool_calls_collected=tool_calls_collected,
        trace_collected=trace_collected,
        environment_snapshot_collected=environment_collected,
    )


def _retrieval_items(payload: dict[str, Any], path: str | None) -> list[RetrievalItem]:
    if not path:
        return []
    items = _get_path(payload, path)
    if not isinstance(items, list):
        raise ValueError("Mapped retrieval field must be an array")
    return [RetrievalItem.model_validate(item) for item in items]


def _environment_snapshot(
    payload: dict[str, Any],
    path: str | None,
) -> EnvironmentSnapshot | None:
    if not path:
        return None
    value = _get_path(payload, path)
    if value is None:
        return None
    if isinstance(value, dict) and "state" in value:
        return EnvironmentSnapshot.model_validate(value)
    if not isinstance(value, dict):
        raise ValueError("environment snapshot mapping must resolve to an object")
    return EnvironmentSnapshot(state=value)


def _optional_path(data: Any, path: str | None) -> Any:
    try:
        return _get_path(data, path) if path else None
    except IndexError:
        return None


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
        return {item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except socket.gaierror as exc:
        raise ValueError(f"host {host!r} could not be resolved") from exc
