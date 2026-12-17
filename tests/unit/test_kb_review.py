from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from evalhub.config import Settings
from evalhub.domain.models import (
    CaseType,
    EvidenceLocator,
    MetricStatus,
    RagEvaluationMode,
    RagExpected,
    RelevantEvidence,
    RetrievalItem,
    RetrievalObservation,
    TargetVersion,
)
from evalhub.services.evalhub import EvalHubService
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


def test_electric_kb_report_uses_the_shared_knowledge_review(monkeypatch):
    locator = EvidenceLocator(document_id="doc-1", document_version="1", chunk_id="c1")
    case = NS(
        case_key="case-1",
        case_type=CaseType.RAG,
        target_input=NS(query="绝缘电阻怎么测"),
        evaluation_context=NS(
            expected=RagExpected(
                evidence=[RelevantEvidence(locator=locator, relevance_grade=1)]
            )
        ),
    )
    execution = NS(
        status="SUCCEEDED",
        trace=NS(trace_id="trace-1"),
        retrieval=RetrievalObservation(
            items=[
                RetrievalItem(
                    item_id="c1",
                    document_id="doc-1",
                    document_version="1",
                    chunk_id="c1",
                    content="绝缘电阻",
                    rank=1,
                    metadata={"documentName": "规程.pdf"},
                )
            ]
        ),
    )
    trial = NS(
        case_key="case-1",
        id="trial-1",
        trial_index=0,
        execution_result_id="execution-1",
        evaluation_batch_id="batch-1",
    )
    batch = NS(id="batch-1")
    metric_result = NS(
        status=MetricStatus.PASSED,
        score=NS(
            metric_key="recall_at_k",
            value=NS(numeric=1.0),
            normalized=1.0,
            evidence={},
            reason=None,
        ),
    )
    run = NS(
        spec=NS(
            dataset_version_id="dataset-version-1",
            target_version_id="target-version-1",
            rag_mode=RagEvaluationMode.RETRIEVAL_ONLY,
        )
    )
    dataset = NS(cases=[case])
    target = TargetVersion(
        version=1,
        adapter_name="electric-kb",
        adapter_config={"kb_ids": ["kb-1"], "document_version": "1"},
    )

    class Repository:
        def get_run(self, run_id):
            assert run_id == "run-1"
            return run

        def get_summary(self, run_id):
            assert run_id == "run-1"
            return NS(model_dump=lambda mode: {"status": "COMPLETED"})

        def get_dataset(self, dataset_version_id):
            assert dataset_version_id == "dataset-version-1"
            return dataset

        def list_trials(self, run_id):
            assert run_id == "run-1"
            return [trial]

        def report_executions(self, trials):
            assert trials == [trial]
            return {"execution-1": execution}

        def report_results(self, batch_ids):
            return {}

        def list_batches(self, execution_result_id):
            assert execution_result_id == "execution-1"
            return [batch]

        def list_results(self, batch_id):
            assert batch_id == "batch-1"
            return [metric_result]

        def get_target(self, target_version_id):
            assert target_version_id == "target-version-1"
            return target

        def list_model_provider_versions(self):
            return []

    service = EvalHubService(Repository(), settings=Settings())
    monkeypatch.setattr(service, "_rag_attributions", lambda *_: [])
    monkeypatch.setattr(service, "run_agent_attributions", lambda *_: [])
    monkeypatch.setattr(service, "run_agent_stability", lambda *_: {})

    report = service.run_report("run-1")

    review = report["knowledgeReview"]
    assert review["mode"] == "在线检索"
    assert review["rows"][0]["caseKey"] == "case-1"
    assert review["rows"][0]["items"][0]["hit"] is True
    assert review["rows"][0]["items"][0]["documentName"] == "规程.pdf"
    assert report["metricResults"] == [
        {
            "trialId": "trial-1",
            "trialIndex": 0,
            "caseKey": "case-1",
            "metricKey": "recall_at_k",
            "status": "PASSED",
            "value": 1.0,
            "normalized": 1.0,
            "ratio": None,
            "reason": "",
        }
    ]
