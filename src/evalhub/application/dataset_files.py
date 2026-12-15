from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import zipfile
from pathlib import PurePosixPath
from typing import Any

from evalhub.domain.models import CaseType, EvaluationContext, TargetInput, TestCase

BUNDLE_LIMIT_BYTES = 10 * 1024 * 1024
MAX_BUNDLE_FILES = 100
_STYLE_ORDER = ("json", "jsonl", "csv", "transfer-pricing-case")
_STYLE_LABELS = {
    "json": "JSON",
    "jsonl": "JSONL",
    "csv": "CSV",
    "zip": "ZIP",
    "transfer-pricing-case": "海关用例",
}


def describe_dataset_style(markers: list[str]) -> str:
    seen: list[str] = []
    for marker in markers:
        key = _style_key(marker)
        if key and key not in seen:
            seen.append(key)
    ordered = [item for item in _STYLE_ORDER if item in seen]
    ordered.extend(item for item in seen if item not in ordered)
    labels = [_STYLE_LABELS[item] for item in ordered]
    return "、".join(labels) if labels else "未记录"


def _style_key(marker: str) -> str:
    key = marker.strip().lower().replace("\\", "/")
    if key in _STYLE_LABELS:
        return key
    name = key.rsplit("/", 1)[-1]
    if name in {"case.json", "manifest.json"}:
        return "transfer-pricing-case"
    if name.endswith(".jsonl"):
        return "jsonl"
    if name.endswith(".json"):
        return "json"
    if name.endswith(".csv"):
        return "csv"
    return ""


def _stamp_source_format(cases: list[TestCase], filename: str) -> list[TestCase]:
    style = _style_key(filename)
    if not style or style == "transfer-pricing-case":
        return cases
    stamped: list[TestCase] = []
    for case in cases:
        if case.metadata.get("sourceFormat"):
            stamped.append(case)
            continue
        stamped.append(
            case.model_copy(update={"metadata": {**case.metadata, "sourceFormat": style}})
        )
    return stamped


def parse_uploaded_dataset(
    filename: str,
    content: bytes,
    case_type: CaseType,
) -> list[TestCase]:
    if len(content) > BUNDLE_LIMIT_BYTES:
        raise ValueError("dataset file exceeds 10MB limit")
    if filename.lower().endswith(".zip"):
        return parse_dataset_bundle(read_zip_entries(content), case_type)
    return parse_text_dataset(filename, content, case_type)


def parse_dataset_bundle(
    entries: list[tuple[str, bytes]],
    case_type: CaseType,
) -> list[TestCase]:
    indexed = _index_entries(entries)
    if not indexed:
        raise ValueError("dataset file is empty")
    manifests = [
        key for key in indexed if key == "manifest.json" or key.endswith("/manifest.json")
    ]
    if len(manifests) > 1:
        raise ValueError("找到多份 manifest.json")
    if len(manifests) == 1:
        return _cases_from_manifest(manifests[0], indexed, case_type)
    case_keys = sorted(key for key in indexed if key == "case.json" or key.endswith("/case.json"))
    if case_keys:
        return [
            _case_from_file(key, indexed, case_type, require_attachment=True) for key in case_keys
        ]
    documents = sorted(
        (key, value)
        for key, value in indexed.items()
        if key.lower().endswith((".json", ".jsonl", ".csv"))
    )
    if not documents:
        raise ValueError(
            "没有可解析的 JSON、JSONL 或 CSV。PDF 等附件需要和 case.json 或 manifest.json 放在一起"
        )
    cases: list[TestCase] = []
    for name, payload in documents:
        try:
            cases.extend(parse_text_dataset(name, payload, case_type))
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
    return cases


def parse_text_dataset(
    filename: str,
    content: bytes,
    case_type: CaseType,
) -> list[TestCase]:
    if len(content) > BUNDLE_LIMIT_BYTES:
        raise ValueError("dataset file exceeds 10MB limit")
    text = content.decode("utf-8-sig")
    lowered = filename.lower()
    if lowered.endswith(".jsonl"):
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif lowered.endswith(".json"):
        parsed = json.loads(text)
        if _is_path_manifest(parsed):
            raise ValueError("这个 manifest 需要和用例、审计报告一起导入，请上传 ZIP 或选择文件夹")
        if isinstance(parsed, list):
            records = parsed
        elif isinstance(parsed, dict) and isinstance(parsed.get("cases"), list):
            records = parsed["cases"]
        elif isinstance(parsed, dict):
            records = [parsed]
        else:
            raise ValueError("JSON dataset must be an object or an array")
    elif lowered.endswith(".csv"):
        records = list(csv.DictReader(io.StringIO(text)))
    else:
        raise ValueError("only JSON, JSONL, and CSV are supported")
    if not records:
        raise ValueError("dataset file is empty")
    cases: list[TestCase] = []
    for index, record in enumerate(records):
        if isinstance(record, dict) and _is_transfer_case(record):
            cases.append(
                transfer_case(
                    record,
                    case_type,
                    {},
                    "",
                    require_attachment=False,
                )
            )
            continue
        if isinstance(record, dict) and "caseKey" in record:
            record = record | {"caseType": record.get("caseType", case_type.value)}
            cases.append(TestCase.model_validate(record))
            continue
        if not isinstance(record, dict):
            raise ValueError("dataset record must be an object")
        cases.append(
            TestCase(
                case_key=str(record.get("case_key") or record.get("id") or index),
                case_type=case_type,
                target_input={"query": record.get("query") or record.get("input") or ""},
                evaluation_context={
                    "expected": {
                        "answer": record.get("expected") or record.get("expected_answer") or ""
                    }
                },
                metadata=_json_field(record.get("metadata_json")),
            )
        )
    return _stamp_source_format(cases, filename)


def read_zip_entries(content: bytes) -> list[tuple[str, bytes]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValueError("ZIP 无法打开") from exc
    entries: list[tuple[str, bytes]] = []
    total = 0
    with archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) > MAX_BUNDLE_FILES:
            raise ValueError("dataset bundle has too many files")
        for info in infos:
            if info.flag_bits & 0x1:
                raise ValueError("加密 ZIP 不能导入")
            total += info.file_size
            if total > BUNDLE_LIMIT_BYTES:
                raise ValueError("dataset file exceeds 10MB limit")
            entries.append((_safe_relative(info.filename), archive.read(info)))
    return entries


def transfer_case(
    record: dict[str, Any],
    case_type: CaseType,
    indexed: dict[str, bytes],
    directory: str,
    *,
    require_attachment: bool,
    declared_report: str = "",
    source_path: str = "",
) -> TestCase:
    raw_input = record.get("input")
    expected = record.get("expected")
    if not isinstance(raw_input, dict) or not isinstance(expected, dict):
        raise ValueError("用例需要 input 和 expected 对象")
    case_key = str(record.get("id") or record.get("case_key") or "").strip()
    if not case_key:
        raise ValueError("用例缺少 id")
    report_name = str(raw_input.get("auditReport") or "").strip()
    blob = _report_bytes(indexed, directory, report_name, declared_report)
    if report_name and require_attachment and blob is None:
        raise ValueError(f"缺少审计报告 {report_name}")
    options = dict(raw_input)
    if report_name:
        attachment: dict[str, Any] = {"filename": report_name}
        if blob is not None:
            attachment["mediaType"] = "application/pdf"
            attachment["sha256"] = hashlib.sha256(blob).hexdigest()
            attachment["contentBase64"] = base64.b64encode(blob).decode("ascii")
        options["auditReport"] = attachment
    scenario = str(record.get("scenario") or "").strip()
    company = str(raw_input.get("companyName") or "").strip()
    business = str(
        raw_input.get("mainBusiness") or raw_input.get("productDescription") or ""
    ).strip()
    query = "\n".join(part for part in (scenario, company, business) if part)
    fictional = record.get("fictional") is True
    tags: list[str] = []
    if fictional:
        tags.append("虚构评测")
    if blob is not None:
        tags.append("含审计报告")
    metadata: dict[str, Any] = {"sourceFormat": "transfer-pricing-case"}
    if source_path:
        metadata["sourcePath"] = source_path
    if scenario:
        metadata["scenario"] = scenario
    if fictional:
        metadata["fictional"] = True
        metadata["reviewStatus"] = "UNREVIEWED_SYNTHETIC"
    if tags:
        metadata["tags"] = tags
    return TestCase(
        case_key=case_key[:200],
        case_type=case_type,
        target_input=TargetInput(query=query or case_key, options=options),
        evaluation_context=EvaluationContext.model_validate({"expected": expected}),
        metadata=metadata,
    )


def _cases_from_manifest(
    manifest_key: str,
    indexed: dict[str, bytes],
    case_type: CaseType,
) -> list[TestCase]:
    parsed = json.loads(indexed[manifest_key].decode("utf-8-sig"))
    items = parsed.get("cases") if isinstance(parsed, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("manifest 没有用例")
    base = manifest_key.rsplit("/", 1)[0] if "/" in manifest_key else ""
    cases: list[TestCase] = []
    for item in items:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("manifest 用例缺少 path")
        case_path = _join(base, str(item["path"]))
        if case_path not in indexed:
            raise ValueError(f"缺少用例文件 {case_path}")
        record = json.loads(indexed[case_path].decode("utf-8-sig"))
        if not isinstance(record, dict):
            raise ValueError(f"{case_path} 不是用例对象")
        directory = case_path.rsplit("/", 1)[0] if "/" in case_path else ""
        report = str(item.get("auditReport") or "")
        cases.append(
            transfer_case(
                record,
                case_type,
                indexed,
                directory,
                require_attachment=True,
                declared_report=_join(base, report) if report else "",
                source_path=case_path,
            )
        )
    return cases


def _case_from_file(
    key: str,
    indexed: dict[str, bytes],
    case_type: CaseType,
    *,
    require_attachment: bool,
) -> TestCase:
    record = json.loads(indexed[key].decode("utf-8-sig"))
    if not isinstance(record, dict):
        raise ValueError(f"{key} 不是用例对象")
    directory = key.rsplit("/", 1)[0] if "/" in key else ""
    return transfer_case(
        record,
        case_type,
        indexed,
        directory,
        require_attachment=require_attachment,
        source_path=key,
    )


def _report_bytes(
    indexed: dict[str, bytes],
    directory: str,
    report_name: str,
    declared_report: str,
) -> bytes | None:
    if declared_report and declared_report in indexed:
        return indexed[declared_report]
    if not report_name:
        return None
    sibling = _join(directory, report_name) if directory else report_name
    if sibling in indexed:
        return indexed[sibling]
    matches = [key for key in indexed if key == report_name or key.endswith(f"/{report_name}")]
    if len(matches) > 1:
        raise ValueError(f"审计报告 {report_name} 对应多个文件")
    if len(matches) == 1:
        return indexed[matches[0]]
    return None


def _is_path_manifest(parsed: Any) -> bool:
    if not isinstance(parsed, dict):
        return False
    cases = parsed.get("cases")
    if not isinstance(cases, list) or not cases or not isinstance(cases[0], dict):
        return False
    sample = cases[0]
    return "path" in sample and "caseKey" not in sample and "targetInput" not in sample


def _is_transfer_case(record: dict[str, Any]) -> bool:
    return (
        "caseKey" not in record
        and "targetInput" not in record
        and isinstance(record.get("input"), dict)
        and isinstance(record.get("expected"), dict)
    )


def _index_entries(entries: list[tuple[str, bytes]]) -> dict[str, bytes]:
    if len(entries) > MAX_BUNDLE_FILES:
        raise ValueError("dataset bundle has too many files")
    indexed: dict[str, bytes] = {}
    total = 0
    for raw_name, content in entries:
        total += len(content)
        if total > BUNDLE_LIMIT_BYTES:
            raise ValueError("dataset file exceeds 10MB limit")
        name = _safe_relative(raw_name)
        if not name:
            continue
        if name in indexed:
            raise ValueError(f"重复文件 {name}")
        indexed[name] = content
    return indexed


def _join(base: str, relative: str) -> str:
    relative_safe = _safe_relative(relative)
    if not base:
        return relative_safe
    return _safe_relative(f"{base}/{relative_safe}")


def _safe_relative(name: str) -> str:
    cleaned = name.replace("\\", "/").strip()
    if not cleaned:
        return ""
    path = PurePosixPath(cleaned)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("dataset path escapes the bundle")
    return "/".join(part for part in path.parts if part not in {"", "."})


def evaluation_field_names(context: Any) -> list[str]:
    if not isinstance(context, dict):
        return []
    expected = context.get("expected")
    if isinstance(expected, dict):
        return sorted(str(key) for key in expected)
    if expected in (None, "", [], {}):
        return []
    return ["expected"]


def build_dataset_structure(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    folders: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for case in cases:
        folder = _structure_folder(case)
        if folder not in folders:
            folders[folder] = []
            order.append(folder)
        folders[folder].append(_structure_case(case))
    return [{"name": name, "path": name, "cases": folders[name]} for name in order]


def apply_case_edit(
    case: TestCase,
    *,
    query: str | None,
    fields: dict[str, Any],
) -> TestCase:
    target = case.target_input.model_dump(mode="json")
    if query is not None:
        cleaned = query.strip()
        if not cleaned and not target.get("messages"):
            raise ValueError("查询文本不能为空")
        target["query"] = cleaned
    options = dict(target.get("options") or {})
    for key, value in fields.items():
        if key in {"auditReport", "contentBase64", "expected", "evaluationContext"}:
            raise ValueError("附件和评测字段不能在结构里修改")
        previous = options.get(key)
        if isinstance(previous, (dict, list)):
            raise ValueError(f"{key} 不是可直接修改的文本字段")
        options[key] = _coerce_edited_value(previous, value)
    if options or "options" in target:
        target["options"] = options
    return case.model_copy(update={"target_input": TargetInput.model_validate(target)})


def present_target_input(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    presented = dict(value)
    options = presented.get("options")
    if not isinstance(options, dict):
        return presented
    next_options = dict(options)
    report = next_options.get("auditReport")
    if isinstance(report, dict) and "contentBase64" in report:
        next_report = {key: item for key, item in report.items() if key != "contentBase64"}
        next_report["attached"] = bool(report.get("contentBase64"))
        next_options["auditReport"] = next_report
    presented["options"] = next_options
    return presented


def _structure_folder(case: dict[str, Any]) -> str:
    metadata = case.get("metadata") if isinstance(case.get("metadata"), dict) else {}
    source = str(metadata.get("sourcePath") or "").replace("\\", "/")
    if "/" in source:
        return source.rsplit("/", 1)[0]
    return str(case.get("caseKey") or "未分组")


def _structure_case(case: dict[str, Any]) -> dict[str, Any]:
    presented = present_target_input(case.get("targetInput"))
    target = presented if isinstance(presented, dict) else {}
    options = target.get("options") if isinstance(target.get("options"), dict) else {}
    report = options.get("auditReport") if isinstance(options.get("auditReport"), dict) else None
    metadata = case.get("metadata") if isinstance(case.get("metadata"), dict) else {}
    fields = []
    for key, value in options.items():
        if key == "auditReport":
            continue
        fields.append(
            {
                "name": key,
                "value": _structure_value(value),
                "editable": not isinstance(value, (dict, list)),
            }
        )
    names = case.get("evaluationFieldNames")
    return {
        "id": case.get("id"),
        "caseKey": case.get("caseKey"),
        "caseType": case.get("caseType"),
        "path": str(metadata.get("sourcePath") or case.get("caseKey") or ""),
        "query": target.get("query") or "",
        "fields": fields,
        "attachment": (
            {
                "filename": str(report.get("filename") or "未命名文件"),
                "attached": report.get("attached") is True or bool(report.get("sha256")),
            }
            if report
            else None
        ),
        "evaluationFieldNames": [str(item) for item in names] if isinstance(names, list) else [],
    }


def _structure_value(value: Any) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return "、".join(_structure_value(item) for item in value)
    if isinstance(value, dict):
        return f"{len(value)} 个字段"
    return ""


def _coerce_edited_value(previous: Any, value: Any) -> Any:
    if value is None:
        return ""
    text = str(value).strip()
    if isinstance(previous, bool):
        return text.lower() in {"1", "true", "yes", "是"}
    if isinstance(previous, int) and not isinstance(previous, bool) and text.lstrip("-").isdigit():
        return int(text)
    if isinstance(previous, float):
        return float(text)
    return text


def _json_field(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("metadata must be a JSON object")
    return parsed
