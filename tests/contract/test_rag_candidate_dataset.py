from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from evalhub.domain.models import CaseType, RagExpected, TestCase


def test_rag_candidate_dataset_is_reviewable_and_contract_valid() -> None:
    path = Path("data/rag_golden_candidate.jsonl")
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    cases = [TestCase.model_validate(record) for record in records]

    assert 30 <= len(cases) <= 50
    assert len({case.case_key for case in cases}) == len(cases)
    assert all(case.case_type == CaseType.RAG for case in cases)
    assert all(
        case.metadata["reviewStatus"] == "UNREVIEWED_CANDIDATE"
        for case in cases
    )
    categories = Counter(case.metadata["category"] for case in cases)
    assert categories["single-document"] >= 5
    assert categories["multi-document"] >= 2
    assert categories["unanswerable"] >= 5
    assert categories["conflicting-information"] >= 1
    assert categories["table"] >= 3
    for case in cases:
        expected = case.evaluation_context.expected
        assert isinstance(expected, RagExpected)
        if expected.answerable:
            assert expected.answer
            assert expected.answer_claims
            assert expected.evidence
            assert expected.gold_contexts
        else:
            assert expected.should_refuse is True
            assert not expected.evidence
