"""Electric knowledge-base target.

Login and chat use the knowledge application's own API. The access token stays
in the HTTP client and is not written into the trace. Gold answers are not sent.
"""

from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import quote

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
        claim_verify_delay_seconds: float = 0.5,
    ) -> None:
        if claim_verify_delay_seconds < 0:
            raise ValueError("claim_verify_delay_seconds must be non-negative")
        self.policy = policy
        self.secret_resolver = secret_resolver
        self.client = client
        self.claim_verify_delay_seconds = claim_verify_delay_seconds

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        errors = []
        if not str(config.get("gateway_url") or "").strip():
            errors.append("gateway_url is required")
        try:
            electric_kb_ids(config.get("kb_ids"))
        except ValueError as exc:
            errors.append(str(exc))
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
        try:
            max_response_bytes = int(config.get("max_response_bytes", 2_000_000))
        except (TypeError, ValueError):
            return _failed("ELECTRIC_CONFIG", "max_response_bytes must be an integer")
        if max_response_bytes < 1:
            return _failed("ELECTRIC_CONFIG", "max_response_bytes must be positive")
        kb_ids = electric_kb_ids(config["kb_ids"])
        configured_version = str(config.get("document_version") or "").strip()
        steps = _Steps()
        conversation_id = ""

        def failed(code: str, message: str) -> TargetObservation:
            steps.fail(message)
            return _failed(code, message, steps.trace(conversation_id or None))

        try:
            steps.begin("HTTP", "登录", _LOGIN_PATH)
            try:
                login = await _request_json(
                    client,
                    "POST",
                    f"{gateway}{_LOGIN_PATH}",
                    {"username": username, "password": password},
                    "",
                    max_response_bytes,
                )
            except RuntimeError as exc:
                return failed("ELECTRIC_LOGIN", str(exc))
            access_token = login_access_token(login)
            if not access_token:
                return failed("ELECTRIC_LOGIN", login_failure_message(login, 200))
            steps.done({"result": "已登录"})
            claim_title = _conversation_title(request)
            for attempt in range(1, 4):
                steps.begin("HTTP", "新建会话", _CONVERSATION_PATH, {"attempt": attempt})
                try:
                    created = await _request_json(
                        client,
                        "POST",
                        f"{gateway}{_CONVERSATION_PATH}",
                        {},
                        access_token,
                        max_response_bytes,
                    )
                except RuntimeError as exc:
                    return failed("ELECTRIC_CONVERSATION", str(exc))
                candidate_id = _conversation_id(created)
                if not candidate_id:
                    return failed(
                        "ELECTRIC_CONVERSATION",
                        _envelope_message(created, "电气知识库没有返回会话编号"),
                    )
                steps.done({"conversationId": candidate_id})
                steps.begin(
                    "HTTP",
                    "绑定知识库",
                    f"{_CONVERSATION_PATH}{candidate_id}",
                    {"kbIds": kb_ids, "title": claim_title},
                )
                try:
                    bound = await _request_json(
                        client,
                        "PATCH",
                        f"{gateway}{_CONVERSATION_PATH}{candidate_id}",
                        {"kb_ids": kb_ids, "title": claim_title},
                        access_token,
                        max_response_bytes,
                    )
                except RuntimeError as exc:
                    return failed("ELECTRIC_KB_BIND", str(exc))
                bound_data = _data(bound)
                returned_kb_ids = bound_data.get("kb_ids")
                if (
                    not bound_data
                    or not isinstance(returned_kb_ids, list)
                    or {str(item) for item in returned_kb_ids} != set(kb_ids)
                ):
                    return failed(
                        "ELECTRIC_KB_BIND",
                        _envelope_message(bound, "电气知识库没有确认知识库绑定"),
                    )
                if self.claim_verify_delay_seconds:
                    await asyncio.sleep(self.claim_verify_delay_seconds)
                search_url = (
                    f"{gateway}{_CONVERSATION_PATH}search"
                    f"?q={quote(claim_title, safe='')}"
                )
                try:
                    searched = await _request_json(
                        client,
                        "GET",
                        search_url,
                        None,
                        access_token,
                        max_response_bytes,
                    )
                except RuntimeError as exc:
                    return failed("ELECTRIC_CONVERSATION", str(exc))
                exclusive = any(
                    isinstance(hit, dict)
                    and str(hit.get("id") or "") == candidate_id
                    and hit.get("title") == claim_title
                    for hit in _data_list(searched)
                )
                steps.done({"kbIds": returned_kb_ids, "exclusive": exclusive})
                if exclusive:
                    conversation_id = candidate_id
                    break
            if not conversation_id:
                steps.begin("HTTP", "确认独占会话", f"{_CONVERSATION_PATH}search")
                return failed(
                    "ELECTRIC_CONVERSATION",
                    "无法为本次 Trial 获取独占的电气知识库会话",
                )
            steps.begin("RETRIEVER", "知识问答", _COMPLETION_PATH, {"question": question[:500]})
            try:
                answered = await _request_json(
                    client,
                    "POST",
                    f"{gateway}{_COMPLETION_PATH}",
                    {"conversation_id": conversation_id, "question": question},
                    access_token,
                    max_response_bytes,
                )
            except RuntimeError as exc:
                return failed("ELECTRIC_HTTP", str(exc))
        finally:
            if owns_client:
                await client.aclose()
        data = _data(answered)
        answer = data.get("answer")
        if not isinstance(answer, str):
            return failed("ELECTRIC_ANSWER_MISSING", "电气知识库没有返回回答")
        raw_chunks = data.get("chunks")
        retrieval = None
        if raw_chunks is not None:
            if not isinstance(raw_chunks, list):
                return failed("ELECTRIC_RETRIEVAL_SHAPE", "chunks must be a list")
            try:
                items = _references(raw_chunks, configured_version)
            except ValueError as exc:
                return failed("ELECTRIC_RETRIEVAL_SHAPE", str(exc))
            retrieval = RetrievalObservation(items=items, top_k=len(items) or None)
        steps.done(
            {
                "answer": answer[:4000],
                "chunkCount": len(raw_chunks) if isinstance(raw_chunks, list) else None,
                "chunks": _chunk_summaries(raw_chunks),
            }
        )
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={
                "answer": answer,
                "conversationId": conversation_id,
                "source": "electric-kb",
            },
            messages=[ChatMessage(role="assistant", content=answer)],
            retrieval=retrieval,
            trace=steps.trace(conversation_id),
            usage=Usage(),
            finish_reason=FinishReason.COMPLETED,
            trace_collected=True,
        )


def electric_kb_ids(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        raise ValueError("kb_ids must be a non-empty list of knowledge-base ids")
    ids: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("kb_ids must contain only non-empty strings")
        cleaned = item.strip()
        if cleaned not in seen:
            ids.append(cleaned)
            seen.add(cleaned)
    if not ids:
        raise ValueError("kb_ids must be a non-empty list of knowledge-base ids")
    return ids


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


def _data_list(payload: Any) -> list[Any]:
    if not isinstance(payload, dict) or payload.get("code") not in (0, "0"):
        return []
    data = payload.get("data")
    return data if isinstance(data, list) else []


def _conversation_id(payload: dict[str, Any]) -> str:
    conversation_id = _data(payload).get("id")
    if conversation_id is None:
        return ""
    return str(conversation_id).strip()


def _conversation_title(request: TargetExecutionRequest) -> str:
    return f"EvalHub {request.run_id} {request.trial_id} {request.attempt_id}"[:128]


def _references(chunks: list[Any], configured_version: str) -> list[RetrievalItem]:
    items: list[RetrievalItem] = []
    for index, chunk in enumerate(chunks, start=1):
        if not isinstance(chunk, dict):
            raise ValueError("each retrieval chunk must be an object")
        document_id = str(
            chunk.get("local_doc_id")
            or chunk.get("local_document_id")
            or chunk.get("document_id")
            or chunk.get("doc_id")
            or ""
        ).strip()
        if not document_id:
            raise ValueError("retrieval chunk is missing a document id")
        document_version = str(
            chunk.get("document_version")
            or chunk.get("documentVersion")
            or configured_version
            or ""
        ).strip()
        if not document_version:
            raise ValueError("retrieval chunk is missing a document version")
        raw_id = chunk.get("id")
        chunk_id = str(raw_id).strip() if raw_id is not None else ""
        content = chunk.get("content")
        metadata: dict[str, Any] = {}
        document_name = chunk.get("document_name")
        if isinstance(document_name, str) and document_name.strip():
            metadata["documentName"] = document_name.strip()
        local_kb_id = chunk.get("local_kb_id")
        if isinstance(local_kb_id, str) and local_kb_id.strip():
            metadata["kbId"] = local_kb_id.strip()
        positions = chunk.get("positions")
        if isinstance(positions, list):
            metadata["positions"] = positions
        for source_key, target_key in (
            ("term_similarity", "termSimilarity"),
            ("vector_similarity", "vectorSimilarity"),
        ):
            value = _number(chunk.get(source_key))
            if value is not None:
                metadata[target_key] = value
        score = _number(chunk.get("similarity"))
        if score is None:
            score = _number(chunk.get("score"))
        items.append(
            RetrievalItem(
                item_id=chunk_id or f"chunk-{index}",
                document_id=document_id,
                document_version=document_version,
                chunk_id=chunk_id or None,
                content=content if isinstance(content, str) else None,
                rank=index,
                score=score,
                metadata=metadata,
            )
        )
    return items


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _chunk_summaries(chunks: Any) -> list[dict[str, Any]]:
    if not isinstance(chunks, list):
        return []
    rows = []
    for chunk in chunks[:8]:
        if not isinstance(chunk, dict):
            continue
        content = chunk.get("content")
        score = _number(chunk.get("similarity"))
        if score is None:
            score = _number(chunk.get("score"))
        rows.append(
            {
                "chunkId": chunk.get("id"),
                "documentId": chunk.get("local_doc_id")
                or chunk.get("local_document_id")
                or chunk.get("document_id")
                or chunk.get("doc_id"),
                "documentName": chunk.get("document_name") or chunk.get("docnm_kwd"),
                "score": score,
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


async def _request_json(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    payload: dict[str, Any] | None,
    token: str,
    max_response_bytes: int,
) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request_kwargs: dict[str, Any] = {"headers": headers}
    if payload is not None:
        request_kwargs["json"] = payload
    response = await client.request(method, url, **request_kwargs)
    if len(response.content) > max_response_bytes:
        raise RuntimeError("电气知识库响应超过配置的字节上限")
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
