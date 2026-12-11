from __future__ import annotations

import json
from pathlib import Path

from evalhub.domain.models import CaseType, TestCase

DATASET = Path(__file__).resolve().parents[2] / "data" / "agent_candidate.jsonl"


def test_agent_candidate_dataset_size_coverage_and_isolation() -> None:
    records = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    cases = [TestCase.model_validate(record) for record in records]

    assert 30 <= len(cases) <= 50
    assert len({case.case_key for case in cases}) == len(cases)
    assert all(case.case_type == CaseType.AGENT for case in cases)
    coverage = {case.metadata["coverage"] for case in cases}
    assert {
        "single_step",
        "multi_step",
        "multiple_legal_paths",
        "tool_argument_error",
        "ownership_denied",
        "clarification",
        "illegal_refusal",
        "tool_timeout_recovery",
        "write_success_response_lost",
        "duplicate_side_effect",
        "state_final_answer_mismatch",
        "multi_turn",
        "false_success_response",
    } <= coverage
    assert all(
        case.metadata["reviewStatus"] == "UNREVIEWED_SYNTHETIC"
        and case.metadata["businessGoldenSet"] is False
        for case in cases
    )


def test_agent_candidate_target_input_does_not_leak_hidden_expectations() -> None:
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = TestCase.model_validate(json.loads(line))
        serialized = json.dumps(
            case.target_input.model_dump(mode="json", by_alias=True),
            ensure_ascii=False,
        )
        assert "evaluationContext" not in serialized
        assert "completionChecks" not in serialized
        assert "expected" not in serialized
        assert case.evaluation_context.expected.completion_checks
