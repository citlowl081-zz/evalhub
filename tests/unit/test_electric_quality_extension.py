from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from scripts.electric_quality_extension import METRICS, SPECS, build_records


def _source_fixture(path: Path) -> Path:
    rows = []
    for spec in SPECS:
        rows.append(
            {
                "caseKey": spec["basedOn"],
                "caseType": "RAG",
                "targetInput": {"query": f"source query {spec['basedOn']}"},
                "evaluationContext": {
                    "expected": {
                        "answer": "source answer",
                        "evidence": [
                            {
                                "locator": {
                                    "documentId": f"doc-{spec['basedOn']}",
                                    "documentVersion": "1",
                                    "chunkId": f"chunk-{spec['basedOn']}",
                                    "quote": "grounded quote",
                                },
                                "relevanceGrade": 1,
                            }
                        ],
                    },
                    "rubric": {},
                    "businessRules": [],
                },
                "metadata": {
                    "documentName": f"doc-{spec['basedOn']}.pdf",
                    "reviewStatus": "UNREVIEWED_CANDIDATE",
                    "scenario": "source scenario",
                },
            }
        )
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return path


def test_quality_extension_has_explicit_unreviewed_slice_design() -> None:
    assert len(SPECS) == 16
    assert len({spec["caseKey"] for spec in SPECS}) == 16
    assert Counter(spec["sourceType"] for spec in SPECS) == {
        "HISTORICAL_BADCASE": 6,
        "BOUNDARY": 5,
        "ADVERSARIAL_NOISE": 3,
        "DOCUMENT_GROUNDED_REWRITE": 2,
    }
    assert all(spec["query"].strip() and spec["answer"].strip() for spec in SPECS)


def test_build_records_keeps_grounded_evidence_and_sample_design(tmp_path: Path) -> None:
    source = _source_fixture(tmp_path / "source.json")

    records = build_records(source)

    assert len(records) == 16
    for spec, record in zip(SPECS, records, strict=True):
        metadata = record["metadata"]
        expected = record["evaluationContext"]["expected"]
        assert record["caseKey"] == spec["caseKey"]
        assert expected["evidence"][0]["locator"]["chunkId"] == f"chunk-{spec['basedOn']}"
        assert expected["answer"] == spec["answer"]
        assert metadata["reviewStatus"] == "UNREVIEWED_CANDIDATE"
        assert metadata["sourceType"] == spec["sourceType"]
        assert metadata["sampleDesign"]["scoring"] == METRICS
        assert record["evaluationContext"]["rubric"]["metricKeys"] == METRICS
        assert "REAL_REQUEST" not in spec["sourceType"]


def test_build_records_can_prepend_original_cases_without_rewriting_them(
    tmp_path: Path,
) -> None:
    source = _source_fixture(tmp_path / "source.json")

    records = build_records(source, include_base=True)

    assert len(records) == len(SPECS) * 2
    assert records[0]["caseKey"] == SPECS[0]["basedOn"]
    assert records[0]["metadata"]["sourceType"] == "V4_ORIGINAL_CANDIDATE"
    assert records[-1]["caseKey"] == SPECS[-1]["caseKey"]
