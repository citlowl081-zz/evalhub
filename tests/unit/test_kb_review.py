from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from evalhub.domain.models import RetrievalItem, TargetVersion
from evalhub.services.kb_review import preview, review_row


def item(rank, version="1"):
    return RetrievalItem(
        item_id=str(rank), rank=rank, document_id="d", document_version=version, chunk_id="a"
    )


def test_review():
    gold = item(1)
    case = NS(
        target_input=NS(query="q"), evaluation_context=NS(expected=NS(evidence=[NS(locator=gold)]))
    )
    execution = NS(status="SUCCEEDED", trace=None, retrieval=NS(items=[item(2), item(1, "2")]))
    assert review_row(case, execution)["rank"] == 2
    execution.retrieval.items = [item(1, "2")]
    assert review_row(case, execution)["status"] == "未命中"
    execution.retrieval.items = []
    assert review_row(case, execution)["status"] == "未命中"
    execution.retrieval = None
    assert review_row(case, execution)["status"] == "未采集"
    execution.status = "TARGET_FAILED"
    assert review_row(case, execution)["status"] == "接口失败"


@pytest.mark.asyncio
async def test_preview(monkeypatch):
    target = TargetVersion(
        version=1,
        adapter_name="configurable-http",
        adapter_config={
            "endpoint": "https://example.org/retrieve",
            "secret_ref": "env://TEST_REF",
            "static_fields": {"kb_id": "a", "top_k": 3},
            "request_mapping": {"query": "query"},
            "response_mapping": {"retrieval": "data.items", "trace": "data.trace"},
        },
    )
    execute = AsyncMock(
        return_value=NS(status="SUCCEEDED", retrieval=NS(items=[item(i) for i in (4, 3, 2, 1)]))
    )
    monkeypatch.setattr("evalhub.services.kb_review.ConfigurableHTTPAdapter.execute", execute)
    result = await preview(
        target, "q", NS(allowed_target_hosts=["example.org"], allow_private_targets=False)
    )
    assert [r["rank"] for r in result["items"]] == [1, 2, 3]
    assert execute.call_args.args[0].target_input.query == "q"


def test_review_incomplete_rank():
    case = NS(target_input=NS(query='q'), evaluation_context=NS(expected=NS(evidence=[])))
    execution = NS(status='SUCCEEDED', trace=None, retrieval=NS(items=[item(5)]))
    row = review_row(case, execution)
    assert row['items'] == []
    assert row['status'] == '采集不完整'
