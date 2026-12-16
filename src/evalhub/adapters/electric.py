"""Electric knowledge-base target.

Login and chat use the knowledge application's own API. The access token stays
in the HTTP client and is not written into the trace. Gold answers are not sent.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from evalhub.adapters.http import EndpointPolicy
from evalhub.domain.models import (
    ChatMessage,
    ErrorClass,
    ErrorInfo,
    ExecutionStatus,
    FinishReason,
    RetrievalItem,
    RetrievalObservation,
    Span,
    TargetInput,
    TargetObservation,
    Trace,
    Usage,
)
from evalhub.protocols.core import SecretResolver, TargetExecutionRequest, TargetRuntime

API_PREFIX = "/application/knowledge/api/v1"
_LOGIN_PATH = f"{API_PREFIX}/auth/login"
_CONVERSATION_PATH = f"{API_PREFIX}/conversations/"
_COMPLETION_PATH = f"{API_PREFIX}/chat/completions"


class ElectricKbAdapter:
    name = "electric-kb"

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
        if not str(config.get("gateway_url") or "").strip():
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
            return _failed("ELECTRIC_CONFIG", "；".join(problems))
        gateway = str(config["gateway_url"]).rstrip("/")
        try:
            self.policy.validate(gateway, config)
        except ValueError as exc:
            return _failed("ELECTRIC_ENDPOINT_BLOCKED", str(exc))
        question = _question(request.target_input)
        if not question:
            return _failed("ELECTRIC_QUESTION_MISSING", "这条用例没有可以发给电气知识库的问题")
        try:
            username = self.secret_resolver.resolve(str(config["username_secret_ref"]))
            password = self.secret_resolver.resolve(str(config["password_secret_ref"]))
        except (KeyError, ValueError) as exc:
            return _failed(
                "ELECTRIC_SECRET_MISSING",
                "Worker 没有电气知识库账号。请配置 "
                f"{config['username_secret_ref']} 和 {config['password_secret_ref']}。"
                f" 原因：{exc}",
            )
        timeout = httpx.Timeout(runtime.timeout_seconds)
        client = self.client or httpx.AsyncClient(timeout=timeout, follow_redirects=False)
        owns_client = self.client is None
        started = _now()
        try:
            login = await _post_json(
                client,
                f"{gateway}{_LOGIN_PATH}",
                {"username": username, "password": password},
                "",
            )
            access_token = login_access_token(login)
            if not access_token:
                return _failed("ELECTRIC_LOGIN", login_failure_message(login, 200))
            created = await _post_json(client, f"{gateway}{_CONVERSATION_PATH}", {}, access_token)
            conversation_id = _conversation_id(created)
            if not conversation_id:
                return _failed(
                    "ELECTRIC_CONVERSATION",
                    _envelope_message(created, "电气知识库没有返回会话编号"),
                )
            answered = await _post_json(
                client,
                f"{gateway}{_COMPLETION_PATH}",
                {"conversation_id": conversation_id, "question": question},
                access_token,
            )
        except RuntimeError as exc:
            return _failed("ELECTRIC_HTTP", str(exc))
        finally:
            if owns_client:
                await client.aclose()
        data = _data(answered)
        answer = data.get("answer")
        if not isinstance(answer, str):
            return _failed("ELECTRIC_ANSWER_MISSING", "电气知识库没有返回回答")
        finished = _now()
        items = _references(data.get("chunks"))
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={
                "answer": answer,
                "conversationId": conversation_id,
                "source": "electric-kb",
            },
            messages=[ChatMessage(role="assistant", content=answer)],
            retrieval=(
                RetrievalObservation(items=items, top_k=len(items) or None) if items else None
            ),
            trace=Trace(
                external_trace_id=conversation_id,
                trace_schema="CUSTOM",
                spans=[
                    Span(
                        span_type="HTTP",
                        name="登录",
                        started_at=started,
                        ended_at=finished,
                        attributes={"path": _LOGIN_PATH},
                    ),
                    Span(
                        span_type="HTTP",
                        name="新建会话",
                        started_at=started,
                        ended_at=finished,
                        attributes={"path": _CONVERSATION_PATH, "conversationId": conversation_id},
                    ),
                    Span(
                        span_type="RETRIEVER",
                        name="知识问答",
                        started_at=started,
                        ended_at=finished,
                        attributes={"path": _COMPLETION_PATH, "question": question[:500]},
                    ),
                ],
            ),
            usage=Usage(),
            finish_reason=FinishReason.COMPLETED,
            trace_collected=True,
        )


def login_access_token(payload: Any) -> str:
    data = _data(payload)
    if not data:
        return ""
    token = data.get("token")
    if not isinstance(token, dict):
        return ""
    access_token = token.get("access_token")
    if not isinstance(access_token, str):
        return ""
    return access_token.strip()


def login_failure_message(payload: Any, http_status: int) -> str:
    fallback = "登录被拒绝" if http_status in {401, 403} else "登录没有返回令牌"
    return _envelope_message(payload, fallback)


def _envelope_message(payload: Any, fallback: str) -> str:
    if isinstance(payload, dict):
        message = str(payload.get("message") or "").strip()
        if message and message.casefold() != "success":
            return message[:200]
    return fallback


def _question(target_input: TargetInput) -> str:
    if target_input.query and target_input.query.strip():
        return target_input.query.strip()
    parts = [
        message.content.strip()
        for message in target_input.messages
        if message.role == "user" and message.content.strip()
    ]
    return "\n".join(parts)


def _data(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or payload.get("code") not in (0, "0"):
        return {}
    data = payload.get("data")
    return data if isinstance(data, dict) else {}


def _conversation_id(payload: dict[str, Any]) -> str:
    conversation_id = _data(payload).get("id")
    if conversation_id is None:
        return ""
    return str(conversation_id).strip()


def _references(chunks: Any) -> list[RetrievalItem]:
    if not isinstance(chunks, list):
        return []
    items = []
    for index, chunk in enumerate(chunks[:8], start=1):
        if not isinstance(chunk, dict):
            continue
        document_id = str(chunk.get("document_id") or chunk.get("doc_id") or "unknown")
        content = chunk.get("content")
        items.append(
            RetrievalItem(
                item_id=str(chunk.get("id") or f"chunk-{index}"),
                document_id=document_id,
                document_version="",
                chunk_id=str(chunk.get("id") or "") or None,
                content=content[:500] if isinstance(content, str) else None,
                rank=index,
                score=chunk.get("score") if isinstance(chunk.get("score"), int | float) else None,
            )
        )
    return items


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


def _now() -> datetime:
    return datetime.now(UTC)


async def _post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    token: str,
) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = await client.post(url, json=payload, headers=headers)
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code >= 400:
        detail = login_failure_message(body, response.status_code)
        raise RuntimeError(f"电气知识库返回 HTTP {response.status_code}：{detail}")
    if not isinstance(body, dict):
        raise RuntimeError("电气知识库返回的不是 JSON 对象")
    return body
