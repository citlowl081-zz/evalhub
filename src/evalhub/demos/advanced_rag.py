from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Protocol

from evalhub.adapters.python import PythonFunctionAdapter
from evalhub.demos.rag import DemoChunk, DeterministicBM25Retriever
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    EvidenceLocator,
    ExecutionStatus,
    RagEvaluationMode,
    RagExpected,
    RelevantEvidence,
    RetrievalItem,
    RetrievalObservation,
    Span,
    TargetInput,
    TargetObservation,
    TestCase,
    Trace,
    Usage,
)
from evalhub.protocols.core import TargetRuntime

DEMO_CORPUS: list[dict] = [
    {
        "document_id": "refund",
        "version": "2026.12",
        "chunks": [
            "退款申请需要在签收后 30 天内提交。",
            "超过 30 天可申请人工审核，是否退款以审核结果为准。",
            "生鲜商品因质量问题可优先退款，无需退回商品。",
        ],
    },
    {
        "document_id": "returns",
        "version": "2026.12",
        "chunks": [
            "商品拆封后不影响二次销售，可在 7 天内申请无理由退货。",
            "定制商品、已激活软件和内衣类商品不支持无理由退货。",
        ],
    },
    {
        "document_id": "shipping",
        "version": "2026.12",
        "chunks": [
            "普通快递预计 3-5 个工作日送达，偏远地区可能需要 7 个工作日。",
            "订单发货后可在订单详情查看物流单号和最新节点。",
        ],
    },
    {
        "document_id": "warranty",
        "version": "2026.12",
        "chunks": [
            "保修期内非人为质量问题可免费维修或更换。",
            "人为损坏不属于免费保修范围，可选择付费维修。",
        ],
    },
    {
        "document_id": "payment",
        "version": "2026.12",
        "chunks": [
            "支持微信、支付宝和主流银行卡支付。",
            "企业采购可申请对公转账，订单审核通过后生成付款账户。",
        ],
    },
    {
        "document_id": "invoice",
        "version": "2026.12",
        "chunks": [
            "订单完成后可在 90 天内申请电子发票。",
            "发票抬头和税号提交后不能直接修改，需要先申请红冲。",
        ],
    },
    {
        "document_id": "privacy",
        "version": "2026.12",
        "chunks": [
            "账号注销后个人资料将在 15 个工作日内删除或匿名化。",
            "依法需要保留的交易记录不随账号注销立即删除。",
        ],
    },
    {
        "document_id": "account",
        "version": "2026.12",
        "chunks": [
            "连续输错密码 5 次后账号会锁定 30 分钟。",
            "如无法接收验证码，可通过人工客服完成身份核验。",
        ],
    },
    {
        "document_id": "promotion",
        "version": "2026.12",
        "chunks": [
            "优惠券需在有效期内使用，过期后不补发。",
            "同一订单默认只能使用一张满减券，可与积分抵扣同时使用。",
        ],
    },
    {
        "document_id": "service",
        "version": "2026.12",
        "chunks": [
            "在线人工客服服务时间为每天 09:00-22:00。",
            "非服务时间可提交工单，客服会在下一个工作时段处理。",
        ],
    },
    {
        "document_id": "delivery_price",
        "version": "2026.12",
        "chunks": [
            "配送价格表：标准配送 0 元；次日达 12 元；偏远地区加收 8 元。",
            "订单满 99 元可免次日达费用，偏远地区附加费不参与减免。",
        ],
    },
    {
        "document_id": "promotion_legacy",
        "version": "2025.12",
        "chunks": [
            "旧版规则：积分和满减券可以无条件叠加使用。",
        ],
    },
]


class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class TextGenerator(Protocol):
    async def generate(self, prompt: str) -> tuple[str, Usage]: ...


class Reranker(Protocol):
    async def rerank(
        self, query: str, items: list[RetrievalItem]
    ) -> list[RetrievalItem]: ...


@dataclass(slots=True)
class AdvancedRagConfig:
    strategy: str = "bm25"
    mode: RagEvaluationMode = RagEvaluationMode.END_TO_END
    top_k: int = 5
    final_context_k: int = 3
    rrf_k: int = 60


def create_advanced_cases() -> list[TestCase]:
    questions = {
        "refund#1": "签收后多少天内需要提交退款申请？",
        "returns#2": "哪些商品不支持无理由退货？",
        "shipping#1": "普通快递几个工作日送达？",
        "warranty#1": "保修期内产品有质量问题怎么办？",
        "payment#1": "支持哪些银行卡和移动支付方式？",
        "invoice#1": "订单完成后多久能申请电子发票？",
        "privacy#1": "账号注销后个人资料何时删除？",
        "account#2": "登录时收不到短信怎么办？",
    }
    chunks = {chunk.chunk_id: chunk for chunk in corpus_chunks()}
    cases = []
    for key, question in questions.items():
        chunk = chunks[key]
        locator = EvidenceLocator(
            document_id=chunk.document_id,
            document_version=chunk.document_version,
            chunk_id=key,
            quote=chunk.text,
        )
        expected = RagExpected(answer=chunk.text, evidence=[RelevantEvidence(locator=locator)])
        cases.append(
            TestCase(
                case_key=key.replace("#", "-"),
                case_type=CaseType.RAG,
                target_input=TargetInput(query=question),
                evaluation_context=EvaluationContext(expected=expected),
                metadata={"reviewStatus": "DEMO", "executionClass": "DETERMINISTIC_TEST_DOUBLE"},
            )
        )
    return cases


def corpus_chunks() -> list[DemoChunk]:
    chunks = []
    for document in DEMO_CORPUS:
        for index, text in enumerate(document["chunks"], start=1):
            chunks.append(
                DemoChunk(
                    chunk_id=f"{document['document_id']}#{index}",
                    document_id=document["document_id"],
                    document_version=document["version"],
                    text=text,
                )
            )
    return chunks


class InMemoryVectorIndex:
    def __init__(
        self,
        chunks: list[DemoChunk],
        embeddings: list[list[float]],
    ) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("chunk and embedding counts must match")
        self.chunks = chunks
        self.embeddings = embeddings

    async def search(
        self,
        query_vector: list[float],
        *,
        top_k: int,
    ) -> list[RetrievalItem]:
        scored = []
        for chunk, vector in zip(self.chunks, self.embeddings, strict=True):
            score = _cosine(query_vector, vector)
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda item: (-item[0], item[1].chunk_id))
        return [
            RetrievalItem(
                item_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_version=chunk.document_version,
                chunk_id=chunk.chunk_id,
                content=chunk.text,
                rank=rank,
                score=score,
            )
            for rank, (score, chunk) in enumerate(scored[:top_k], start=1)
        ]


class AdvancedRagTargetAdapter:
    name = "advanced-rag"

    def __init__(
        self,
        *,
        config: AdvancedRagConfig,
        embedding_provider: EmbeddingProvider | None = None,
        text_generator: TextGenerator | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self.config = config
        self.embedding_provider = embedding_provider
        self.text_generator = text_generator
        self.reranker = reranker
        self.chunks = corpus_chunks()
        self.bm25 = DeterministicBM25Retriever(self.chunks)
        self.vector_index: InMemoryVectorIndex | None = None
        self._trace_counter = 0

    def validate_config(self, config: dict) -> list[str]:
        errors = []
        strategy = config.get("retrieval_strategy", "bm25")
        if strategy not in {"bm25", "vector", "hybrid", "hybrid_rerank"}:
            errors.append("unsupported retrieval strategy")
        if strategy in {"vector", "hybrid", "hybrid_rerank"} and not self.embedding_provider:
            errors.append(f"{strategy} requires an embedding provider")
        if strategy == "hybrid_rerank" and not self.reranker:
            errors.append("hybrid_rerank requires a reranker")
        return errors

    async def execute(
        self,
        request,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        started = time.monotonic()
        query = request.target_input.query or ""
        spans = []
        if self.config.mode == RagEvaluationMode.GENERATION_ONLY:
            contexts = list(request.target_input.context_injection.contexts)
            final_items = []
            retrieval = RetrievalObservation(
                actual_generation_contexts=contexts,
            )
        else:
            retrieval, final_items, spans = await self._retrieve(query)
            contexts = [item.content or "" for item in final_items]
        if self.config.mode == RagEvaluationMode.RETRIEVAL_ONLY:
            return TargetObservation(
                status=ExecutionStatus.SUCCEEDED,
                retrieval=retrieval,
                trace=Trace(spans=spans, trace_schema="CUSTOM"),
                usage=Usage(latency_ms=int((time.monotonic() - started) * 1000)),
            )
        prompt = _generation_prompt(query, contexts)
        if self.text_generator is not None:
            answer, usage = await self.text_generator.generate(prompt)
        else:
            answer = _extractive_answer(contexts)
            usage = Usage()
        if retrieval is not None:
            retrieval = retrieval.model_copy(
                update={"actual_generation_contexts": contexts}
            )
        citations = [
            {
                "chunkId": item.chunk_id,
                "documentId": item.document_id,
                "documentVersion": item.document_version,
            }
            for item in final_items
        ]
        spans.append(
            Span(
                span_type="LLM",
                name="generation",
                status="OK",
                attributes={"generator": "configured" if self.text_generator else "extractive"},
            )
        )
        elapsed = int((time.monotonic() - started) * 1000)
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": answer, "citations": citations},
            retrieval=retrieval,
            trace=Trace(spans=spans, trace_schema="CUSTOM"),
            usage=usage.model_copy(update={"latency_ms": max(usage.latency_ms or 0, elapsed)}),
        )

    async def _retrieve(
        self, query: str
    ) -> tuple[RetrievalObservation, list[RetrievalItem], list[Span]]:
        started = time.monotonic()
        bm25 = self.bm25.retrieve(query, top_k=self.config.top_k)
        initial = bm25.items
        fused: list[RetrievalItem] = []
        reranked: list[RetrievalItem] = []
        final = initial
        spans = [
            Span(
                span_type="RETRIEVER",
                name="bm25",
                status="OK",
                attributes={"resultCount": len(initial)},
            )
        ]
        if self.config.strategy in {"vector", "hybrid", "hybrid_rerank"}:
            vector = await self._vector_search(query)
            spans.append(
                Span(
                    span_type="RETRIEVER",
                    name="vector",
                    status="OK",
                    attributes={"resultCount": len(vector)},
                )
            )
            if self.config.strategy == "vector":
                final = vector
            else:
                fused = _rrf([initial, vector], self.config.rrf_k)[: self.config.top_k]
                final = fused
            if self.config.strategy == "hybrid_rerank" and self.reranker is not None:
                reranked = await self.reranker.rerank(query, fused)
                final = reranked
        final_items = final[: self.config.final_context_k]
        retrieval = RetrievalObservation(
            items=final_items,
            top_k=self.config.top_k,
            initial_items=initial,
            fused_items=fused,
            reranked_items=reranked,
            final_context_items=final_items,
            actual_generation_contexts=[
                item.content or "" for item in final_items if item.content
            ],
        )
        spans.append(
            Span(
                span_type="RETRIEVER",
                name="context_selection",
                status="OK",
                attributes={"latencyMs": int((time.monotonic() - started) * 1000)},
            )
        )
        return retrieval, final_items, spans

    async def _vector_search(self, query: str) -> list[RetrievalItem]:
        if self.embedding_provider is None:
            raise ValueError("embedding provider is required")
        if self.vector_index is None:
            vectors = await self.embedding_provider.embed(
                [chunk.text for chunk in self.chunks]
            )
            self.vector_index = InMemoryVectorIndex(self.chunks, vectors)
        query_vector = (
            await self.embedding_provider.embed([query])
        )[0]
        return await self.vector_index.search(
            query_vector,
            top_k=self.config.top_k,
        )


def create_advanced_rag_target_adapter(
    *,
    config: AdvancedRagConfig | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    text_generator: TextGenerator | None = None,
    reranker: Reranker | None = None,
) -> PythonFunctionAdapter:
    target = AdvancedRagTargetAdapter(
        config=config or AdvancedRagConfig(),
        embedding_provider=embedding_provider,
        text_generator=text_generator,
        reranker=reranker,
    )

    async def execute(input_value: TargetInput, runtime: TargetRuntime):
        request = type("Request", (), {"target_input": input_value})()
        return await target.execute(request, runtime)

    return PythonFunctionAdapter(execute)


def _rrf(
    rankings: list[list[RetrievalItem]],
    rrf_k: int,
) -> list[RetrievalItem]:
    scores: dict[str, float] = {}
    items: dict[str, RetrievalItem] = {}
    for ranking in rankings:
        for item in ranking:
            key = f"{item.document_id}:{item.document_version}:{item.chunk_id}"
            scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + item.rank)
            items[key] = item
    ordered = sorted(scores, key=lambda key: (-scores[key], key))
    return [
        items[key].model_copy(
            update={"rank": rank, "score": scores[key]}
        )
        for rank, key in enumerate(ordered, start=1)
    ]


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("embedding dimensions do not match")
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def _generation_prompt(query: str, contexts: list[str]) -> str:
    joined = "\n\n".join(
        f"[context {index}] {context}"
        for index, context in enumerate(contexts, start=1)
    )
    return (
        "Answer the question using only the provided contexts. "
        "If the contexts are insufficient, say the information is unavailable.\n\n"
        f"Question: {query}\n\nContexts:\n{joined}"
    )


def _extractive_answer(contexts: list[str]) -> str:
    if not contexts:
        return "现有资料不足，无法回答。"
    return contexts[0]
