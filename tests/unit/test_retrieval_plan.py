from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from evalhub.domain.models import RagExpected
from evalhub.services.evalhub import CaseType, EvalHubService, RagEvaluationMode


def test_dataset_plan_bypasses_empty_legacy_benchmark():
    service = Mock()
    service.repository.list_benchmarks.return_value = []
    service.create_benchmark_version.return_value.id = "new"
    EvalHubService._dataset_benchmark(service, "dataset", retrieval=True)
    args = service.create_benchmark_version.call_args.kwargs
    assert args["rag_mode"] == RagEvaluationMode.RETRIEVAL_ONLY
    assert args["evaluator_names"] == ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"]
    EvalHubService._dataset_benchmark(service, "other")
    assert service.create_benchmark_version.call_args.kwargs["evaluator_names"] == []


def test_missing_evidence_after_first_page():
    valid = SimpleNamespace(
        case_type=CaseType.RAG,
        target_input=SimpleNamespace(query="q"),
        evaluation_context=SimpleNamespace(
            expected=RagExpected.model_construct(evidence=[object()])
        ),
    )
    invalid = SimpleNamespace(
        case_type=CaseType.RAG,
        target_input=valid.target_input,
        evaluation_context=SimpleNamespace(expected={}),
    )
    with pytest.raises(ValueError, match="21"):
        EvalHubService._check_retrieval_cases([valid] * 20 + [invalid])
