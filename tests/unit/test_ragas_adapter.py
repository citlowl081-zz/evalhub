from __future__ import annotations

import asyncio

import pytest
from pydantic import BaseModel

from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvaluatorVersion,
    ExecutionResult,
    ExecutionStatus,
    JudgeResponse,
    RagExpected,
    RetrievalItem,
    RetrievalObservation,
    TargetInput,
    TestCase,
)
from evalhub.evaluators.ragas_adapter import (
    RagasEvaluatorAdapter,
    RagasJudgeError,
    RagasRuntime,
    _build_platform_judge_llm,
)
from evalhub.protocols.core import EvaluationRuntime


class MetricResult:
    def __init__(self, value: float, reason: str | None = None) -> None:
        self.value = value
        self.reason = reason


class FakeMetric:
    def __init__(self, value: float | Exception, reason: str | None = None) -> None:
        self.value = value
        self.reason = reason
        self.kwargs = None

    async def ascore(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self.value, Exception):
            raise self.value
        return MetricResult(self.value, self.reason)


def sample():
    case = TestCase(
        case_key="rag-1",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="退款期限"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                answer="签收后 30 天内。",
                answer_claims=["签收后 30 天内"],
            )
        ),
    )
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={"answer": "签收后 30 天内可以退款。"},
        retrieval=RetrievalObservation(
            items=[],
            initial_items=[],
            final_context_items=[
                RetrievalItem(
                    item_id="chunk-1",
                    document_id="refund",
                    document_version="v1",
                    chunk_id="refund#1",
                    content="签收后 30 天内可以申请退款。",
                    rank=1,
                )
            ],
            actual_generation_contexts=["签收后 30 天内可以申请退款。"],
        ),
    )
    version = EvaluatorVersion(
        name="ragas_faithfulness",
        applies_to={CaseType.RAG},
        required_fields={
            "execution.output.answer",
            "execution.retrieval.actualGenerationContexts",
        },
    )
    return case, execution, version


@pytest.mark.asyncio
async def test_ragas_adapter_maps_sample_and_score() -> None:
    case, execution, version = sample()
    metric = FakeMetric(0.75, "supported")
    adapter = RagasEvaluatorAdapter(
        version=version,
        runtime=RagasRuntime(llm=object()),
        metric_factory=lambda: metric,
    )

    result = await adapter.evaluate(case, execution, EvaluationRuntime())

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 0.75
    assert metric.kwargs == {
        "user_input": "退款期限",
        "response": "签收后 30 天内可以退款。",
        "retrieved_contexts": ["签收后 30 天内可以申请退款。"],
    }


@pytest.mark.asyncio
async def test_ragas_nan_and_exception_are_not_zero() -> None:
    case, execution, version = sample()
    nan_adapter = RagasEvaluatorAdapter(
        version=version,
        runtime=RagasRuntime(llm=object()),
        metric_factory=lambda: FakeMetric(float("nan")),
    )
    error_adapter = RagasEvaluatorAdapter(
        version=version,
        runtime=RagasRuntime(llm=object()),
        metric_factory=lambda: FakeMetric(RuntimeError("boom")),
    )

    nan_result = await nan_adapter.evaluate(case, execution, EvaluationRuntime())
    error_result = await error_adapter.evaluate(case, execution, EvaluationRuntime())

    assert nan_result.status.value == "DATA_MISSING"
    assert nan_result.score.value.numeric is None
    assert error_result.status.value == "EVALUATOR_ERROR"
    assert error_result.score.value.numeric is None


@pytest.mark.asyncio
async def test_ragas_context_metric_requires_actual_generation_contexts() -> None:
    case, execution, version = sample()
    execution = execution.model_copy(
        update={
            "retrieval": execution.retrieval.model_copy(
                update={"actual_generation_contexts": []}
            )
        }
    )
    metric = FakeMetric(0.9)
    adapter = RagasEvaluatorAdapter(
        version=version,
        runtime=RagasRuntime(llm=object()),
        metric_factory=lambda: metric,
    )

    result = await adapter.evaluate(case, execution, EvaluationRuntime())

    assert result.status.value == "DATA_MISSING"
    assert result.score.value.numeric is None
    assert metric.kwargs is None


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["JUDGE_INVALID_JSON", "JUDGE_TIMEOUT", "JUDGE_SCHEMA_ERROR"])
async def test_ragas_judge_errors_preserve_judge_semantics(code) -> None:
    case, execution, version = sample()
    adapter = RagasEvaluatorAdapter(
        version=version,
        runtime=RagasRuntime(llm=object()),
        metric_factory=lambda: FakeMetric(
            RagasJudgeError(code, "invalid judge output")
        ),
    )

    result = await adapter.evaluate(case, execution, EvaluationRuntime())

    assert result.status.value == "JUDGE_ERROR"
    assert result.error.code == code
    assert result.score.value.numeric is None


def test_ragas_platform_llm_bridges_structured_output_through_judge_provider() -> None:
    class Output(BaseModel):
        value: int

    class Judge:
        def __init__(self) -> None:
            self.request = None

        async def invoke(self, request, runtime):
            del runtime
            self.request = request
            return JudgeResponse(
                status="PARSED",
                parsed={"value": 3},
                raw_text='{"value":3}',
            )

    judge = Judge()
    llm = _build_platform_judge_llm(
        judge_provider=judge,
        model="judge-v1",
        timeout_seconds=10,
    )

    result = asyncio.run(llm.agenerate("score this", Output))

    assert result == Output(value=3)
    assert judge.request.model == "judge-v1"
    assert judge.request.response_schema["properties"]["value"]["type"] == "integer"
