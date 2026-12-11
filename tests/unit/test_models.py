from __future__ import annotations

import pytest
from pydantic import ValidationError

from evalhub.domain.models import (
    AgentExpected,
    Capability,
    CaseType,
    DatasetVersion,
    EvaluationContext,
    EvidenceLocator,
    RagExpected,
    RelevantEvidence,
    TargetInput,
    TestCase,
    content_hash,
)


def make_rag_case(case_key: str = "rag-1") -> TestCase:
    return TestCase(
        case_key=case_key,
        case_type=CaseType.RAG,
        target_input=TargetInput(query="退款期限是什么？"),
        evaluation_context=EvaluationContext(
            expected=RagExpected(
                answer="30 天",
                evidence=[
                    RelevantEvidence(
                        locator=EvidenceLocator(
                            document_id="policy",
                            document_version="v1",
                            chunk_id="policy#1",
                            quote="退款期限为 30 天。",
                        )
                    )
                ],
            )
        ),
    )


def test_dataset_version_json_round_trip_preserves_protocol() -> None:
    dataset = DatasetVersion(version=1, cases=[make_rag_case()])

    restored = DatasetVersion.model_validate_json(dataset.model_dump_json())

    assert restored == dataset
    assert restored.content_sha256 == dataset.content_sha256
    assert restored.cases[0].target_input.query == "退款期限是什么？"


def test_dataset_version_rejects_duplicate_case_keys() -> None:
    with pytest.raises(ValidationError, match="case_key values must be unique"):
        DatasetVersion(version=1, cases=[make_rag_case("same"), make_rag_case("same")])


def test_dataset_version_rejects_tampered_content_with_stale_hash() -> None:
    dataset = DatasetVersion(version=1, cases=[make_rag_case()])
    payload = dataset.model_dump(mode="json")
    payload["cases"][0]["targetInput"]["query"] = "tampered"

    with pytest.raises(ValidationError, match="DatasetVersion hash mismatch"):
        DatasetVersion.model_validate(payload)


def test_dataset_content_hash_ignores_generated_case_ids() -> None:
    first = DatasetVersion(version=1, cases=[make_rag_case()])
    second = DatasetVersion(version=1, cases=[make_rag_case()])

    assert first.cases[0].id != second.cases[0].id
    assert first.content_sha256 == second.content_sha256


def test_target_input_rejects_evaluation_only_fields() -> None:
    with pytest.raises(ValidationError):
        TargetInput.model_validate(
            {
                "query": "退款期限是什么？",
                "expected": {"answer": "30 天"},
                "gold_contexts": ["退款期限为 30 天。"],
            }
        )


def test_agent_expected_schema_is_serializable() -> None:
    case = TestCase(
        case_key="agent-1",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="取消订单"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected.model_validate(
                {
                    "completionChecks": [
                        {"path": "orders.1.status", "equals": "cancelled"}
                    ]
                }
            )
        ),
    )

    restored = TestCase.model_validate_json(case.model_dump_json())

    assert isinstance(restored.evaluation_context.expected, AgentExpected)
    assert restored.evaluation_context.expected.completion_checks[0].path == "orders.1.status"


def test_dataset_hash_sorts_capability_sets() -> None:
    first = make_rag_case()
    second = make_rag_case()
    first.capabilities = {Capability.TOOLS, Capability.RETRIEVAL}
    second.capabilities = {Capability.RETRIEVAL, Capability.TOOLS}

    left = DatasetVersion(version=1, cases=[first])
    right = DatasetVersion(version=1, cases=[second])

    assert left.content_sha256 == right.content_sha256


def test_dataset_hash_accepts_phase2_case_payload() -> None:
    case = make_rag_case()
    dataset = DatasetVersion(version=1, cases=[case])
    legacy_hash = content_hash(
        [case.model_dump(mode="json", exclude={"id"})]
    )
    payload = dataset.model_dump(mode="json")
    payload["contentSha256"] = legacy_hash

    restored = DatasetVersion.model_validate(payload)

    assert restored.content_sha256 == legacy_hash
