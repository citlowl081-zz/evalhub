"""Electric knowledge-base target.

Login and chat use the knowledge application's own API. The access token stays
in the HTTP client and is not written into the trace. Gold answers are not sent.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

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
        steps = _Steps()
        conversation_id = ""
        try:
            steps.begin("HTTP", "登录", _LOGIN_PATH)
            status, login = await _post_json(
                client,
                f"{gateway}{_LOGIN_PATH}",
                {"username": username, "password": password},
                "",
            )
            access_token = login_access_token(login)
            if not access_token:
                message = login_failure_message(login, status)
                steps.fail(message)
                return _failed("ELECTRIC_LOGIN", message, steps.trace(None))
            steps.done({"httpStatus": status, "result": "已登录"})
            steps.begin("HTTP", "新建会话", _CONVERSATION_PATH)
            status, created = await _post_json(
                client, f"{gateway}{_CONVERSATION_PATH}", {}, access_token
            )
            conversation_id = _conversation_id(created)
            if not conversation_id:
                message = _envelope_message(created, "电气知识库没有返回会话编号")
                steps.fail(message)
                return _failed("ELECTRIC_CONVERSATION", message, steps.trace(None))
            steps.done(
                {
                    "httpStatus": status,
                    "conversationId": conversation_id,
                    "kbIds": _data(created).get("kb_ids"),
                }
            )
            steps.begin("RETRIEVER", "知识问答", _COMPLETION_PATH, {"question": question[:500]})
            status, answered = await _post_json(
                client,
                f"{gateway}{_COMPLETION_PATH}",
                {"conversation_id": conversation_id, "question": question},
                access_token,
            )
        except RuntimeError as exc:
            steps.fail(str(exc))
            return _failed("ELECTRIC_HTTP", str(exc), steps.trace(conversation_id or None))
        finally:
            if owns_client:
                await client.aclose()
        data = _data(answered)
        answer = data.get("answer")
        if not isinstance(answer, str):
            steps.fail(_envelope_message(answered, "电气知识库没有返回回答"))
            return _failed(
                "ELECTRIC_ANSWER_MISSING", "电气知识库没有返回回答", steps.trace(conversation_id)
            )
        items = _references(data.get("chunks"))
        steps.done(
            {
                "httpStatus": status,
                "answer": answer[:4000],
                "chunkCount": len(items),
                "chunks": _chunk_summaries(data.get("chunks")),
            }
        )
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={
                "answer": answer,
                "conversationId": conversation_id,
                "source": "electric-kb",
                "citations": [
                    {
                        "chunkId": item.chunk_id,
                        "documentId": item.document_id,
                        "documentVersion": item.document_version,
                    }
                    for item in items
                    if item.chunk_id
                ],
            },
            messages=[ChatMessage(role="assistant", content=answer)],
            retrieval=(
                RetrievalObservation(items=items, top_k=len(items) or None) if items else None
            ),
            trace=steps.trace(conversation_id),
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


def _chunk_summaries(chunks: Any) -> list[dict[str, Any]]:
    if not isinstance(chunks, list):
        return []
    rows = []
    for chunk in chunks[:8]:
        if not isinstance(chunk, dict):
            continue
        content = chunk.get("content")
        score = chunk.get("score")
        rows.append(
            {
                "chunkId": chunk.get("id"),
                "documentId": chunk.get("document_id") or chunk.get("doc_id"),
                "documentName": chunk.get("document_name") or chunk.get("docnm_kwd"),
                "score": score if isinstance(score, int | float) else None,
                "content": content[:200] if isinstance(content, str) else None,
            }
        )
    return rows


class _Steps:
    """Each HTTP call gets its own span; secrets never enter the attributes."""

    def __init__(self) -> None:
        self.spans: list[Span] = []
        self._open: Span | None = None

    def begin(
        self,
        span_type: Literal["HTTP", "RETRIEVER"],
        name: str,
        path: str,
        input_value: dict[str, Any] | None = None,
    ) -> None:
        attributes: dict[str, Any] = {"path": path}
        if input_value is not None:
            attributes["input"] = input_value
        self._open = Span(span_type=span_type, name=name, attributes=attributes)

    def done(self, output: dict[str, Any]) -> None:
        self._close("OK", output)

    def fail(self, message: str) -> None:
        self._close("ERROR", {"error": message[:500]})

    def trace(self, conversation_id: str | None) -> Trace:
        failed = any(span.status == "ERROR" for span in self.spans)
        return Trace(
            external_trace_id=conversation_id,
            trace_schema="CUSTOM",
            spans=self.spans,
            status="ERROR" if failed else "OK",
        )

    def _close(self, status: Literal["OK", "ERROR"], output: dict[str, Any]) -> None:
        if self._open is None:
            return
        span = self._open.model_copy(
            update={
                "ended_at": _now(),
                "status": status,
                "attributes": {**self._open.attributes, "output": output},
            }
        )
        self.spans.append(span)
        self._open = None


def _failed(code: str, message: str, trace: Trace | None = None) -> TargetObservation:
    return TargetObservation(
        status=ExecutionStatus.TARGET_FAILED,
        error=ErrorInfo(
            error_class=ErrorClass.TARGET_EXECUTION,
            code=code,
            message=message[:500],
        ),
        counts_as_task_failure=True,
        finish_reason=FinishReason.TARGET_ERROR,
        trace=trace,
        trace_collected=trace is not None or None,
    )


def _now() -> datetime:
    return datetime.now(UTC)


async def _post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    token: str,
) -> tuple[int, dict[str, Any]]:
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
    return response.status_code, body
