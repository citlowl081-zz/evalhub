from __future__ import annotations

import pytest

from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvaluatorVersion,
    ExecutionResult,
    ExecutionStatus,
    RagExpected,
    RetrievalObservation,
    TargetInput,
    TestCase,
)
from evalhub.evaluators.ragas_adapter import RagasEvaluatorAdapter, RagasRuntime
from evalhub.protocols.core import EvaluationRuntime

pytestmark = pytest.mark.ragas


def _ragas_types():
    from ragas.embeddings.base import BaseRagasEmbedding
    from ragas.llms.base import InstructorBaseRagasLLM

    return BaseRagasEmbedding, InstructorBaseRagasLLM


def make_fake_runtime():
    BaseRagasEmbedding, InstructorBaseRagasLLM = _ragas_types()

    class FakeLLM(InstructorBaseRagasLLM):
        def generate(self, prompt, response_model):
            return self._response(response_model)

        async def agenerate(self, prompt, response_model):
            del prompt
            return self._response(response_model)

        def _response(self, response_model):
            name = response_model.__name__
            if name == "StatementGeneratorOutput":
                return response_model(statements=["退款期限是 30 天。"])
            if name == "NLIStatementOutput":
                payload = {
                    "statements": [
                        {
                            "statement": "退款期限是 30 天。",
                            "reason": "context supports it",
                            "verdict": 1,
                        }
                    ]
                }
                return response_model.model_validate(payload)
            if name == "ContextPrecisionOutput":
                return response_model.model_validate(
                    {"reason": "useful context", "verdict": 1}
                )
            if name == "ContextRecallOutput":
                return response_model.model_validate(
                    {
                        "classifications": [
                            {
                                "statement": "退款期限是 30 天。",
                                "reason": "supported",
                                "attributed": 1,
                            }
                        ]
                    }
                )
            raise AssertionError(f"unexpected response model {name}")

    class FakeEmbedding(BaseRagasEmbedding):
        def embed_text(self, text, **kwargs):
            del kwargs
            return [float(len(text)), 1.0, 0.0]

        async def aembed_text(self, text, **kwargs):
            del kwargs
            return [float(len(text)), 1.0, 0.0]

    return RagasRuntime(llm=FakeLLM(), embeddings=FakeEmbedding())


@pytest.mark.parametrize(
    "name",
    [
        "ragas_context_precision",
        "ragas_context_recall",
        "ragas_faithfulness",
        "ragas_answer_correctness",
        "ragas_answer_relevancy",
    ],
)
def test_ragas_metric_classes_construct(name: str) -> None:
    adapter = RagasEvaluatorAdapter(
        version=EvaluatorVersion(
            name=name,
            applies_to={CaseType.RAG},
            required_fields=set(),
        ),
        runtime=make_fake_runtime(),
    )

    assert adapter._metric() is not None


@pytest.mark.asyncio
async def test_actual_ragas_faithfulness_execution() -> None:
    runtime = make_fake_runtime()
    version = EvaluatorVersion(
        name="ragas_faithfulness",
        applies_to={CaseType.RAG},
        required_fields={
            "execution.output.answer",
            "execution.retrieval.actualGenerationContexts",
        },
    )
    adapter = RagasEvaluatorAdapter(version=version, runtime=runtime)
    case = TestCase(
        case_key="rag-1",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="退款期限是多少天？"),
        evaluation_context=EvaluationContext(expected=RagExpected()),
    )
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={"answer": "退款期限是 30 天。"},
        retrieval=RetrievalObservation(
            items=[],
            actual_generation_contexts=["退款申请需要在 30 天内提交。"],
        ),
    )

    result = await adapter.evaluate(case, execution, EvaluationRuntime())

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0


@pytest.mark.parametrize("name", ["context_precision", "context_recall", "faithfulness"])
@pytest.mark.asyncio
async def test_mock_judge_matches_native_prompts(name):
    import json

    from evalhub.domain.models import JudgeResponse
    from evalhub.evaluators.ragas_adapter import _build_platform_judge_llm
    from scripts.mock_openai_server import mock_content

    class MockJudge:
        async def invoke(self, request, runtime):
            content = mock_content(request.prompt, request.model)
            return JudgeResponse(status="PARSED", parsed=json.loads(content), raw_text=content)

    llm = _build_platform_judge_llm(
        judge_provider=MockJudge(), model="mock-ragas", timeout_seconds=5
    )
    version = EvaluatorVersion(name="ragas_" + name, applies_to={CaseType.RAG})
    adapter = RagasEvaluatorAdapter(version=version, runtime=RagasRuntime(llm=llm))
    case = TestCase(
        case_key="example",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="退款期限？"),
        evaluation_context=EvaluationContext(expected=RagExpected(answer="30 天")),
    )
    execution = ExecutionResult(
        attempt_id="one",
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={"answer": "30 天"},
        retrieval=RetrievalObservation(items=[], top_k=1, actual_generation_contexts=["30 天"]),
    )
    result = await adapter.evaluate(case, execution, EvaluationRuntime())
    assert result.score.value.numeric is not None, result.error
