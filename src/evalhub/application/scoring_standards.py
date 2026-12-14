from __future__ import annotations

import re

SCORING_CASE_TYPES = frozenset({"RAG", "LLM", "AGENT"})
_PLACEHOLDERS = ("input", "expected", "output")


def require_scoring_case_type(case_type: str | None) -> str:
    if case_type not in SCORING_CASE_TYPES:
        raise ValueError("评分模型类别只能是 RAG、LLM 或 AGENT")
    return case_type


def prompt_problems(template: str) -> str | None:
    value = template.strip()
    if not value:
        return "请填写评分提示词"
    names = [item.strip() for item in re.findall(r"\{([^{}]+)\}", value)]
    unknown = next((name for name in names if name not in _PLACEHOLDERS), None)
    if unknown:
        return f"不能使用 {{{unknown}}}。评分时只会填入 {{input}}、{{expected}}、{{output}}"
    missing = [name for name in _PLACEHOLDERS if name not in names]
    if missing:
        joined = "、".join(f"{{{name}}}" for name in missing)
        return f"提示词需要包含 {joined}，分别对应任务输入、标准答案和实际输出"
    return None


def require_prompt(template: str) -> str:
    problem = prompt_problems(template)
    if problem:
        raise ValueError(problem)
    return template.strip()
