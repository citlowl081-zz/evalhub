from __future__ import annotations

from evalhub.application.rag_attribution import attribute_rag_trial
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvaluationResult,
    EvidenceLocator,
    ExecutionResult,
    ExecutionStatus,
    MetricStatus,
    MetricValueType,
    RagExpected,
    RelevantEvidence,
    RetrievalItem,
    RetrievalObservation,
    Score,
    ScoreValue,
    TargetInput,
    TestCase,
    Trial,
    TrialStatus,
)


def build_case() -> TestCase:
    return TestCase(
        case_key="rag-1",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="退款期限"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                answer="30 天",
                evidence=[
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id="refund",
                            document_version="v1",
                            chunk_id="refund#1",
                        )
                    )
                ],
                required_citations=["refund#1"],
            )
        ),
    )


def failed_result(metric: str = "recall_at_k") -> EvaluationResult:
    return EvaluationResult(
        evaluation_batch_id="batch",
        execution_result_id="execution",
        evaluator_version_id="eval",
        status=MetricStatus.FAILED,
        score=Score(
            metric_key=metric,
            metric_name=metric,
            value=ScoreValue(value_type=MetricValueType.NUMERIC, numeric=0.0),
            status=MetricStatus.FAILED,
        ),
    )


def execution_with(items, *, answer="30 天", citations=None) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="退款期限"),
        output={"answer": answer, "citations": citations or []},
        retrieval=RetrievalObservation(
            items=items,
            final_context_items=items,
            actual_generation_contexts=[item.content or "" for item in items],
        ),
    )


def test_context_selection_error_uses_stage_evidence() -> None:
    trial = Trial(
        run_id="run",
        case_key="rag-1",
        trial_index=0,
        seed=1,
        status=TrialStatus.INCOMPLETE,
    )
    execution = execution_with([])
    execution.retrieval.initial_items = [
        RetrievalItem(
            item_id="refund#1",
            document_id="refund",
            document_version="v1",
            chunk_id="refund#1",
            content="30 天",
            rank=1,
        )
    ]

    attribution = attribute_rag_trial(
        trial=trial,
        case=build_case(),
        execution=execution,
        results=[failed_result()],
    )

    assert attribution is not None
    assert attribution.category.value == "CONTEXT_SELECTION_ERROR"


def test_missing_citation_is_deterministic() -> None:
    trial = Trial(
        run_id="run",
        case_key="rag-1",
        trial_index=0,
        seed=1,
        status=TrialStatus.INCOMPLETE,
    )
    item = RetrievalItem(
        item_id="refund#1",
        document_id="refund",
        document_version="v1",
        chunk_id="refund#1",
        content="30 天",
        rank=1,
    )

    attribution = attribute_rag_trial(
        trial=trial,
        case=build_case(),
        execution=execution_with([item]),
        results=[failed_result("exact_match")],
    )

    assert attribution is not None
    assert attribution.category.value == "CITATION_ERROR"
