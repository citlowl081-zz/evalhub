from __future__ import annotations

import json

import httpx
import pytest

from evalhub.adapters.http import EndpointPolicy
from evalhub.config import Settings
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvaluatorVersion,
    ExecutionResult,
    ExecutionStatus,
    JudgeConfigVersion,
    JudgeRequest,
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
    RagExpected,
    RetrievalItem,
    RetrievalObservation,
    TargetInput,
    TestCase,
)
from evalhub.evaluators.judge_backed import FaithfulnessJudgeEvaluator
from evalhub.judges.openai_compatible import (
    EnvironmentSecretResolver,
    OpenAICompatibleJudgeProvider,
)
from evalhub.protocols.core import EvaluationRuntime
from evalhub.services.evalhub import EvalHubService
from evalhub.worker.factory import _create_judge_provider, evaluator_from_version


@pytest.mark.asyncio
async def test_judge_forwards_provider_request_params_and_keeps_local_keys() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"score": 1, "reason": "ok"}'}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    provider = OpenAICompatibleJudgeProvider(
        base_url="https://judge.example/v1",
        secret_ref="env://JUDGE_KEY",
        secret_resolver=EnvironmentSecretResolver({"env://JUDGE_KEY": "test-token"}),
        default_generation_params={
            "timeout_seconds": 120,
            "max_tokens": 2048,
            "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )

    response = await provider.invoke(
        JudgeRequest(
            prompt="score",
            response_schema={
                "type": "object",
                "required": ["score", "reason"],
                "properties": {
                    "score": {"type": "number"},
                    "reason": {"type": "string"},
                },
            },
            model="Qwen3.6-27B",
        ),
        EvaluationRuntime(),
    )

    assert response.status == "PARSED"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["max_tokens"] == 2048
    assert "timeout_seconds" not in body
    prompt = body["messages"][0]["content"]
    assert isinstance(prompt, str)
    assert "JSON Schema" in prompt
    assert '"required":["score","reason"]' in prompt
    await provider._client.aclose()


@pytest.mark.asyncio
async def test_judge_honors_explicit_private_network_policy() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"score": 1}'}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )
    )
    provider = OpenAICompatibleJudgeProvider(
        base_url="http://127.0.0.1:59090/v1",
        secret_ref="env://JUDGE_KEY",
        secret_resolver=EnvironmentSecretResolver(
            {"env://JUDGE_KEY": "test-token"}
        ),
        policy=EndpointPolicy(
            allowed_hosts=frozenset({"127.0.0.1"}),
            allow_private_networks=True,
        ),
        policy_config={"allow_private_networks": True},
        client=httpx.AsyncClient(transport=transport),
    )

    response = await provider.invoke(
        JudgeRequest(
            prompt="score",
            response_schema={
                "type": "object",
                "required": ["score"],
                "properties": {"score": {"type": "number"}},
            },
            model="judge",
        ),
        EvaluationRuntime(),
    )

    assert response.status == "PARSED"
    assert response.parsed == {"score": 1}
    await provider._client.aclose()


def test_evaluator_instance_keeps_frozen_version_identity() -> None:
    version = EvaluatorVersion(
        id="frozen-evaluator-version",
        name="recall_at_k",
        applies_to={CaseType.RAG},
        config={"top_k": 1},
    )

    evaluator = evaluator_from_version(version)

    assert evaluator.version is version
    assert evaluator.version.id == "frozen-evaluator-version"


@pytest.mark.asyncio
async def test_invalid_judge_json_becomes_judge_error_not_zero() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "not json"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            },
        )
    )
    provider = OpenAICompatibleJudgeProvider(
        base_url="https://judge.internal/v1",
        secret_ref="secret://judge",
        secret_resolver=EnvironmentSecretResolver({"secret://judge": "test-token"}),
        client=httpx.AsyncClient(transport=transport),
    )
    judge_config = JudgeConfigVersion(
        model="judge-model",
        prompt_template="answer={answer} claims={claims} contexts={contexts}",
        response_schema={
            "type": "object",
            "required": ["score", "reason", "supported_claims"],
            "properties": {
                "score": {"type": "number"},
                "reason": {"type": "string"},
                "supported_claims": {"type": "array"},
            },
        },
    )
    case = TestCase(
        case_key="rag",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="policy"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(answer_claims=["claim one"])
        ),
    )
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="policy"),
        output={"answer": "answer"},
        retrieval=RetrievalObservation(
            items=[
                RetrievalItem(
                    item_id="i1",
                    document_id="doc",
                    document_version="v1",
                    rank=1,
                    content="context",
                )
            ]
        ),
    )
    evaluator = FaithfulnessJudgeEvaluator(judge_config=judge_config)

    result = await evaluator.evaluate(
        case,
        execution,
        EvaluationRuntime(judge_provider=provider, timeout_seconds=5),
    )

    assert result.status.value == "JUDGE_ERROR"
    assert result.score.value.numeric is None
    assert result.error is not None
    await provider._client.aclose()


@pytest.mark.asyncio
async def test_judge_connection_reports_not_configured() -> None:
    config = JudgeConfigVersion(
        model="judge-model",
        prompt_template="answer={answer}",
        response_schema={"type": "object"},
    )

    class Repository:
        def get_judge_config(self, config_id: str) -> JudgeConfigVersion:
            assert config_id == config.id
            return config

    service = EvalHubService(
        Repository(),
        settings=Settings(judge_base_url=None),
    )

    result = await service.test_judge_connection(config.id)

    assert result["status"] == "NOT_CONFIGURED"


def test_worker_judge_provider_uses_frozen_provider_version() -> None:
    provider = ModelProviderVersion(
        id="provider-version",
        name="judge",
        purpose=ModelProviderPurpose.JUDGE,
        base_url="https://judge.example/v1",
        model_id="judge-model",
        secret_ref="env://JUDGE_KEY",
        timeout_seconds=12,
        max_tokens=256,
        temperature=0,
        max_concurrency=2,
        allowed_hosts={"judge.example"},
        capabilities={
            ModelProviderCapability.CHAT,
            ModelProviderCapability.STRUCTURED_OUTPUT,
        },
    )
    judge = JudgeConfigVersion(
        provider_version_id=provider.id,
        model="judge-model",
        prompt_template="answer={answer}",
        response_schema={"type": "object"},
    )

    class Repository:
        def get_judge_config(self, config_id):
            assert config_id == judge.id
            return judge

        def get_model_provider_version(self, provider_version_id):
            assert provider_version_id == provider.id
            return provider

    result = _create_judge_provider(
        Repository(),
        [judge.id],
        Settings(
            allowed_model_hosts=frozenset({"judge.example"}),
            judge_base_url=None,
        ),
        EnvironmentSecretResolver({"env://JUDGE_KEY": "test-token"}),
    )

    assert result is not None
    assert result.base_url == "https://judge.example/v1"
    assert result.default_generation_params["timeout_seconds"] == 12
