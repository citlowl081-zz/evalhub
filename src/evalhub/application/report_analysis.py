"""Turn an existing run report into a short brief for the analysis assistant.

The assistant explains numbers the platform already computed. It does not score.
"""

from __future__ import annotations

from typing import Any

from evalhub.domain.models import JudgeResponse

ANALYSIS_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["summary", "points"],
    "properties": {
        "summary": {"type": "string"},
        "points": {"type": "array", "items": {"type": "string"}},
    },
}

_FOCUS = {
    "AGENT": (
        "这次是 Agent 评测。只讨论工具、步骤、终态和提示词分数。"
        "不适用不是失败，未给出不是 0 分。"
    ),
    "RAG": (
        "这次是 RAG 评测。只讨论检索，以及根据检索内容生成的回答。"
        "没有检索数据时写成未给出，不要写成 0。"
    ),
    "LLM": "这次是通用 LLM 评测。只讨论最终回答。不要评价工具或检索。",
}

_RATES = (
    ("executionSuccessRate", "目标执行成功"),
    ("endToEndTaskSuccessRate", "任务成功"),
    ("evaluationCoverage", "评测覆盖"),
    ("infrastructureErrorRate", "基础设施错误"),
    ("judgeErrorRate", "Judge 错误"),
    ("conditionalQualityScore", "条件质量分"),
)

_TITLES = {
    "tool_execution_success_rate": "工具成功率",
    "redundant_tool_call_count": "重复调用",
    "recovery_success_rate": "恢复成功率",
    "rubric_judge": "提示词分数",
    "recall_at_k": "召回率",
    "precision_at_k": "精确率",
    "ragas_faithfulness": "忠实度",
    "ragas_answer_relevancy": "答案相关性",
    "exact_match": "精确匹配",
}


def analysis_prompt(lane: str, brief: str) -> str:
    focus = _FOCUS.get(lane, "只根据下面的材料说明结果。未给出不是 0 分。")
    return (
        "你是评测报告分析助手。材料里的数字是平台已经算好的，不要改，不要补，不要打新的分数。\n"
        f"{focus}\n"
        "不要建议重新调用被测系统。\n"
        "只返回一个 JSON 对象，字段是 summary（一段中文）和 points（最多 5 条中文）。\n"
        "材料：\n"
        f"{brief}"
    )


def analysis_brief(
    *,
    lane: str,
    status: str,
    summary: dict[str, Any] | None,
    metric_results: list[dict[str, Any]],
    judge_scores: list[dict[str, Any]],
) -> str:
    lines = [f"类别: {lane}", f"运行状态: {status or '未给出'}"]
    body = summary or {}
    for key, label in _RATES:
        lines.append(f"{label}: {_shown(body.get(key))}")
    metrics = body.get("metrics") if isinstance(body.get("metrics"), dict) else {}
    for key, metric in metrics.items():
        item = metric if isinstance(metric, dict) else {}
        lines.append(
            f"{_title(str(key))}: 数值 {_shown(item.get('value'))}，"
            f"通过 {item.get('passedCount', 0)}，有效 {item.get('validCount', 0)}，"
            f"不适用 {item.get('notApplicableCount', 0)}，缺失 {item.get('dataMissingCount', 0)}"
        )
    for row in metric_results:
        if not isinstance(row, dict):
            continue
        lines.append(
            f"样本 {row.get('caseKey') or '未给出'} {_title(str(row.get('metricKey') or ''))}: "
            f"状态 {row.get('status') or '未给出'}，数值 {_shown(row.get('value'))}，"
            f"说明 {_clip(str(row.get('reason') or ''))}"
        )
    for row in judge_scores:
        if not isinstance(row, dict) or row.get("score") is None and not row.get("reason"):
            continue
        lines.append(
            f"提示词分数 {row.get('caseKey') or '未给出'}: "
            f"状态 {row.get('status') or '未给出'}，分数 {_shown(row.get('score'))}，"
            f"理由 {_clip(str(row.get('reason') or ''), 400)}"
        )
    text = "\n".join(lines)
    return text[:6000]


def read_analysis(response: JudgeResponse) -> dict[str, Any]:
    """Keep the model's own words. A transport or schema failure stays an error."""
    parsed = response.parsed or {}
    if response.status == "PARSED":
        summary = str(parsed.get("summary") or "").strip()
        points = [
            item
            for item in (
                str(point).strip()
                for point in parsed.get("points") or []
                if isinstance(point, str)
            )
            if item
        ][:5]
        if summary:
            return {"status": "READY", "summary": summary, "points": points, "error": None}
    raw = (response.raw_text or "").strip()
    if raw and response.status in {"INVALID_JSON", "SCHEMA_ERROR"}:
        return {"status": "READY", "summary": raw[:2000], "points": [], "error": None}
    message = response.error.message if response.error else "分析没有生成"
    return {"status": "FAILED", "summary": None, "points": [], "error": message}


def _title(key: str) -> str:
    return _TITLES.get(key, key or "未命名指标")


def _shown(value: object) -> str:
    if value is None:
        return "未给出"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _clip(text: str, limit: int = 240) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact or "无"
    return compact[:limit] + "…"
