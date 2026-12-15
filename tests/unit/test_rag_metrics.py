from __future__ import annotations

import pytest

from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvidenceLocator,
    ExecutionResult,
    ExecutionStatus,
    RagExpected,
    RelevantEvidence,
    RetrievalItem,
    RetrievalObservation,
    TargetInput,
    TestCase,
)
from evalhub.evaluators.rag import (
    CitationAccuracyEvaluator,
    MRREvaluator,
    NDCGAtKEvaluator,
    PrecisionAtKEvaluator,
    RecallAtKEvaluator,
    RefusalAccuracyEvaluator,
)
from evalhub.protocols.core import EvaluationRuntime


def rag_case(*, evidence: list[RelevantEvidence] | None = None) -> TestCase:
    return TestCase(
        case_key="rag-1",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="policy"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                evidence=evidence
                if evidence is not None
                else [
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id="doc-1",
                            document_version="v1",
                            chunk_id="chunk-1",
                        ),
                        relevance_grade=2,
                    ),
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id="doc-2",
                            document_version="v1",
                            chunk_id="chunk-2",
                        ),
                        relevance_grade=1,
                    ),
                ]
            )
        ),
    )


def execution_with(items: list[RetrievalItem] | None) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="policy"),
        retrieval=None if items is None else RetrievalObservation(items=items, top_k=3),
    )


@pytest.mark.asyncio
async def test_retrieval_metric_formulas_and_boundaries() -> None:
    case = rag_case()
    execution = execution_with(
        [
            RetrievalItem(
                item_id="i1",
                document_id="doc-1",
                document_version="v1",
                chunk_id="chunk-1",
                rank=1,
            ),
            RetrievalItem(
                item_id="i2",
                document_id="doc-3",
                document_version="v1",
                chunk_id="chunk-3",
                rank=2,
            ),
            RetrievalItem(
                item_id="i3",
                document_id="doc-2",
                document_version="v1",
                chunk_id="chunk-2",
                rank=3,
            ),
        ]
    )

    recall = await RecallAtKEvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())
    precision = await PrecisionAtKEvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())
    mrr = await MRREvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())
    ndcg = await NDCGAtKEvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())

    assert recall.score.value.numeric == pytest.approx(1.0)
    assert recall.score.reason and "2" in recall.score.reason
    assert precision.score.value.numeric == pytest.approx(2 / 3)
    assert mrr.score.value.numeric == pytest.approx(1.0)
    assert ndcg.score.value.numeric == pytest.approx(0.9639404333)


@pytest.mark.asyncio
async def test_collected_empty_retrieval_is_true_zero() -> None:
    case = rag_case()
    execution = execution_with([])

    recall = await RecallAtKEvaluator(top_k=3, threshold=0.1).evaluate(
        case, execution, EvaluationRuntime()
    )
    ndcg = await NDCGAtKEvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())

    assert recall.status.value == "FAILED"
    assert recall.score.value.numeric == 0.0
    assert ndcg.score.value.numeric == 0.0


@pytest.mark.asyncio
async def test_uncollected_retrieval_is_data_missing_not_zero() -> None:
    case = rag_case()
    execution = execution_with(None)

    result = await RecallAtKEvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())

    assert result.status.value == "DATA_MISSING"
    assert result.score.value.numeric is None


@pytest.mark.asyncio
async def test_no_relevant_labels_is_not_applicable() -> None:
    case = rag_case(evidence=[])
    execution = execution_with([])

    result = await RecallAtKEvaluator(top_k=3).evaluate(case, execution, EvaluationRuntime())

    assert result.status.value == "NOT_APPLICABLE"


@pytest.mark.asyncio
async def test_document_level_recall_deduplicates_chunks() -> None:
    case = rag_case(
        evidence=[
            RelevantEvidence(
                locator=EvidenceLocator(document_id="doc-1", document_version="v1"),
                relevance_grade=1,
            )
        ]
    )
    execution = execution_with(
        [
            RetrievalItem(
                item_id="i1",
                document_id="doc-1",
                document_version="v1",
                chunk_id="chunk-a",
                rank=1,
            ),
            RetrievalItem(
                item_id="i2",
                document_id="doc-1",
                document_version="v1",
                chunk_id="chunk-b",
                rank=2,
            ),
        ]
    )

    result = await RecallAtKEvaluator(level="document", top_k=3).evaluate(
        case, execution, EvaluationRuntime()
    )

    assert result.score.value.numeric == 1.0


@pytest.mark.asyncio
async def test_citation_accuracy_and_refusal_accuracy() -> None:
    case = TestCase(
        case_key="citation-refusal",
        case_type=CaseType.RAG,
        target_input=TargetInput(query="unknown"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                should_refuse=True,
                required_citations=["chunk-1", "chunk-2"],
            )
        ),
    )
    execution = ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=case.target_input,
        output={
            "answer": "现有资料不足，无法确认。",
            "citations": [{"chunkId": "chunk-1"}],
        },
    )

    citation = await CitationAccuracyEvaluator().evaluate(case, execution, EvaluationRuntime())
    refusal = await RefusalAccuracyEvaluator().evaluate(case, execution, EvaluationRuntime())

    assert citation.score.value.numeric == 0.5
    assert citation.status.value == "FAILED"
    assert refusal.score.value.numeric == 1.0


def result_item(rank, chunk="chunk-1"):
    return RetrievalItem(
        item_id=str(rank), document_id="doc-1", document_version="v1", chunk_id=chunk, rank=rank
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("items", [[result_item(5)], [result_item(1, None)]])
async def test_incomplete_retrieval(items):
    for metric in (RecallAtKEvaluator, PrecisionAtKEvaluator, MRREvaluator, NDCGAtKEvaluator):
        out = await metric(top_k=3).evaluate(rag_case(), execution_with(items), EvaluationRuntime())
        assert out.status.value == "DATA_MISSING"


def test_duplicate_rank():
    with pytest.raises(ValueError, match="rank"):
        execution_with([result_item(1), result_item(1)])


@pytest.mark.asyncio
@pytest.mark.parametrize("copies", [1, 2])
async def test_duplicate_evidence(copies):
    gold = rag_case().evaluation_context.expected.evidence[0]
    case = rag_case(evidence=[gold] * copies)
    execution = execution_with([result_item(i) for i in range(1, 4)])
    for metric, value in [
        (NDCGAtKEvaluator, 1),
        (RecallAtKEvaluator, 1),
        (PrecisionAtKEvaluator, 1 / 3),
    ]:
        out = await metric(top_k=3).evaluate(case, execution, EvaluationRuntime())
        assert out.score.value.numeric == pytest.approx(value)
