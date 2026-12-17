from __future__ import annotations

import json

import httpx
import pytest

from evalhub.adapters.electric import (
    ElectricKbAdapter,
    electric_kb_ids,
    login_access_token,
    login_failure_message,
)
from evalhub.adapters.http import EndpointPolicy
from evalhub.domain.models import ExecutionStatus, TargetInput, TargetVersion
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


class _Resolver:
    def resolve(self, secret_ref: str) -> str:
        if secret_ref == "env://ELECTRIC_KB_USERNAME":
            return "demo-user"
        if secret_ref == "env://ELECTRIC_KB_PASSWORD":
            return "demo-secret"
        raise KeyError(secret_ref)


def test_login_token_comes_from_the_nested_access_token() -> None:
    payload = {
        "code": 0,
        "message": "success",
        "data": {"token": {"access_token": "session-token", "refresh_token": "refresh"}},
    }
    assert login_access_token(payload) == "session-token"
    assert login_access_token({"token": "session-token"}) == ""
    assert login_failure_message({"code": 401, "message": "账号或密码错误"}, 401) == (
        "账号或密码错误"
    )


def test_electric_kb_ids_are_required_and_deduplicated() -> None:
    assert electric_kb_ids([" kb-1 ", "kb-1", "kb-2"]) == ["kb-1", "kb-2"]
    with pytest.raises(ValueError, match="kb_ids"):
        electric_kb_ids([])
    with pytest.raises(ValueError, match="kb_ids"):
        electric_kb_ids("kb-1")


@pytest.mark.asyncio
async def test_execute_logs_in_opens_a_conversation_and_asks_the_question() -> None:
    seen: list[tuple[str, str, dict, str]] = []
    patched_title = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal patched_title
        payload = json.loads(request.content.decode() or "{}")
        seen.append(
            (
                request.method,
                request.url.path,
                payload,
                request.headers.get("authorization", ""),
            )
        )
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "message": "success",
                    "data": {"token": {"access_token": "session-token"}},
                },
            )
        if request.url.path.endswith("/conversations/"):
            return httpx.Response(200, json={"code": 0, "data": {"id": "conv-1"}})
        if request.method == "PATCH":
            patched_title = str(payload.get("title") or "")
            return httpx.Response(
                200,
                json={"code": 0, "data": {"id": "conv-1", "kb_ids": ["kb-1"]}},
            )
        if request.url.path.endswith("/conversations/search"):
            return httpx.Response(
                200,
                json={"code": 0, "data": [{"id": "conv-1", "title": patched_title}]},
            )
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "answer": "绝缘电阻应大于规定值",
                    "chunks": [
                        {
                            "id": "chunk-1",
                            "document_id": "ragflow-doc",
                            "local_doc_id": "doc-1",
                            "document_name": "绝缘电阻测试规程.pdf",
                            "similarity": 0.8,
                            "term_similarity": 0.2,
                            "vector_similarity": 0.9,
                            "local_kb_id": "kb-1",
                            "positions": [[1, 2, 3]],
                            "content": "绝缘电阻" * 160,
                        }
                    ],
                },
            },
        )

    adapter = ElectricKbAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"}), allow_private_networks=True),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        claim_verify_delay_seconds=0,
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="electric-kb",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:9000",
                    "username_secret_ref": "env://ELECTRIC_KB_USERNAME",
                    "password_secret_ref": "env://ELECTRIC_KB_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                    "allowed_hosts": ["127.0.0.1"],
                    "kb_ids": ["kb-1"],
                    "document_version": "1",
                },
            ),
            target_input=TargetInput(
                query="绝缘电阻怎么测",
                options={"expected": {"answer": "不应发给电气系统"}},
            ),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.SUCCEEDED
    assert observation.output == {
        "answer": "绝缘电阻应大于规定值",
        "conversationId": "conv-1",
        "source": "electric-kb",
    }
    assert seen[0][0:2] == ("POST", "/application/knowledge/api/v1/auth/login")
    assert seen[0][2] == {"username": "demo-user", "password": "demo-secret"}
    assert seen[0][3] == ""
    assert seen[1][0:2] == ("POST", "/application/knowledge/api/v1/conversations/")
    assert seen[1][3] == "Bearer session-token"
    assert seen[2][0:2] == ("PATCH", "/application/knowledge/api/v1/conversations/conv-1")
    assert seen[2][2]["kb_ids"] == ["kb-1"]
    assert seen[2][2]["title"] == "EvalHub run trial attempt"
    assert seen[2][3] == "Bearer session-token"
    assert seen[3][0:2] == ("GET", "/application/knowledge/api/v1/conversations/search")
    assert seen[4][0:2] == ("POST", "/application/knowledge/api/v1/chat/completions")
    assert seen[4][2] == {"conversation_id": "conv-1", "question": "绝缘电阻怎么测"}
    assert "expected" not in json.dumps(seen, ensure_ascii=False)
    dumped = observation.model_dump(mode="json")
    assert "session-token" not in json.dumps(dumped)
    assert "demo-secret" not in json.dumps(dumped)
    assert observation.retrieval is not None
    item = observation.retrieval.items[0]
    assert item.document_id == "doc-1"
    assert item.document_version == "1"
    assert item.chunk_id == "chunk-1"
    assert item.score == 0.8
    assert item.content == "绝缘电阻" * 160
    assert item.metadata["documentName"] == "绝缘电阻测试规程.pdf"
    assert item.metadata["kbId"] == "kb-1"
    assert item.metadata["positions"] == [[1, 2, 3]]
    login, conversation, binding, answer = observation.trace.spans
    assert [span.name for span in observation.trace.spans] == [
        "登录",
        "新建会话",
        "绑定知识库",
        "知识问答",
    ]
    assert login.ended_at <= conversation.started_at <= conversation.ended_at
    assert binding.ended_at <= answer.started_at
    assert login.attributes["output"] == {"result": "已登录"}
    assert conversation.attributes["output"] == {"conversationId": "conv-1"}
    assert binding.attributes["output"] == {"kbIds": ["kb-1"], "exclusive": True}
    assert answer.attributes["input"] == {"question": "绝缘电阻怎么测"}
    assert answer.attributes["output"]["chunkCount"] == 1
    assert answer.attributes["output"]["chunks"][0]["documentId"] == "doc-1"
    assert answer.attributes["output"]["chunks"][0]["score"] == 0.8


@pytest.mark.asyncio
async def test_empty_chunk_list_is_a_collected_empty_retrieval() -> None:
    patched_title = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal patched_title
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(
                200,
                json={"code": 0, "data": {"token": {"access_token": "token"}}},
            )
        if request.url.path.endswith("/conversations/"):
            return httpx.Response(200, json={"code": 0, "data": {"id": "conv-1"}})
        if request.method == "PATCH":
            patched_title = str(
                json.loads(request.content.decode() or "{}").get("title") or ""
            )
            return httpx.Response(
                200,
                json={"code": 0, "data": {"id": "conv-1", "kb_ids": ["kb-1"]}},
            )
        if request.url.path.endswith("/conversations/search"):
            return httpx.Response(
                200,
                json={"code": 0, "data": [{"id": "conv-1", "title": patched_title}]},
            )
        return httpx.Response(
            200,
            json={"code": 0, "data": {"answer": "未找到相关资料", "chunks": []}},
        )

    adapter = ElectricKbAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"}), allow_private_networks=True),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        claim_verify_delay_seconds=0,
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="electric-kb",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:9000",
                    "username_secret_ref": "env://ELECTRIC_KB_USERNAME",
                    "password_secret_ref": "env://ELECTRIC_KB_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                    "allowed_hosts": ["127.0.0.1"],
                    "kb_ids": ["kb-1"],
                    "document_version": "1",
                },
            ),
            target_input=TargetInput(query="不存在的问题"),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.SUCCEEDED
    assert observation.retrieval is not None
    assert observation.retrieval.items == []


@pytest.mark.asyncio
async def test_failed_kb_binding_does_not_ask_the_question() -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(
                200,
                json={"code": 0, "data": {"token": {"access_token": "token"}}},
            )
        if request.url.path.endswith("/conversations/"):
            return httpx.Response(200, json={"code": 0, "data": {"id": "conv-1"}})
        if request.method == "PATCH":
            return httpx.Response(
                200,
                json={"code": 403, "message": "无权使用该知识库"},
            )
        return httpx.Response(200, json={"code": 0, "data": {"answer": "不应调用"}})

    adapter = ElectricKbAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"}), allow_private_networks=True),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="electric-kb",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:9000",
                    "username_secret_ref": "env://ELECTRIC_KB_USERNAME",
                    "password_secret_ref": "env://ELECTRIC_KB_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                    "allowed_hosts": ["127.0.0.1"],
                    "kb_ids": ["kb-1"],
                    "document_version": "1",
                },
            ),
            target_input=TargetInput(query="绝缘电阻怎么测"),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.TARGET_FAILED
    assert observation.error.code == "ELECTRIC_KB_BIND"
    assert ("POST", "/application/knowledge/api/v1/chat/completions") not in seen
    assert observation.trace_collected is True
    assert observation.trace.status == "ERROR"
    assert [(span.name, span.status) for span in observation.trace.spans] == [
        ("登录", "OK"),
        ("新建会话", "OK"),
        ("绑定知识库", "ERROR"),
    ]
    assert observation.trace.spans[-1].attributes["output"] == {"error": "无权使用该知识库"}


@pytest.mark.asyncio
async def test_shared_conversation_is_replaced_before_asking_the_question() -> None:
    conversations = 0
    patched_titles: dict[str, str] = {}
    searches: list[str] = []
    chat_conversations: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal conversations
        payload = json.loads(request.content.decode() or "{}")
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(
                200,
                json={"code": 0, "data": {"token": {"access_token": "token"}}},
            )
        if request.url.path.endswith("/conversations/") and request.method == "POST":
            conversations += 1
            return httpx.Response(
                200,
                json={"code": 0, "data": {"id": f"conv-{conversations}"}},
            )
        if request.method == "PATCH":
            conversation_id = request.url.path.rsplit("/", 1)[-1]
            patched_titles[conversation_id] = str(payload.get("title") or "")
            if conversation_id == "conv-1":
                return httpx.Response(
                    200,
                    json={
                        "code": 0,
                        "data": {
                            "id": conversation_id,
                            "title": payload.get("title"),
                            "kb_ids": ["kb-1"],
                        },
                    },
                )
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "id": conversation_id,
                        "title": payload["title"],
                        "kb_ids": ["kb-1"],
                    },
                },
            )
        if request.url.path.endswith("/conversations/search"):
            query = request.url.params["q"]
            searches.append(query)
            if query == patched_titles.get("conv-1"):
                patched_titles["conv-1"] = "另一个 Trial"
                return httpx.Response(
                    200,
                    json={"code": 0, "data": [{"id": "conv-1", "title": "另一个 Trial"}]},
                )
            return httpx.Response(
                200,
                json={"code": 0, "data": [{"id": "conv-2", "title": query}]},
            )
        chat_conversations.append(str(payload.get("conversation_id")))
        return httpx.Response(
            200,
            json={"code": 0, "data": {"answer": "回答", "chunks": []}},
        )

    adapter = ElectricKbAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"}), allow_private_networks=True),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        claim_verify_delay_seconds=0,
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run-1",
            trial_id="trial-1",
            attempt_id="attempt-1",
            target_version=TargetVersion(
                version=1,
                adapter_name="electric-kb",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:9000",
                    "username_secret_ref": "env://ELECTRIC_KB_USERNAME",
                    "password_secret_ref": "env://ELECTRIC_KB_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                    "allowed_hosts": ["127.0.0.1"],
                    "kb_ids": ["kb-1"],
                    "document_version": "1",
                },
            ),
            target_input=TargetInput(query="绝缘电阻怎么测"),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.SUCCEEDED
    assert observation.output["conversationId"] == "conv-2"
    assert chat_conversations == ["conv-2"]
    assert conversations == 2
    assert len(searches) == 2
    assert patched_titles["conv-1"] != patched_titles["conv-2"]


@pytest.mark.asyncio
async def test_missing_document_version_fails_closed() -> None:
    patched_title = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal patched_title
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(
                200,
                json={"code": 0, "data": {"token": {"access_token": "token"}}},
            )
        if request.url.path.endswith("/conversations/"):
            return httpx.Response(200, json={"code": 0, "data": {"id": "conv-1"}})
        if request.method == "PATCH":
            patched_title = str(
                json.loads(request.content.decode() or "{}").get("title") or ""
            )
            return httpx.Response(
                200,
                json={"code": 0, "data": {"id": "conv-1", "kb_ids": ["kb-1"]}},
            )
        if request.url.path.endswith("/conversations/search"):
            return httpx.Response(
                200,
                json={"code": 0, "data": [{"id": "conv-1", "title": patched_title}]},
            )
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "answer": "回答",
                    "chunks": [{"id": "c1", "local_doc_id": "doc-1", "content": "正文"}],
                },
            },
        )

    adapter = ElectricKbAdapter(
        policy=EndpointPolicy(allowed_hosts=frozenset({"127.0.0.1"}), allow_private_networks=True),
        secret_resolver=_Resolver(),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        claim_verify_delay_seconds=0,
    )
    observation = await adapter.execute(
        TargetExecutionRequest(
            run_id="run",
            trial_id="trial",
            attempt_id="attempt",
            target_version=TargetVersion(
                version=1,
                adapter_name="electric-kb",
                adapter_config={
                    "gateway_url": "http://127.0.0.1:9000",
                    "username_secret_ref": "env://ELECTRIC_KB_USERNAME",
                    "password_secret_ref": "env://ELECTRIC_KB_PASSWORD",
                    "agent_execution_mode": "TEST",
                    "allow_private_networks": True,
                    "allowed_hosts": ["127.0.0.1"],
                    "kb_ids": ["kb-1"],
                },
            ),
            target_input=TargetInput(query="绝缘电阻怎么测"),
        ),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.status == ExecutionStatus.TARGET_FAILED
    assert observation.error.code == "ELECTRIC_RETRIEVAL_SHAPE"
