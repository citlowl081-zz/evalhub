from __future__ import annotations

from datetime import UTC, datetime

import pytest

from evalhub.adapters.http import _map_response
from evalhub.domain.models import RetrievalObservation, ToolCallRecord, Trace
from scripts.modular_rag_bridge import build_evalhub_response


def _rag_trace() -> dict:
    return {
        "trace_id": "rag-trace-1",
        "trace_type": "query",
        "started_at": "2026-12-16T04:00:00+00:00",
        "finished_at": "2026-12-16T04:00:00.250000+00:00",
        "total_elapsed_ms": 250.0,
        "stages": [
            {
                "stage": "initialization",
                "timestamp": "2026-12-16T04:00:00.020000+00:00",
                "elapsed_ms": 20.0,
                "data": {"collection": "default", "cold_start": False},
            },
            {
                "stage": "query_processing",
                "timestamp": "2026-12-16T04:00:00.030000+00:00",
                "elapsed_ms": 10.0,
                "data": {
                    "method": "query_processor",
                    "original_query": "退货规则",
                    "keywords": ["退货", "规则"],
                },
            },
            {
                "stage": "dense_retrieval",
                "timestamp": "2026-12-16T04:00:00.100000+00:00",
                "elapsed_ms": 70.0,
                "data": {
                    "method": "dense",
                    "top_k": 5,
                    "result_count": 1,
                    "chunks": [
                        {
                            "chunk_id": "chunk-1",
                            "score": 0.92,
                            "text": "七天无理由退货",
                            "source": "policy.md",
                        }
                    ],
                },
            },
            {
                "stage": "sparse_retrieval",
                "timestamp": "2026-12-16T04:00:00.090000+00:00",
                "elapsed_ms": 12.0,
                "data": {
                    "method": "bm25",
                    "top_k": 5,
                    "result_count": 1,
                    "chunks": [
                        {
                            "chunk_id": "chunk-1",
                            "score": 1.5,
                            "text": "七天无理由退货",
                            "source": "policy.md",
                        }
                    ],
                },
            },
            {
                "stage": "fusion",
                "timestamp": "2026-12-16T04:00:00.120000+00:00",
                "elapsed_ms": 1.2,
                "data": {
                    "method": "rrf",
                    "top_k": 5,
                    "result_count": 1,
                    "chunks": [
                        {
                            "chunk_id": "chunk-1",
                            "score": 0.033,
                            "text": "七天无理由退货",
                            "source": "policy.md",
                        }
                    ],
                },
            },
            {
                "stage": "rerank",
                "timestamp": "2026-12-16T04:00:00.210000+00:00",
                "elapsed_ms": 90.0,
                "data": {
                    "method": "cross_encoder",
                    "input_count": 1,
                    "output_count": 1,
                    "chunks": [
                        {
                            "chunk_id": "chunk-1",
                            "score": 0.88,
                            "text": "七天无理由退货",
                            "source": "policy.md",
                        }
                    ],
                },
            },
        ],
        "metadata": {
            "query": "退货规则",
            "top_k": 5,
            "collection": "default",
            "source": "mcp",
            "final_results": [
                {
                    "chunk_id": "chunk-1",
                    "score": 0.88,
                    "text": "七天无理由退货",
                    "source": "policy.md",
                    "title": "退货政策",
                }
            ],
        },
    }


def test_query_trace_maps_native_stages_tool_call_and_retrieval() -> None:
    response = build_evalhub_response(
        _rag_trace(),
        skill="query_knowledge_hub",
        arguments={"query": "退货规则", "top_k": 5, "collection": "default"},
        output_text="## 检索结果\n七天无理由退货",
        is_error=False,
    )

    trace = Trace.model_validate(response["trace"])
    retrieval = RetrievalObservation.model_validate(response["retrieval"])
    tool_call = ToolCallRecord.model_validate(response["toolCalls"][0])

    assert response["answer"].startswith("## 检索结果")
    assert trace.trace_schema == "CUSTOM"
    assert trace.external_trace_id == "rag-trace-1"
    assert trace.spans[0].name == "query_knowledge_hub"
    assert trace.spans[0].span_type == "TOOL"
    assert [span.name for span in trace.spans[1:]] == [
        "初始化",
        "查询处理",
        "向量检索",
        "关键词检索",
        "RRF 融合",
        "重排序",
    ]
    assert all(span.attributes.get("input") is not None for span in trace.spans)
    assert all(span.attributes.get("output") is not None for span in trace.spans)
    assert retrieval.items[0].chunk_id == "chunk-1"
    assert retrieval.items[0].content == "七天无理由退货"
    assert retrieval.reranked_items[0].score == 0.88
    assert retrieval.actual_generation_contexts == []
    assert tool_call.tool_name == "query_knowledge_hub"
    assert tool_call.arguments["query"] == "退货规则"
    assert tool_call.side_effect == "READ"
    assert all(len(span.span_id) <= 36 for span in trace.spans)
    span_ids = {span.span_id for span in trace.spans}
    assert all(
        span.parent_span_id in span_ids
        for span in trace.spans
        if span.parent_span_id is not None
    )


def test_auxiliary_skill_keeps_its_own_trace_and_does_not_fake_retrieval() -> None:
    response = build_evalhub_response(
        None,
        skill="list_collections",
        arguments={"include_stats": True},
        output_text="## Available Collections (1 total)",
        is_error=False,
        started_at=datetime(2026, 12, 16, 4, 0, tzinfo=UTC).isoformat(),
        ended_at=datetime(2026, 12, 16, 4, 0, 0, 50_000, tzinfo=UTC).isoformat(),
    )

    trace = Trace.model_validate(response["trace"])
    tool_call = ToolCallRecord.model_validate(response["toolCalls"][0])

    assert "retrieval" not in response
    assert len(trace.spans) == 1
    assert trace.spans[0].name == "list_collections"
    assert trace.spans[0].attributes["input"] == {"include_stats": True}
    assert tool_call.tool_name == "list_collections"
    assert tool_call.latency_ms == 50


def test_query_without_native_trace_fails_closed() -> None:
    with pytest.raises(ValueError, match="trace"):
        build_evalhub_response(
            None,
            skill="query_knowledge_hub",
            arguments={"query": "退货规则"},
            output_text="结果",
            is_error=False,
        )


def test_bridge_response_maps_through_configurable_http_contract() -> None:
    response = build_evalhub_response(
        _rag_trace(),
        skill="query_knowledge_hub",
        arguments={"query": "退货规则", "top_k": 5, "collection": "default"},
        output_text="## 检索结果\n七天无理由退货",
        is_error=False,
    )

    observation = _map_response(
        response,
        {
            "top_k": 5,
            "response_mapping": {
                "answer": "answer",
                "retrieval": {
                    "items": "retrieval.items",
                    "initialItems": "retrieval.initialItems",
                    "fusedItems": "retrieval.fusedItems",
                    "rerankedItems": "retrieval.rerankedItems",
                    "finalContextItems": "retrieval.finalContextItems",
                    "actualGenerationContexts": "retrieval.actualGenerationContexts",
                },
                "toolCalls": "toolCalls",
                "trace": "trace",
                "latencyMs": "latencyMs",
            },
        },
    )

    assert observation.error is None
    assert observation.output == {"answer": "## 检索结果\n七天无理由退货"}
    assert observation.retrieval is not None
    assert observation.retrieval.items[0].chunk_id == "chunk-1"
    assert observation.retrieval.initial_items
    assert observation.retrieval.reranked_items
    assert observation.tool_calls[0].tool_name == "query_knowledge_hub"
    assert observation.trace is not None
    assert observation.trace.spans[-1].name == "重排序"
    assert observation.usage.latency_ms == 250
