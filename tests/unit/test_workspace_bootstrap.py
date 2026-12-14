from __future__ import annotations

import pytest
from pydantic import ValidationError

from evalhub.api.schemas import WorkspaceBootstrapRequest
from evalhub.demos.agent import create_agent_cases
from evalhub.services.evalhub import _BOOTSTRAP_SPECS


def test_agent_demo_bootstrap_is_data_driven_and_uses_matching_cases() -> None:
    spec = _BOOTSTRAP_SPECS["agent_demo"]

    assert spec["review_status"] == "DEMO"
    factory = spec["case_factory"]
    cases = factory()

    assert factory is create_agent_cases
    assert [case.case_key for case in cases] == [
        "normal-completion",
        "argument-error",
        "permission-violation",
        "tool-recovery",
        "alternate-path",
        "false-success",
    ]
    assert all(case.metadata["reviewStatus"] == "DEMO" for case in cases)
    assert all(
        case.metadata["executionClass"] == "DETERMINISTIC_TEST_DOUBLE"
        for case in cases
    )


def test_workspace_bootstrap_request_rejects_unknown_kind() -> None:
    with pytest.raises(ValidationError):
        WorkspaceBootstrapRequest(kind="unknown")


def test_rag_demo_matches_advanced_corpus():
    from evalhub.demos.advanced_rag import corpus_chunks

    spec = _BOOTSTRAP_SPECS["rag_demo"]
    cases = spec["case_factory"]()
    assert 6 <= len(cases) <= 8
    assert spec["adapter_name"] == "advanced-rag"
    chunks = {chunk.chunk_id: chunk for chunk in corpus_chunks()}
    for case in cases:
        expected = case.evaluation_context.expected
        assert expected.answer
        for item in expected.evidence:
            loc = item.locator
            chunk = chunks[loc.chunk_id]
            assert loc.document_version == chunk.document_version
            assert loc.quote == chunk.text
