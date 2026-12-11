from __future__ import annotations

import pytest

from evalhub.demos.advanced_rag import (
    AdvancedRagConfig,
    AdvancedRagTargetAdapter,
)
from evalhub.domain.models import (
    ContextInjection,
    RagEvaluationMode,
    TargetInput,
)
from evalhub.protocols.core import TargetRuntime


class FakeEmbedder:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [
            [
                float(len(text)),
                float(text.count("退款")),
                float(text.count("快递")),
            ]
            for text in texts
        ]


class FakeReranker:
    async def rerank(self, query, items):
        del query
        return [
            item.model_copy(update={"rank": index})
            for index, item in enumerate(reversed(items), start=1)
        ]


@pytest.mark.asyncio
async def test_advanced_rag_bm25_and_context_stages() -> None:
    adapter = AdvancedRagTargetAdapter(
        config=AdvancedRagConfig(
            strategy="bm25",
            mode=RagEvaluationMode.END_TO_END,
        )
    )
    observation = await adapter.execute(
        type("Request", (), {"target_input": TargetInput(query="退款期限")})(),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.retrieval is not None
    assert observation.retrieval.initial_items
    assert observation.retrieval.final_context_items
    assert observation.retrieval.actual_generation_contexts
    assert observation.output and observation.output["citations"]
    assert observation.trace and observation.trace.spans


@pytest.mark.asyncio
async def test_advanced_rag_hybrid_rrf_and_reranker() -> None:
    adapter = AdvancedRagTargetAdapter(
        config=AdvancedRagConfig(
            strategy="hybrid_rerank",
            mode=RagEvaluationMode.END_TO_END,
        ),
        embedding_provider=FakeEmbedder(),
        reranker=FakeReranker(),
    )
    observation = await adapter.execute(
        type("Request", (), {"target_input": TargetInput(query="发票怎么开")})(),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.retrieval is not None
    assert observation.retrieval.fused_items
    assert observation.retrieval.reranked_items
    assert observation.retrieval.final_context_items


@pytest.mark.asyncio
async def test_advanced_rag_retrieval_only_returns_no_answer() -> None:
    adapter = AdvancedRagTargetAdapter(
        config=AdvancedRagConfig(
            strategy="bm25",
            mode=RagEvaluationMode.RETRIEVAL_ONLY,
        )
    )
    observation = await adapter.execute(
        type("Request", (), {"target_input": TargetInput(query="配送多久")})(),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.retrieval is not None
    assert observation.output is None


@pytest.mark.asyncio
async def test_advanced_rag_generation_only_uses_injected_context() -> None:
    adapter = AdvancedRagTargetAdapter(
        config=AdvancedRagConfig(
            strategy="bm25",
            mode=RagEvaluationMode.GENERATION_ONLY,
        )
    )
    target_input = TargetInput(
        query="退款期限",
        context_injection=ContextInjection(
            mode="GOLD",
            contexts=["固定上下文：退款期限为 30 天。"],
            reason="control_variable",
        ),
    )
    observation = await adapter.execute(
        type("Request", (), {"target_input": target_input})(),
        TargetRuntime(timeout_seconds=5),
    )

    assert observation.retrieval is not None
    assert observation.retrieval.actual_generation_contexts == [
        "固定上下文：退款期限为 30 天。"
    ]
    assert observation.output is not None
    assert "30 天" in observation.output["answer"]
