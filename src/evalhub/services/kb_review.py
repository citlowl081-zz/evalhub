from evalhub.adapters.http import ConfigurableHTTPAdapter, EndpointPolicy, effective_allowed_hosts
from evalhub.domain.models import TargetInput
from evalhub.evaluators.rag import KB_TOP_K, match_evidence, ranked_items
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime
from evalhub.secrets import EnvSecretResolver


def ranked(retrieval):
    return ranked_items(retrieval.items, KB_TOP_K)


def source(item):
    return {
        "documentId": item.document_id,
        "documentVersion": item.document_version,
        "chunkId": item.chunk_id,
        "documentName": item.metadata.get("documentName"),
        "rank": item.rank,
        "score": item.score,
        "content": item.content,
    }


async def preview(target, query, settings):
    config = target.adapter_config
    fields = config.get("static_fields") or {}
    if (
        not query.strip()
        or target.adapter_name != "configurable-http"
        or not config.get("endpoint", "").endswith("/retrieve")
        or not config.get("secret_ref")
        or not isinstance(fields, dict)
        or not fields.get("kb_id")
        or fields.get("top_k") != KB_TOP_K
        or set(fields) != {"kb_id", "top_k"}
        or config.get("method", "POST") != "POST"
        or config.get("request_mapping") != {"query": "query"}
        or config.get("response_mapping") != {"retrieval": "data.items", "trace": "data.trace"}
    ):
        raise ValueError(f"请使用已登记的 Top {KB_TOP_K} 知识库和有效问题")
    policy = EndpointPolicy(
        effective_allowed_hosts(config.get("allowed_hosts", []), settings.allowed_target_hosts),
        settings.allow_private_targets,
    )
    adapter = ConfigurableHTTPAdapter(policy=policy, secret_resolver=EnvSecretResolver())
    request = TargetExecutionRequest(
        run_id="preview",
        trial_id="preview",
        attempt_id="preview",
        target_version=target,
        target_input=TargetInput(query=query.strip()),
    )
    try:
        result = await adapter.execute(request, TargetRuntime(timeout_seconds=10))
    except (KeyError, ValueError, RuntimeError) as exc:
        raise ValueError("请检查知识库授权配置") from exc
    if result.status != "SUCCEEDED" or result.retrieval is None:
        raise ValueError("未取得检索结果，请检查授权、接口地址和返回格式")
    items = ranked(result.retrieval)
    if items is None:
        raise ValueError("检索名次不连续，采集不完整")
    return {"items": [source(i) for i in items]}


def review_row(case, execution):
    gold = getattr(case.evaluation_context.expected, "evidence", None) or []
    gold = [e for e in gold if getattr(e, "relevance_grade", 1) > 0]
    row = {
        "question": case.target_input.query,
        "gold": [e.locator.model_dump(mode="json", by_alias=True) for e in gold],
        "items": [],
        "rank": None,
        "traceId": execution.trace.trace_id if execution and execution.trace else None,
    }
    if not execution or execution.status not in ("SUCCEEDED", "PARTIAL"):
        return dict(
            row,
            status={
                "TARGET_FAILED": "接口失败",
                "TIMED_OUT": "超时",
                "PLATFORM_FAILED": "平台失败",
                "CANCELLED": "已取消",
            }.get(execution.status if execution else None, "未采集"),
        )
    if execution.retrieval is None:
        return dict(row, status="未采集")
    items = ranked(execution.retrieval)
    if items is None:
        return dict(row, status="采集不完整")
    if any(match_evidence(i, e, "chunk") is None for i in items for e in gold):
        return dict(row, status="定位证据不足", items=[source(i) for i in items])
    for i in items:
        hit = any(match_evidence(i, e, "chunk") for e in gold)
        row["items"].append(dict(source(i), hit=hit))
        if hit and row["rank"] is None:
            row["rank"] = i.rank
    return dict(row, status=("命中" if row["rank"] else "未命中") if gold else "缺标准证据")
