"""Evaluation-task flows. A task picks one flow; the trace view follows it."""

from __future__ import annotations

from typing import Any


def _steps(rows: list[tuple[str, str, str, str, bool, bool, bool]]) -> list[dict[str, Any]]:
    keys = ("id", "name", "skill", "kind", "usesModel", "usesExternal", "confirmBefore")
    return [dict(zip(keys, row, strict=True)) for row in rows]


_CUSTOMS_COMPARABLE: dict[str, Any] = {
    "id": "customs-comparable",
    "name": "海关可比分析",
    "source": "海关测评 demo 的七步分析图",
    "summary": "需求输入到报告生成。行业分类、硬性筛选和定量精筛之后各有一次用户确认。",
    "steps": _steps([
        ("input", "需求输入", "input_parsing", "llm", True, False, False),
        ("profile", "企业画像", "enterprise_profile", "llm", True, True, False),
        ("classification", "行业分类", "classification_match", "llm", True, False, False),
        ("screening", "硬性筛选", "screening", "tool", False, True, True),
        ("scoring", "定量精筛", "scoring", "tool", False, False, True),
        ("qualitative", "定性优选", "assistant_filter_dialogue", "llm", True, False, True),
        ("report", "报告生成", "report_generation", "llm", True, False, False),
    ]),
}

_CUSTOMS_FILE_PARSING: dict[str, Any] = {
    "id": "customs-file-parsing",
    "name": "附件解析对比",
    "source": "海关测评 demo 的附件解析评测",
    "summary": "同一份附件在改动前后各解析一次，比较画像字段是否变化。",
    "steps": _steps([
        ("read", "读取附件", "file_parsing", "tool", False, False, False),
        ("extract", "解析财报字段", "file_parsing", "llm", True, False, False),
        ("profile", "汇总画像", "enterprise_profile", "tool", False, False, False),
        ("compare", "写出对比摘要", "run_eval", "tool", False, False, False),
    ]),
}

TASK_FLOWS: tuple[dict[str, Any], ...] = (_CUSTOMS_COMPARABLE, _CUSTOMS_FILE_PARSING)


def list_task_flows() -> list[dict[str, Any]]:
    return [dict(item) for item in TASK_FLOWS]


def require_task_flow(flow_id: str | None) -> str | None:
    if flow_id is None or flow_id == "":
        return None
    known = {item["id"] for item in TASK_FLOWS}
    if flow_id not in known:
        raise ValueError(f"unknown task flow: {flow_id}")
    return flow_id
