"""Customs gateway target.

The customs agent is not one JSON call. Each trial logs in, opens one agent
case, reads the event stream, and keeps the answer plus the agent log as a trace.
Gold answers never leave EvalHub.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx

from evalhub.adapters.http import EndpointPolicy
from evalhub.domain.models import (
    AgentStep,
    ChatMessage,
    ErrorClass,
    ErrorInfo,
    ExecutionStatus,
    FinishReason,
    Span,
    TargetInput,
    TargetObservation,
    ToolCallRecord,
    Trace,
    Usage,
)
from evalhub.protocols.core import SecretResolver, TargetExecutionRequest, TargetRuntime

_HIDDEN_DETAIL_KEYS = {"password", "token", "secret", "authorization", "api_key", "apikey"}


@dataclass(slots=True)
class CustomsTurn:
    answer: str = ""
    error: str = ""
    case_id: str = ""
    logs: list[dict[str, Any]] = field(default_factory=list)


def parse_customs_sse(body: str) -> CustomsTurn:
    turn = CustomsTurn()
    texts: dict[str, str] = {}
    event_name = ""
    data_lines: list[str] = []

    def flush() -> None:
        nonlocal event_name
        if not data_lines:
            event_name = ""
            return
        raw = "\n".join(data_lines)
        data_lines.clear()
        name = event_name
        event_name = ""
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            return
        if not isinstance(obj, dict):
            return
        if name == "assistant_message":
            message_id = str(obj.get("message_id") or "")
            full_text = obj.get("full_text")
            if isinstance(full_text, str) and full_text:
                texts[message_id] = full_text
            else:
                texts[message_id] = texts.get(message_id, "") + str(obj.get("delta") or "")
        elif name == "agent_log":
            turn.logs.append(obj)
        elif name == "error":
            turn.error = str(obj.get("message") or obj.get("detail") or obj)
        elif name == "final":
            case_id = obj.get("case_id")
            if case_id is not None:
                turn.case_id = str(case_id)

    for line in body.splitlines():
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].strip())
        elif line == "":
            flush()
    flush()
    turn.answer = "\n".join(part for part in texts.values() if part.strip()).strip()
    return turn


def turn_from_messages(messages: list[dict[str, Any]], *, case_id: str) -> CustomsTurn:
    """Rebuild one finished customs case from its stored history."""
    turn = CustomsTurn(case_id=case_id)
    answers: list[str] = []
    asked = False
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        event_type = message.get("event_type")
        content = str(message.get("content") or "").strip()
        meta = message.get("meta") if isinstance(message.get("meta"), dict) else {}
        if role == "user" and content:
            asked = True
        elif event_type == "agent_log":
            turn.logs.append(
                {
                    "id": message.get("id"),
                    "content": content,
                    "log_type": meta.get("log_type") or "info",
                    "category": meta.get("category") or "",
                    "detail": meta.get("detail") or {},
                    "created_at": message.get("created_at"),
                }
            )
        elif event_type == "error" and content:
            turn.error = content
        elif asked and role == "assistant" and event_type == "text" and content:
            answers.append(content)
    turn.answer = "\n".join(answers).strip()
    return turn


def first_question(messages: list[dict[str, Any]]) -> str:
    for message in messages:
        if isinstance(message, dict) and message.get("role") == "user":
            content = str(message.get("content") or "").strip()
            if content:
                return content
    return ""


class CustomsGatewayClient:
    """Synchronous reads used by the API to list and import finished cases."""

    def __init__(self, gateway_url: str, username: str, password: str, timeout: float = 30):
        self.gateway = gateway_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout

    def _token(self, client: httpx.Client) -> str:
        response = client.post(
            f"{self.gateway}/api/auth/login",
            json={"username": self.username, "password": self.password},
        )
        if response.status_code >= 400:
            raise RuntimeError(f"海关登录失败：HTTP {response.status_code} {_safe_body(response)}")
        token = str(response.json().get("token") or "")
        if not token:
            raise RuntimeError("海关登录没有返回 token")
        return token

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
            token = self._token(client)
            response = client.get(
                f"{self.gateway}{path}",
                params=params,
                headers=_headers(token),
            )
        if response.status_code >= 400:
            raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
        body = response.json()
        if not isinstance(body, dict):
            raise RuntimeError("海关后台返回的不是 JSON 对象")
        return body

    def list_cases(self, limit: int = 30) -> list[dict[str, Any]]:
        body = self._get("/api/agent/cases", {"page_size": limit})
        items = body.get("items") if isinstance(body.get("items"), list) else []
        return [
            {
                "id": item.get("id"),
                "caseNo": item.get("case_no"),
                "title": item.get("title"),
                "stage": item.get("stage"),
                "status": item.get("status"),
                "createdAt": item.get("created_at"),
            }
            for item in items
            if isinstance(item, dict) and item.get("id") is not None
        ]

    def read_case(self, case_id: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        body = self._get(f"/api/agent/cases/{case_id}/messages", {"include_thinking": "false"})
        case = body.get("case") if isinstance(body.get("case"), dict) else {}
        messages = body.get("messages") if isinstance(body.get("messages"), list) else []
        return case, messages


def question_text(target_input: TargetInput) -> str:
    if target_input.query and target_input.query.strip():
        return target_input.query.strip()
    parts = [
        message.content.strip()
        for message in target_input.messages
        if message.role == "user" and message.content.strip()
    ]
    return "\n".join(parts)


def observation_from_turn(
    turn: CustomsTurn,
    *,
    case_id: str,
    source: str = "customs-run",
) -> TargetObservation:
    resolved_case_id = turn.case_id or case_id
    tool_calls: list[ToolCallRecord] = []
    steps: list[AgentStep] = []
    spans: list[Span] = []
    tool_sequence = 0
    for index, log in enumerate(turn.logs):
        content = str(log.get("content") or "").strip()
        log_type = str(log.get("log_type") or "info")
        category = str(log.get("category") or "")
        detail = _public_detail(log.get("detail"))
        started = _time(log.get("created_at"))
        failed = log_type == "error" or detail.get("status") in {"error", "failed"}
        status = "ERROR" if failed else "OK"
        step_type, span_type = _kinds(log_type)
        tool_call_id = None
        if log_type == "tool":
            tool_call_id = str(log.get("id") or f"tool-{tool_sequence}")
            tool_calls.append(
                ToolCallRecord(
                    tool_call_id=tool_call_id,
                    sequence_no=tool_sequence,
                    tool_name=_tool_name(detail, category),
                    arguments=detail,
                    status="ERROR" if status == "ERROR" else "OK",
                )
            )
            tool_sequence += 1
        attributes = {"category": category, "logType": log_type}
        if log.get("id") is not None:
            attributes["logId"] = str(log["id"])
        span = Span(
            span_type=span_type,
            name=(content or log_type)[:120],
            status="ERROR" if status == "ERROR" else "OK",
            attributes=attributes,
            **({"started_at": started} if started else {}),
        )
        spans.append(span)
        steps.append(
            AgentStep(
                sequence_no=index,
                step_type=step_type,
                span_id=span.span_id,
                tool_call_id=tool_call_id,
                status="ERROR" if status == "ERROR" else "OK",
                content=content or None,
                data=detail,
                **({"started_at": started} if started else {}),
            )
        )
    if turn.answer:
        spans.append(
            Span(
                span_type="AGENT",
                name="最终回复",
                attributes={"caseId": resolved_case_id},
            )
        )
        steps.append(
            AgentStep(
                sequence_no=len(steps),
                step_type="FINAL",
                content=turn.answer,
                data={"caseId": resolved_case_id},
            )
        )
    trace = Trace(
        external_trace_id=resolved_case_id or None,
        trace_schema="CUSTOM",
        spans=spans,
        status="ERROR" if turn.error and not turn.answer else "OK",
    )
    if turn.error and not turn.answer:
        return TargetObservation(
            status=ExecutionStatus.TARGET_FAILED,
            output={"caseId": resolved_case_id} if resolved_case_id else None,
            tool_calls=tool_calls,
            agent_steps=steps,
            trace=trace,
            error=ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="CUSTOMS_AGENT_ERROR",
                message=turn.error[:500],
            ),
            counts_as_task_failure=True,
            finish_reason=FinishReason.TARGET_ERROR,
            tool_calls_collected=True,
            trace_collected=True,
        )
    if not turn.answer:
        return TargetObservation(
            status=ExecutionStatus.TARGET_FAILED,
            output={"caseId": resolved_case_id} if resolved_case_id else None,
            tool_calls=tool_calls,
            agent_steps=steps,
            trace=trace,
            error=ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="CUSTOMS_EMPTY_ANSWER",
                message="海关后台没有返回回答",
            ),
            counts_as_task_failure=True,
            finish_reason=FinishReason.TARGET_ERROR,
            tool_calls_collected=True,
            trace_collected=True,
        )
    return TargetObservation(
        status=ExecutionStatus.SUCCEEDED,
        output={"answer": turn.answer, "caseId": resolved_case_id, "source": source},
        messages=[ChatMessage(role="assistant", content=turn.answer)],
        tool_calls=tool_calls,
        agent_steps=steps,
        trace=trace,
        usage=Usage(),
        finish_reason=FinishReason.COMPLETED,
        tool_calls_collected=True,
        trace_collected=True,
    )


class CustomsGatewayAdapter:
    name = "customs-gateway"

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
        if not config.get("gateway_url"):
            errors.append("gateway_url is required")
        for key in ("username_secret_ref", "password_secret_ref"):
            ref = str(config.get(key) or "")
            if not ref.startswith(("env://", "secret://")):
                errors.append(f"{key} must be an env:// or secret:// reference")
        mode = str(config.get("agent_execution_mode", "")).upper()
        if mode not in {"MOCK", "TEST", "SANDBOX"}:
            errors.append("agent_execution_mode must be MOCK, TEST, or SANDBOX")
        return errors

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        config = request.target_version.adapter_config
        problems = self.validate_config(config)
        if problems:
            return _failed("CUSTOMS_CONFIG", "；".join(problems))
        gateway = str(config["gateway_url"]).rstrip("/")
        try:
            self.policy.validate(gateway, config)
        except ValueError as exc:
            return _failed("CUSTOMS_ENDPOINT_BLOCKED", str(exc))
        imported_case = request.target_input.options.get("customsCaseId")
        question = question_text(request.target_input)
        if not question and imported_case is None:
            return _failed("CUSTOMS_QUESTION_MISSING", "这条用例没有可以发给海关后台的问题")
        try:
            username = self.secret_resolver.resolve(str(config["username_secret_ref"]))
            password = self.secret_resolver.resolve(str(config["password_secret_ref"]))
        except (KeyError, ValueError) as exc:
            return _failed(
                "CUSTOMS_SECRET_MISSING",
                "Worker 没有海关账号。请在 Worker 环境配置 "
                f"{config['username_secret_ref']} 和 {config['password_secret_ref']}。"
                f" 原因：{exc}",
            )
        timeout = httpx.Timeout(runtime.timeout_seconds)
        client = self.client or httpx.AsyncClient(timeout=timeout, follow_redirects=False)
        owns_client = self.client is None
        try:
            login = await _post_json(
                client,
                f"{gateway}/api/auth/login",
                {"username": username, "password": password},
                "",
            )
            token = str(login.get("token") or "")
            if not token:
                return _failed("CUSTOMS_LOGIN", "海关登录没有返回 token")
            if imported_case is not None:
                history = await _get_json(
                    client,
                    f"{gateway}/api/agent/cases/{imported_case}/messages",
                    {"include_thinking": "false"},
                    token,
                )
                messages = history.get("messages")
                turn = turn_from_messages(
                    messages if isinstance(messages, list) else [],
                    case_id=str(imported_case),
                )
                return observation_from_turn(
                    turn,
                    case_id=str(imported_case),
                    source="customs-import",
                )
            created = await _post_json(
                client,
                f"{gateway}/api/agent/cases",
                {"title": "EvalHub评测"},
                token,
            )
            case_id = created.get("id")
            if case_id is None:
                return _failed("CUSTOMS_CASE", "海关后台没有返回会话编号")
            stream = await _post_text(
                client,
                f"{gateway}/api/agent/cases/{case_id}/chat",
                {"user_message": question, "deep_thinking": False},
                token,
            )
        except httpx.HTTPError as exc:
            return _failed("CUSTOMS_HTTP", f"调用海关后台失败：{type(exc).__name__}")
        except RuntimeError as exc:
            return _failed("CUSTOMS_HTTP", str(exc))
        finally:
            if owns_client:
                await client.aclose()
        return observation_from_turn(parse_customs_sse(stream), case_id=str(case_id))


def _kinds(log_type: str) -> tuple[str, str]:
    if log_type == "tool":
        return "TOOL", "TOOL"
    if log_type == "thinking":
        return "LLM", "LLM"
    if log_type == "error":
        return "ERROR", "AGENT"
    return "PLAN", "AGENT"


def _tool_name(detail: dict[str, Any], category: str) -> str:
    for key in ("tool", "name", "field"):
        value = detail.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:120]
    return category.strip()[:120] or "customs-tool"


def _public_detail(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key, item in value.items():
        if str(key).lower() in _HIDDEN_DETAIL_KEYS:
            continue
        if isinstance(item, str):
            cleaned[key] = item[:500]
        elif isinstance(item, (int, float, bool)) or item is None:
            cleaned[key] = item
    return cleaned


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _failed(code: str, message: str) -> TargetObservation:
    return TargetObservation(
        status=ExecutionStatus.TARGET_FAILED,
        error=ErrorInfo(
            error_class=ErrorClass.TARGET_EXECUTION,
            code=code,
            message=message[:500],
        ),
        counts_as_task_failure=True,
        finish_reason=FinishReason.TARGET_ERROR,
    )


async def _post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    token: str,
) -> dict[str, Any]:
    response = await client.post(url, json=payload, headers=_headers(token))
    if response.status_code >= 400:
        raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
    body = response.json()
    if not isinstance(body, dict):
        raise RuntimeError("海关后台返回的不是 JSON 对象")
    return body


async def _get_json(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, Any],
    token: str,
) -> dict[str, Any]:
    response = await client.get(url, params=params, headers=_headers(token))
    if response.status_code >= 400:
        raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
    body = response.json()
    if not isinstance(body, dict):
        raise RuntimeError("海关后台返回的不是 JSON 对象")
    return body


async def _post_text(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    token: str,
) -> str:
    headers = _headers(token)
    headers["Accept"] = "text/event-stream"
    response = await client.post(url, json=payload, headers=headers)
    if response.status_code >= 400:
        raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
    return response.text


def _headers(token: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _safe_body(response: httpx.Response) -> str:
    text = " ".join(response.text.split())
    return text[:180] or response.reason_phrase
