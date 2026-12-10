from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from evalhub.adapters.python import PythonFunctionAdapter
from evalhub.demos.common import build_demo_run
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvaluationRun,
    EvidenceLocator,
    ExecutionStatus,
    RagExpected,
    RelevantEvidence,
    RetrievalItem,
    RetrievalObservation,
    TargetInput,
    TargetObservation,
    TestCase,
)
from evalhub.evaluators.rag import (
    MRREvaluator,
    NDCGAtKEvaluator,
    PrecisionAtKEvaluator,
    RecallAtKEvaluator,
)
from evalhub.protocols.core import TargetRuntime
from evalhub.repositories.memory import InMemoryRepository
from evalhub.runner.engine import EvaluationRunner


@dataclass(slots=True)
class DemoChunk:
    chunk_id: str
    document_id: str
    document_version: str
    text: str


@dataclass(slots=True)
class DemoDocument:
    document_id: str
    version: str
    chunks: list[DemoChunk] = field(default_factory=list)


class DeterministicBM25Retriever:
    def __init__(self, chunks: list[DemoChunk], *, k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.term_frequencies = [Counter(_tokens(chunk.text)) for chunk in chunks]
        self.lengths = [sum(counter.values()) for counter in self.term_frequencies]
        self.average_length = sum(self.lengths) / max(1, len(self.lengths))
        document_frequency: Counter[str] = Counter()
        for counter in self.term_frequencies:
            document_frequency.update(counter.keys())
        count = max(1, len(chunks))
        self.idf = {
            term: math.log(1 + (count - frequency + 0.5) / (frequency + 0.5))
            for term, frequency in document_frequency.items()
        }

    def retrieve(self, query: str, *, top_k: int = 3) -> RetrievalObservation:
        query_terms = _tokens(query)
        scored = []
        for index, chunk in enumerate(self.chunks):
            score = self._score(query_terms, index)
            if score > 0:
                scored.append((score, index, chunk))
        scored.sort(key=lambda item: (-item[0], item[2].chunk_id))
        items = [
            RetrievalItem(
                item_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_version=chunk.document_version,
                chunk_id=chunk.chunk_id,
                content=chunk.text,
                rank=rank,
                score=score,
            )
            for rank, (score, _, chunk) in enumerate(scored[:top_k], start=1)
        ]
        return RetrievalObservation(items=items, top_k=top_k)

    def _score(self, query_terms: list[str], index: int) -> float:
        counter = self.term_frequencies[index]
        length = self.lengths[index]
        score = 0.0
        for term in query_terms:
            frequency = counter[term]
            if frequency == 0:
                continue
            denominator = frequency + self.k1 * (
                1 - self.b + self.b * length / max(1.0, self.average_length)
            )
            score += self.idf.get(term, 0.0) * frequency * (self.k1 + 1) / denominator
        return score


def _tokens(text: str) -> list[str]:
    normalized = text.casefold()
    words = re.findall(r"[a-z0-9_]+", normalized)
    cjk = re.findall(r"[\u4e00-\u9fff]", normalized)
    bigrams = ["".join(cjk[index : index + 2]) for index in range(len(cjk) - 1)]
    return words + cjk + bigrams


def create_demo_cases() -> list[TestCase]:
    return [
        _case(
            "refund-window",
            "退款期限是多少天？",
            ["refund#1", "refund#2"],
            "退款申请需要在签收后 30 天内提交。超过 30 天可申请人工审核。",
        ),
        _case(
            "shipping-time",
            "普通快递多久送达？",
            ["shipping#1"],
            "普通快递预计 3-5 个工作日送达。偏远地区可能需要 7 个工作日。",
        ),
        _case(
            "warranty",
            "保修期内的质量问题如何维修？",
            ["warranty#1"],
            "保修期内非人为质量问题可免费维修或更换。人为损坏可选择付费维修。",
        ),
        _case(
            "return-condition",
            "商品拆封后还能退货吗？",
            ["refund#3"],
            "商品拆封后如不影响二次销售，可在 7 天内申请无理由退货。",
        ),
    ]


def _case(case_key: str, query: str, chunk_ids: list[str], quote: str) -> TestCase:
    document_id = chunk_ids[0].split("#", 1)[0]
    return TestCase(
        case_key=case_key,
        case_type=CaseType.RAG,
        target_input=TargetInput(query=query),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                evidence=[
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id=document_id,
                            document_version="v1",
                            chunk_id=chunk_id,
                            quote=quote,
                        ),
                        relevance_grade=2 if index == 0 else 1,
                    )
                    for index, chunk_id in enumerate(chunk_ids)
                ]
            )
        ),
        metadata={"demo": "rag", "deterministic": True},
    )


def build_rag_demo(
    repository: InMemoryRepository,
) -> tuple[EvaluationRunner, EvaluationRun]:
    return build_demo_run(
        repository=repository,
        name="rag-deterministic-demo",
        cases=create_demo_cases(),
        evaluators=rag_evaluator_instances(),
        adapter_name="deterministic-bm25-rag",
        adapter=create_rag_target_adapter(),
    )


def create_rag_target_adapter() -> PythonFunctionAdapter:
    chunks = [
        DemoChunk("refund#1", "refund", "v1", "退款申请需要在签收后 30 天内提交。"),
        DemoChunk("refund#2", "refund", "v1", "超过 30 天可申请人工审核。"),
        DemoChunk("refund#3", "refund", "v1", "商品拆封后不影响二次销售可在 7 天内退货。"),
        DemoChunk(
            "shipping#1",
            "shipping",
            "v1",
            "普通快递预计 3-5 个工作日送达。偏远地区可能需要 7 个工作日。",
        ),
        DemoChunk("warranty#1", "warranty", "v1", "保修期内非人为质量问题可免费维修或更换。"),
    ]
    retriever = DeterministicBM25Retriever(chunks)

    async def target(input_value: TargetInput, runtime: TargetRuntime):
        del runtime
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            retrieval=retriever.retrieve(input_value.query or "", top_k=3),
        )

    return PythonFunctionAdapter(target)


def rag_evaluator_instances():
    return [
        RecallAtKEvaluator(top_k=3, threshold=0.5),
        PrecisionAtKEvaluator(top_k=3, threshold=0.2),
        MRREvaluator(top_k=3, threshold=0.5),
        NDCGAtKEvaluator(top_k=3, threshold=0.5),
    ]
