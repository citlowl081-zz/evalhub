from __future__ import annotations

import json

import pytest

from evalhub.application.provenance import (
    execution_class_for_adapter,
    public_secret_ref,
    worker_can_execute,
)
from evalhub.domain.models import CaseType
from evalhub.services.evalhub import parse_dataset_file


def test_json_dataset_accepts_an_array_without_treating_it_as_jsonl() -> None:
    payload = json.dumps(
        [
            {
                "caseKey": "json-1",
                "caseType": "LLM",
                "targetInput": {"query": "hello"},
                "evaluationContext": {"expected": {"answer": "hi"}},
            }
        ]
    ).encode()

    cases = parse_dataset_file("cases.json", payload, CaseType.LLM)

    assert cases[0].case_key == "json-1"
    assert cases[0].case_type == CaseType.LLM


def test_dataset_import_rejects_unsupported_files() -> None:
    with pytest.raises(ValueError, match="JSON, JSONL, and CSV"):
        parse_dataset_file("notes.txt", b"{}", CaseType.RAG)


def test_adapter_provenance_does_not_infer_a_real_model() -> None:
    assert execution_class_for_adapter("scripted-agent") == "DETERMINISTIC_TEST_DOUBLE"
    assert execution_class_for_adapter("openai-compatible-agent") == "EXTERNAL_UNVALIDATED"
    assert execution_class_for_adapter("python-function") == "LIBRARY_ONLY"
    assert worker_can_execute("python-function") is False
    assert worker_can_execute("deterministic-bm25-rag") is True
    assert execution_class_for_adapter("customs-gateway") == "EXTERNAL_UNVALIDATED"
    assert worker_can_execute("customs-gateway") is True
    assert execution_class_for_adapter("electric-kb") == "EXTERNAL_UNVALIDATED"
    assert worker_can_execute("electric-kb") is True
    assert public_secret_ref("env://EVALHUB_JUDGE_API_KEY") == "env://EVALHUB_JUDGE_API_KEY"
    assert public_secret_ref("plaintext-secret-value") == "<redacted>"
