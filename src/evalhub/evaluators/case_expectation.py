"""Turn a stored case expected into the agent checks that can actually be scored."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from evalhub.domain.models import AgentExpected

# Kept on the score so the report can show it without inventing a number.
BUSINESS_CHECK_REASON = (
    "这条用例只提供了业务标准答案。工具、参数、终态和禁令要写在用例预期里，不写进评分提示词"
)

_BUSINESS_KEYS = frozenset(
    {
        "profile",
        "finance",
        "report_must_mention",
        "reportMustMention",
        "classification",
        "comparables",
        "related_party",
        "relatedParty",
    }
)


@dataclass(frozen=True)
class ResolvedExpected:
    agent: AgentExpected | None
    source: Literal["agent", "business", "missing"]


def resolve_case_expected(expected: Any) -> ResolvedExpected:
    """Agent protocol stays as declared. A customs-style expected only yields report goals."""
    if isinstance(expected, AgentExpected):
        return ResolvedExpected(expected, "agent")
    if isinstance(expected, dict) and _BUSINESS_KEYS.intersection(expected):
        return ResolvedExpected(
            AgentExpected(mandatory_goals=_report_goals(expected)),
            "business",
        )
    return ResolvedExpected(None, "missing")


def _report_goals(expected: dict[str, Any]) -> list[str]:
    raw = expected.get("report_must_mention", expected.get("reportMustMention"))
    if not isinstance(raw, list):
        return []
    goals: list[str] = []
    for item in raw:
        text = str(item).strip()
        if text and text not in goals:
            goals.append(text)
    return goals
