#!/usr/bin/env python3
"""Expose the local Modular RAG MCP skills as EvalHub-compatible HTTP + Trace.

Run this file with the Modular RAG project's virtual environment. The bridge
executes the project's registered MCP tools unchanged, captures the native query
trace written by its TraceCollector, and maps it into EvalHub's public DTOs.
It never reads or returns settings credentials.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import sys
import threading
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SKILL_NAMES = ("query_knowledge_hub", "list_collections", "get_document_summary")
STAGE_META = {
    "initialization": ("初始化", "BASE", "CHAIN", None),
    "query_processing": ("查询处理", "BASE", "CHAIN", None),
    "dense_retrieval": ("向量检索", "RETRIEVER", "RETRIEVER", "retrieval"),
    "sparse_retrieval": ("关键词检索", "RETRIEVER", "RETRIEVER", "retrieval"),
    "fusion": ("RRF 融合", "RETRIEVER", "RETRIEVER", "retrieval"),
    "rerank": ("重排序", "RETRIEVER", "RETRIEVER", None),
}
MAX_REQUEST_BYTES = 256 * 1024


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _milliseconds(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() * 1000))


def _span_id(tool_call_id: str, suffix: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"evalhub:modular-rag:{tool_call_id}:{suffix}"))


def _display_chunks(chunks: Any) -> list[dict[str, Any]]:
    if not isinstance(chunks, list):
        return []
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in chunks:
        if not isinstance(raw, dict):
            continue
        chunk_id = str(raw.get("chunk_id") or raw.get("chunkId") or "").strip()
        source = str(raw.get("source") or raw.get("source_path") or "").strip()
        text = raw.get("text")
        if text is None:
            text = raw.get("content")
        text = text if isinstance(text, str) else ""
        key = chunk_id or hashlib.sha256(f"{source}\0{text}".encode()).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        item: dict[str, Any] = {
            "chunkId": chunk_id or key,
            "source": source,
            "content": text,
        }
        score = raw.get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            item["score"] = float(score)
        title = raw.get("title")
        if isinstance(title, str) and title.strip():
            item["title"] = title.strip()
        result.append(item)
    return result


def _retrieval_items(chunks: Any, *, stage: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for rank, raw in enumerate(_display_chunks(chunks), 1):
        chunk_id = str(raw["chunkId"])
        content = str(raw.get("content") or "")
        source = str(raw.get("source") or "").strip()
        content_hash = hashlib.sha256(
            (content or f"{source}\0{chunk_id}").encode("utf-8")
        ).hexdigest()[:16]
        metadata: dict[str, Any] = {"stage": stage}
        if source:
            metadata["source"] = source
        if raw.get("title"):
            metadata["title"] = raw["title"]
        item: dict[str, Any] = {
            "itemId": chunk_id,
            "documentId": source or chunk_id,
            "documentVersion": f"sha256:{content_hash}",
            "chunkId": chunk_id,
            "content": content,
            "rank": rank,
            "metadata": metadata,
        }
        if "score" in raw:
            item["score"] = raw["score"]
        items.append(item)
    return items


def _stage_data(raw_trace: dict[str, Any], name: str) -> dict[str, Any] | None:
    stages = raw_trace.get("stages")
    if not isinstance(stages, list):
        return None
    for stage in reversed(stages):
        if isinstance(stage, dict) and stage.get("stage") == name:
            data = stage.get("data")
            return data if isinstance(data, dict) else {}
    return None


def _last_chunks(raw_trace: dict[str, Any], stage: str) -> list[dict[str, Any]]:
    data = _stage_data(raw_trace, stage)
    return _display_chunks(data.get("chunks") if data else None)


def _retrieval_payload(
    raw_trace: dict[str, Any],
    arguments: dict[str, Any],
) -> dict[str, Any]:
    metadata = raw_trace.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    final_chunks = _display_chunks(metadata.get("final_results"))
    dense = _last_chunks(raw_trace, "dense_retrieval")
    sparse = _last_chunks(raw_trace, "sparse_retrieval")
    fused = _last_chunks(raw_trace, "fusion")
    reranked = _last_chunks(raw_trace, "rerank")
    final = final_chunks or reranked or fused or dense or sparse
    initial = _display_chunks([*dense, *sparse])
    top_k = metadata.get("top_k")
    if not isinstance(top_k, int) or top_k < 1:
        candidate = arguments.get("top_k")
        top_k = candidate if isinstance(candidate, int) and candidate >= 1 else None
    payload: dict[str, Any] = {
        "items": _retrieval_items(final, stage="final"),
        "initialItems": _retrieval_items(initial, stage="initial"),
        "fusedItems": _retrieval_items(fused, stage="fusion"),
        "rerankedItems": _retrieval_items(reranked, stage="rerank"),
        "finalContextItems": _retrieval_items(final, stage="finalContext"),
        # query_knowledge_hub returns retrieval results and does not call an LLM.
        "actualGenerationContexts": [],
    }
    if top_k is not None:
        payload["topK"] = top_k
    return payload


def _stage_input(
    name: str,
    data: dict[str, Any],
    arguments: dict[str, Any],
    *,
    processed_keywords: Any = None,
) -> dict[str, Any]:
    if name == "initialization":
        return {
            "collection": data.get("collection") or arguments.get("collection"),
            "topK": arguments.get("top_k") or arguments.get("topK"),
        }
    if name == "query_processing":
        return {"query": data.get("original_query") or arguments.get("query")}
    if name == "dense_retrieval":
        return {
            "query": arguments.get("query"),
            "topK": data.get("top_k") or arguments.get("top_k"),
        }
    if name == "sparse_retrieval":
        keywords = processed_keywords
        if not isinstance(keywords, list):
            query = arguments.get("query")
            keywords = query.split() if isinstance(query, str) else []
        return {
            "keywords": keywords,
            "topK": data.get("top_k") or arguments.get("top_k"),
        }
    if name == "fusion":
        return {
            "inputLists": data.get("input_lists"),
            "topK": data.get("top_k") or arguments.get("top_k"),
        }
    if name == "rerank":
        return {
            "query": arguments.get("query"),
            "candidateCount": data.get("input_count"),
        }
    return arguments


def _stage_output(name: str, data: dict[str, Any]) -> dict[str, Any]:
    chunks = _display_chunks(data.get("chunks"))
    output: dict[str, Any] = {}
    if name == "initialization":
        output["collection"] = data.get("collection")
        output["coldStart"] = data.get("cold_start")
        return output
    if name == "query_processing":
        output["method"] = data.get("method")
        output["keywords"] = data.get("keywords", [])
        return output
    if "method" in data:
        output["method"] = data.get("method")
    if "provider" in data:
        output["provider"] = data.get("provider")
    if "result_count" in data:
        output["resultCount"] = data.get("result_count")
    elif chunks:
        output["resultCount"] = len(chunks)
    if "input_count" in data:
        output["inputCount"] = data.get("input_count")
    if "output_count" in data:
        output["outputCount"] = data.get("output_count")
    if "top_k" in data:
        output["topK"] = data.get("top_k")
    if "keyword_count" in data:
        output["keywordCount"] = data.get("keyword_count")
    if "error" in data:
        output["error"] = data.get("error")
    if chunks:
        output["chunks"] = chunks
    return output


def _span_window(
    stage: dict[str, Any],
    fallback: datetime,
) -> tuple[datetime, datetime, int]:
    ended = _parse_time(stage.get("timestamp")) or fallback
    elapsed = stage.get("elapsed_ms")
    elapsed_ms = float(elapsed) if isinstance(elapsed, (int, float)) else 0.0
    started = ended - timedelta(milliseconds=max(0.0, elapsed_ms))
    return started, ended, int(round(max(0.0, elapsed_ms)))


def _trace_payload(
    raw_trace: dict[str, Any] | None,
    *,
    skill: str,
    arguments: dict[str, Any],
    output_text: str,
    is_error: bool,
    started_at: str | None,
    ended_at: str | None,
    tool_call_id: str,
) -> tuple[dict[str, Any], str, str, int]:
    if skill == "query_knowledge_hub" and raw_trace is None:
        raise ValueError("query_knowledge_hub trace is missing")
    now = datetime.now(UTC)
    raw_started = _parse_time(raw_trace.get("started_at")) if raw_trace else None
    raw_finished = _parse_time(raw_trace.get("finished_at")) if raw_trace else None
    started = raw_started or _parse_time(started_at) or now
    ended = raw_finished or _parse_time(ended_at) or now
    if ended < started:
        ended = started
    status = "ERROR" if is_error else "OK"
    root_id = _span_id(tool_call_id, "root")
    spans: list[dict[str, Any]] = []
    metadata = (raw_trace or {}).get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    final_chunks = _display_chunks(metadata.get("final_results"))
    root_output: dict[str, Any]
    if skill == "query_knowledge_hub":
        root_output = {
            "resultCount": len(final_chunks),
            "finalResults": final_chunks,
        }
    else:
        root_output = {"text": output_text, "isError": is_error}
    spans.append(
        {
            "spanId": root_id,
            "spanType": "TOOL",
            "name": skill,
            "startedAt": started.isoformat(),
            "endedAt": ended.isoformat(),
            "status": status,
            "attributes": {
                "observationType": "TOOL",
                "toolCallId": tool_call_id,
                "input": arguments,
                "output": root_output,
            },
        }
    )
    stages = raw_trace.get("stages") if raw_trace else None
    processed = _stage_data(raw_trace, "query_processing") if raw_trace else None
    processed_keywords = processed.get("keywords") if processed else None
    if isinstance(stages, list):
        for index, stage in enumerate(stages, 1):
            if not isinstance(stage, dict):
                continue
            name = str(stage.get("stage") or "").strip()
            if not name:
                continue
            label, span_type, observation_type, parallel_group = STAGE_META.get(
                name, (name, "BASE", "CHAIN", None)
            )
            data = stage.get("data")
            data = data if isinstance(data, dict) else {}
            stage_start, stage_end, _elapsed = _span_window(stage, ended)
            stage_status = "ERROR" if is_error or data.get("error") else "OK"
            attributes: dict[str, Any] = {
                "observationType": observation_type,
                "stage": name,
                "input": _stage_input(
                    name,
                    data,
                    arguments,
                    processed_keywords=processed_keywords,
                ),
                "output": _stage_output(name, data),
            }
            spans.append(
                {
                    "spanId": _span_id(tool_call_id, f"{index}:{name}"),
                    "parentSpanId": root_id,
                    "spanType": span_type,
                    "name": label,
                    "startedAt": stage_start.isoformat(),
                    "endedAt": stage_end.isoformat(),
                    "status": stage_status,
                    "parallelGroup": parallel_group,
                    "attributes": attributes,
                }
            )
    trace = {
        "externalTraceId": (
            str(raw_trace.get("trace_id"))
            if raw_trace and raw_trace.get("trace_id")
            else tool_call_id
        ),
        "schema": "CUSTOM",
        "status": status,
        "spans": spans,
    }
    return trace, started.isoformat(), ended.isoformat(), _milliseconds(started, ended)


def build_evalhub_response(
    raw_trace: dict[str, Any] | None,
    *,
    skill: str,
    arguments: dict[str, Any],
    output_text: str,
    is_error: bool,
    started_at: str | None = None,
    ended_at: str | None = None,
    tool_call_id: str | None = None,
) -> dict[str, Any]:
    """Map one native Modular RAG skill execution into an EvalHub response."""
    if skill not in SKILL_NAMES:
        raise ValueError(f"unknown Modular RAG skill: {skill}")
    call_id = tool_call_id or f"rag-skill-{skill}"
    trace, started, ended, latency_ms = _trace_payload(
        raw_trace,
        skill=skill,
        arguments=arguments,
        output_text=output_text,
        is_error=is_error,
        started_at=started_at,
        ended_at=ended_at,
        tool_call_id=call_id,
    )
    final_metadata = (raw_trace or {}).get("metadata")
    final_metadata = final_metadata if isinstance(final_metadata, dict) else {}
    result_count = len(_display_chunks(final_metadata.get("final_results")))
    if skill == "query_knowledge_hub":
        tool_result: dict[str, Any] = {"resultCount": result_count}
    else:
        tool_result = {"text": output_text, "isError": is_error}
    if is_error:
        tool_result["message"] = output_text[:1000]
    response: dict[str, Any] = {
        "answer": output_text,
        "toolCalls": [
            {
                "toolCallId": call_id,
                "sequenceNo": 0,
                "toolName": skill,
                "arguments": arguments,
                "result": tool_result,
                "status": "ERROR" if is_error else "OK",
                "sideEffect": "READ",
                "latencyMs": latency_ms,
                "startedAt": started,
                "endedAt": ended,
            }
        ],
        "trace": trace,
        "latencyMs": latency_ms,
        "externalTraceId": trace["externalTraceId"],
    }
    if skill == "query_knowledge_hub":
        if raw_trace is None:
            raise ValueError("query_knowledge_hub trace is missing")
        response["retrieval"] = _retrieval_payload(raw_trace, arguments)
    return response


def _validate_arguments(skill: str, arguments: Any) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")
    if skill == "query_knowledge_hub":
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if len(query) > 8000:
            raise ValueError("query is too long")
        cleaned = dict(arguments)
        cleaned["query"] = query.strip()
        top_k = cleaned.get("top_k")
        if top_k is not None and (
            isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 20
        ):
            raise ValueError("top_k must be an integer from 1 to 20")
        collection = cleaned.get("collection")
        if collection is not None:
            if not isinstance(collection, str) or not collection.strip() or len(collection) > 128:
                raise ValueError("collection must be a short non-empty string")
            cleaned["collection"] = collection.strip()
        return cleaned
    if skill == "get_document_summary":
        doc_id = arguments.get("doc_id")
        if not isinstance(doc_id, str) or not doc_id.strip() or len(doc_id) > 256:
            raise ValueError("doc_id must be a short non-empty string")
        cleaned = dict(arguments)
        cleaned["doc_id"] = doc_id.strip()
        return cleaned
    include_stats = arguments.get("include_stats", True)
    if not isinstance(include_stats, bool):
        raise ValueError("include_stats must be a boolean")
    return {"include_stats": include_stats}


class RagRuntime:
    def __init__(self, rag_root: Path, *, default_collection: str, default_top_k: int) -> None:
        self.rag_root = rag_root.resolve()
        self.default_collection = default_collection
        self.default_top_k = default_top_k
        self._lock = threading.Lock()
        self._protocol: Any = None
        self._trace_path: Path | None = None

    def _ensure_loaded(self) -> None:
        if self._protocol is not None:
            return
        root = str(self.rag_root)
        if root not in sys.path:
            sys.path.insert(0, root)
        from src.core.trace.trace_collector import TraceCollector
        from src.mcp_server.protocol_handler import ProtocolHandler, _register_default_tools

        protocol = ProtocolHandler(
            server_name="modular-rag-mcp-server",
            server_version="0.1.0",
        )
        _register_default_tools(protocol)
        self._protocol = protocol
        self._trace_path = TraceCollector().path

    def skills(self) -> list[dict[str, Any]]:
        self._ensure_loaded()
        return [
            {
                "name": item.name,
                "description": item.description,
                "inputSchema": item.input_schema,
            }
            for item in self._protocol.tools.values()
        ]

    def execute(self, skill: str, raw_arguments: Any) -> dict[str, Any]:
        if skill not in SKILL_NAMES:
            raise ValueError(f"unknown Modular RAG skill: {skill}")
        arguments = _validate_arguments(skill, raw_arguments)
        self._ensure_loaded()
        with self._lock:
            before = self._file_size()
            started_at = _now_iso()
            result = asyncio.run(self._protocol.execute_tool(skill, arguments))
            ended_at = _now_iso()
            is_error = bool(getattr(result, "isError", False))
            blocks = getattr(result, "content", []) or []
            texts = [
                str(block.text)
                for block in blocks
                if getattr(block, "text", None) is not None
            ]
            output_text = (
                texts[0]
                if skill == "query_knowledge_hub" and texts
                else "\n\n".join(texts)
            )
            raw_trace = (
                self._read_new_trace(before, str(arguments.get("query") or ""))
                if skill == "query_knowledge_hub"
                else None
            )
        return build_evalhub_response(
            raw_trace,
            skill=skill,
            arguments=arguments,
            output_text=output_text,
            is_error=is_error,
            started_at=started_at,
            ended_at=ended_at,
            tool_call_id=f"rag-{skill}-{uuid.uuid4().hex}",
        )

    def _file_size(self) -> int:
        if self._trace_path is None or not self._trace_path.exists():
            return 0
        return self._trace_path.stat().st_size

    def _read_new_trace(self, offset: int, query: str) -> dict[str, Any] | None:
        if self._trace_path is None:
            return None
        if not self._trace_path.exists():
            return None
        size = self._trace_path.stat().st_size
        start = offset if size >= offset else 0
        with self._trace_path.open("rb") as handle:
            handle.seek(start)
            appended = handle.read()
        for raw_line in reversed(appended.decode("utf-8", errors="replace").splitlines()):
            try:
                candidate = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            if not isinstance(candidate, dict) or candidate.get("trace_type") != "query":
                continue
            metadata = candidate.get("metadata")
            metadata = metadata if isinstance(metadata, dict) else {}
            recorded_query = str(metadata.get("query") or "")
            if not query or recorded_query == query[:200]:
                return candidate
        return None


class BridgeHandler(BaseHTTPRequestHandler):
    server_version = "EvalHubModularRAGBridge/1.0"

    @property
    def runtime(self) -> RagRuntime:
        return self.server.runtime  # type: ignore[attr-defined]

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            names = [item["name"] for item in self.runtime.skills()]
            self._json(200, {"status": "ok", "service": "modular-rag-bridge", "skills": names})
            return
        if self.path == "/skills":
            self._json(200, {"data": self.runtime.skills()})
            return
        if self.path in {"/query", "/skill"}:
            self._json(
                200,
                {
                    "status": "ok",
                    "service": "modular-rag-bridge",
                    "skills": [item["name"] for item in self.runtime.skills()],
                },
            )
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path not in {"/query", "/skill"}:
            self._json(404, {"error": "not_found"})
            return
        try:
            payload = self._read_json()
            if self.path == "/query":
                skill = "query_knowledge_hub"
                arguments: dict[str, Any] = {
                    "query": payload.get("query"),
                    "top_k": payload.get("top_k", self.runtime.default_top_k),
                    "collection": payload.get(
                        "collection", self.runtime.default_collection
                    ),
                }
            else:
                skill = str(payload.get("skill") or payload.get("name") or "")
                arguments = payload.get("arguments") or {}
            response = self.runtime.execute(skill, arguments)
            if skill == "query_knowledge_hub" and response["toolCalls"][0]["status"] == "ERROR":
                self._json(502, response)
                return
            self._json(200, response)
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            print(
                f"modular-rag bridge error: {type(exc).__name__}",
                file=sys.stderr,
            )
            self._json(502, {"error": "modular_rag_skill_failed"})

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length <= 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("request body is empty or too large")
        body = self.rfile.read(length)
        try:
            payload = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("request body must be valid JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("request body must be a JSON object")
        return payload

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep request logs free of query strings and document content.
        print(f"{self.address_string()} {format % args}", file=sys.stderr)


def main() -> int:
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rag-root",
        default=None,
        help="Path to the local Modular RAG repository",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=59091)
    parser.add_argument("--collection", default="default")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("--host must be a loopback address")
    if not args.rag_root:
        parser.error("--rag-root is required")
    root = Path(args.rag_root).expanduser().resolve()
    if not (root / "src" / "mcp_server").is_dir():
        parser.error("--rag-root does not contain src/mcp_server")
    if not 1 <= args.top_k <= 20:
        parser.error("--top-k must be from 1 to 20")
    runtime = RagRuntime(root, default_collection=args.collection, default_top_k=args.top_k)
    runtime.skills()  # fail fast before accepting requests
    server = ThreadingHTTPServer((args.host, args.port), BridgeHandler)
    server.runtime = runtime  # type: ignore[attr-defined]
    print(
        f"Modular RAG bridge listening on http://{args.host}:{args.port}",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
