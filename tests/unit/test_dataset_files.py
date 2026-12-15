import io
import json
import zipfile

import pytest

from evalhub.application.dataset_files import (
    apply_case_edit,
    build_dataset_structure,
    describe_dataset_style,
    evaluation_field_names,
    parse_dataset_bundle,
    present_target_input,
)
from evalhub.domain.models import CaseType
from evalhub.services.evalhub import parse_dataset_file


def _case_payload() -> dict:
    return {
        "id": "lq-resin",
        "fictional": True,
        "scenario": "向韩国关联方销售工业涂料用丙烯酸树脂的制造企业",
        "input": {
            "companyName": "青岛澜桥新材料有限公司",
            "productDescription": "工业涂料用丙烯酸树脂",
            "mainBusiness": "生产工业涂料用丙烯酸树脂",
            "auditReport": "青岛澜桥新材料有限公司_2024年度审计报告.pdf",
        },
        "expected": {
            "finance": {"2024": {"financial_profit_statement": {"operating_revenue": 97520000}}},
            "report_must_mention": ["转让定价方法"],
        },
    }


def test_transfer_pricing_case_keeps_expected_out_of_target_input() -> None:
    cases = parse_dataset_file(
        "case.json",
        json.dumps(_case_payload()).encode(),
        CaseType.AGENT,
    )

    case = cases[0]
    dumped = case.target_input.model_dump(mode="json")
    assert case.case_key == "lq-resin"
    assert case.case_type == CaseType.AGENT
    assert "青岛澜桥新材料有限公司" in (case.target_input.query or "")
    assert dumped["options"]["companyName"] == "青岛澜桥新材料有限公司"
    assert "operating_revenue" not in json.dumps(dumped)
    assert case.evaluation_context.expected["finance"]["2024"]["financial_profit_statement"][
        "operating_revenue"
    ] == 97520000
    assert case.metadata["reviewStatus"] == "UNREVIEWED_SYNTHETIC"
    assert "contentBase64" not in case.target_input.options["auditReport"]


def test_manifest_alone_asks_for_the_folder() -> None:
    payload = {
        "name": "海关转让定价完整链路评测集",
        "cases": [
            {
                "id": "lq-resin",
                "path": "lq-resin/case.json",
                "auditReport": "lq-resin/report.pdf",
            }
        ],
    }
    with pytest.raises(ValueError, match="manifest"):
        parse_dataset_file("manifest.json", json.dumps(payload).encode(), CaseType.AGENT)


def test_zip_bundle_attaches_the_audit_report_without_copying_gold_numbers() -> None:
    pdf = b"%PDF-1.4 audit"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("datasets/manifest.json", json.dumps({
            "cases": [{
                "id": "lq-resin",
                "path": "lq-resin/case.json",
                "auditReport": "lq-resin/青岛澜桥新材料有限公司_2024年度审计报告.pdf",
            }]
        }))
        archive.writestr("datasets/lq-resin/case.json", json.dumps(_case_payload()))
        archive.writestr("datasets/lq-resin/青岛澜桥新材料有限公司_2024年度审计报告.pdf", pdf)
        archive.writestr("datasets/build_cases.py", "print('ignore')")

    cases = parse_dataset_file("customs.zip", buffer.getvalue(), CaseType.AGENT)

    report = cases[0].target_input.options["auditReport"]
    assert report["filename"].endswith(".pdf")
    assert report["sha256"]
    assert report["contentBase64"]
    assert "97520000" not in json.dumps(cases[0].target_input.model_dump(mode="json"))
    assert cases[0].metadata["tags"] == ["虚构评测", "含审计报告"]


def test_case_listing_names_expected_fields_and_hides_pdf_bytes() -> None:
    names = evaluation_field_names(
        {"expected": {"finance": {"2024": {"operating_revenue": 1}}, "profile": {}}}
    )
    presented = present_target_input(
        {
            "query": "企业",
            "options": {
                "companyName": "澜桥",
                "auditReport": {"filename": "report.pdf", "contentBase64": "AAAA", "sha256": "abc"},
            },
        }
    )

    assert names == ["finance", "profile"]
    assert "contentBase64" not in json.dumps(presented)
    assert presented["options"]["auditReport"]["attached"] is True
    assert presented["options"]["companyName"] == "澜桥"


def test_folder_imports_every_csv_and_json_and_ignores_loose_pdfs() -> None:
    cases = parse_dataset_bundle(
        [
            ("notes.pdf", b"%PDF"),
            ("a.csv", "query,expected\n第一问,答案甲\n".encode()),
            (
                "nested/b.json",
                json.dumps([{"id": "b", "query": "第二问", "expected": "答案乙"}]).encode(),
            ),
        ],
        CaseType.LLM,
    )

    assert [case.case_key for case in cases] == ["0", "b"]
    assert cases[0].target_input.query == "第一问"
    assert cases[0].metadata["sourceFormat"] == "csv"
    assert cases[1].metadata["sourceFormat"] == "json"
    assert cases[1].evaluation_context.expected.answer == "答案乙"
    assert describe_dataset_style(["csv", "nested/b.json", "notes.pdf"]) == "JSON、CSV"


def test_bundle_rejects_paths_that_escape_the_archive() -> None:
    with pytest.raises(ValueError, match="escapes"):
        parse_dataset_bundle([("../secret.json", b"{}")], CaseType.RAG)


def test_structure_groups_source_folders_without_gold_or_pdf_bytes() -> None:
    cases = parse_dataset_file("customs.zip", _zip_bytes(), CaseType.AGENT)
    case = cases[0]
    structure = build_dataset_structure(
        [
            {
                "id": case.id,
                "caseKey": case.case_key,
                "caseType": case.case_type.value,
                "targetInput": case.target_input.model_dump(mode="json"),
                "evaluationFieldNames": ["finance", "profile"],
                "metadata": case.metadata,
            }
        ]
    )

    rendered = json.dumps(structure)
    assert structure[0]["name"] == "datasets/lq-resin"
    assert structure[0]["cases"][0]["path"].endswith("lq-resin/case.json")
    assert structure[0]["cases"][0]["attachment"]["attached"] is True
    assert "97520000" not in rendered
    assert "contentBase64" not in rendered


def test_case_edit_changes_text_fields_and_keeps_attachment_and_expected() -> None:
    case = parse_dataset_file(
        "case.json",
        json.dumps(_case_payload()).encode(),
        CaseType.AGENT,
    )[0]
    edited = apply_case_edit(
        case,
        query="新的查询",
        fields={"companyName": "新公司"},
    )

    assert edited.target_input.query == "新的查询"
    assert edited.target_input.options["companyName"] == "新公司"
    assert edited.target_input.options["auditReport"]["filename"].endswith(".pdf")
    assert edited.evaluation_context.expected["finance"]["2024"]["financial_profit_statement"][
        "operating_revenue"
    ] == 97520000
    with pytest.raises(ValueError, match="附件"):
        apply_case_edit(case, query=None, fields={"auditReport": "replaced"})


def _zip_bytes() -> bytes:
    pdf = b"%PDF-1.4 audit"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "datasets/manifest.json",
            json.dumps(
                {
                    "cases": [
                        {
                            "id": "lq-resin",
                            "path": "lq-resin/case.json",
                            "auditReport": "lq-resin/青岛澜桥新材料有限公司_2024年度审计报告.pdf",
                        }
                    ]
                }
            ),
        )
        archive.writestr("datasets/lq-resin/case.json", json.dumps(_case_payload()))
        archive.writestr("datasets/lq-resin/青岛澜桥新材料有限公司_2024年度审计报告.pdf", pdf)
    return buffer.getvalue()
