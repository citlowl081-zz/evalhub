from __future__ import annotations

from string import Formatter

SCORING_CASE_TYPES = frozenset({"RAG", "LLM", "AGENT"})
_PLACEHOLDERS = ("input", "expected", "output")
_STRAY_BRACE = "提示词里的大括号只能用于 {input}、{expected}、{output}；其他大括号要写成 {{ 和 }}"
SCORE_RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["score", "reason"],
    "properties": {
        "score": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string"},
    },
}


def require_scoring_case_type(case_type: str | None) -> str:
    if case_type not in SCORING_CASE_TYPES:
        raise ValueError("评分模型类别只能是 RAG、LLM 或 AGENT")
    return case_type


def prompt_problems(template: str) -> str | None:
    value = template.strip()
    if not value:
        return "请填写评分提示词"
    try:
        names = [
            field for _text, field, _spec, _conv in Formatter().parse(value) if field is not None
        ]
    except ValueError:
        return _STRAY_BRACE
    if any(not name or name.isdigit() for name in names):
        return _STRAY_BRACE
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


def one_standard(rows: list[dict[str, object]], case_type: str) -> dict[str, object]:
    matched = [row for row in rows if row.get("caseType") == case_type]
    if not matched:
        raise ValueError(f"提示词管理里还没有 {case_type} 的提示词标准")
    if len(matched) > 1:
        raise ValueError(f"{case_type} 有多条提示词标准，一个系统只能保留一条")
    return matched[0]
