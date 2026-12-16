from __future__ import annotations

import json

import httpx
import pytest

from evalhub.adapters.electric import (
    ElectricKbAdapter,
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


@pytest.mark.asyncio
async def test_execute_logs_in_opens_a_conversation_and_asks_the_question() -> None:
    seen: list[tuple[str, dict, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode() or "{}")
        seen.append((request.url.path, payload, request.headers.get("authorization", "")))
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
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "answer": "绝缘电阻应大于规定值",
                    "chunks": [
                        {"id": "c1", "document_id": "doc-1", "content": "绝缘电阻", "score": 0.8}
                    ],
                },
            },
        )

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
    assert seen[0][0] == "/application/knowledge/api/v1/auth/login"
    assert seen[0][1] == {"username": "demo-user", "password": "demo-secret"}
    assert seen[0][2] == ""
    assert seen[1][0] == "/application/knowledge/api/v1/conversations/"
    assert seen[1][2] == "Bearer session-token"
    assert seen[2][1] == {"conversation_id": "conv-1", "question": "绝缘电阻怎么测"}
    assert "expected" not in json.dumps(seen, ensure_ascii=False)
    dumped = observation.model_dump(mode="json")
    assert "session-token" not in json.dumps(dumped)
    assert "demo-secret" not in json.dumps(dumped)
    assert observation.retrieval is not None
    assert observation.retrieval.items[0].document_id == "doc-1"
