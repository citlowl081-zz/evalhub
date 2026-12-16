from __future__ import annotations

import re
from typing import Any

TARGET_TYPE_LABELS = {
    "RAG": "知识库",
    "AGENT": "Agent",
    "LLM": "通用 LLM",
}

_LEGACY_NAMES = {
    "rag-target": "内置示例",
    "agent-target": "内置示例",
    "确定性 bm25 rag": "内置 BM25 示例",
    "advanced-rag-bm25": "内置 BM25 示例",
    "advanced-rag · bm25": "内置 BM25 示例",
    "脚本 agent 确定性 demo": "内置示例",
    "modular rag · 知识库查询": "查询服务",
    "modular rag · mcp skills": "MCP Skills",
    "电气知识库 · 质量管理": "质量管理",
}

_TYPE_WORDS = ("rag", "知识库", "agent", "智能体", "llm", "模型")


def target_type_label(value: Any) -> str:
    key = str(value or "").strip().upper()
    return TARGET_TYPE_LABELS.get(key, key or "未分类")


def canonical_target_name(name: Any, target_type: Any) -> str:
    label = target_type_label(target_type)
    raw = " ".join(str(name or "").split())
    prefix = f"{label} · "
    if raw.startswith(prefix):
        return raw
    business = _LEGACY_NAMES.get(raw.casefold())
    if business is None:
        parts = [part.strip() for part in re.split(r"\s*[·|]\s*", raw) if part.strip()]
        if len(parts) > 1 and _looks_like_type_name(parts[0]):
            business = " · ".join(parts[1:])
        else:
            business = raw
    business = _without_redundant_type(business, label)
    if not business:
        business = "内置示例"
    return f"{label} · {business}"


def canonical_run_title(
    *,
    pipeline_code: Any,
    target_display_name: Any,
    target_version: Any,
    plan_name: Any,
) -> str:
    parts = [str(pipeline_code or "").strip()]
    target = str(target_display_name or "").strip() or "未命名系统"
    version = _integer_text(target_version)
    parts.append(f"{target} v{version}" if version else target)
    parts.append(str(plan_name or "").strip() or "综合评测")
    return " · ".join(part for part in parts if part)


def _looks_like_type_name(value: str) -> bool:
    folded = value.casefold()
    return any(word in folded for word in _TYPE_WORDS)


def _without_redundant_type(value: str, label: str) -> str:
    business = value.strip()
    folded = business.casefold()
    for prefix in (label, "知识库", "RAG", "Agent", "智能体", "通用 LLM"):
        token = prefix.casefold()
        if folded == token:
            return ""
        for separator in (" · ", " "):
            if folded.startswith(token + separator):
                return business[len(prefix) + len(separator):].strip()
    return business


def _integer_text(value: Any) -> str:
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return str(value)
    text = str(value or "").strip()
    return text if text.isdigit() else ""
