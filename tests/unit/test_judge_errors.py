from __future__ import annotations

import httpx
import pytest

from evalhub.config import Settings
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    JudgeConfigVersion,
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
