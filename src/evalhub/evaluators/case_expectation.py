"""Turn a stored case expected into the agent checks that can actually be scored."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from evalhub.domain.models import AgentExpected, CompletionCheck, ToolExpectation

# Kept on the score so the report can show it without inventing a number.
BUSINESS_CHECK_REASON = (
    "这条用例只提供了业务标准答案。工具、参数、终态和禁令要写在用例预期里，不写进评分提示词"
)
WORKFLOW_DEEPEVAL_REASON = (
    "海关工作流已由工具选择、工具参数、环境终态和禁止动作打分，不再用 DeepEval 打第二遍"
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

# One group is one workflow stage. A Chinese tool name or the snapshot stage id both count.
WORKFLOW_STAGES: tuple[tuple[str, ...], ...] = (
    ("需求解析", "input_parsing"),
    ("企业画像", "enterprise_profile"),
    ("行业分类", "classification_match"),
    ("硬性筛选", "hard_screening", "screening"),
    ("定量精筛", "scoring"),
    ("定性优选", "comparability"),
    ("定价测算", "pricing"),
    ("报告生成", "report_draft", "report_polish", "report_generation"),
)


@dataclass(frozen=True)
class ResolvedExpected:
    agent: AgentExpected | None
    source: Literal["agent", "business", "missing"]


def resolve_case_expected(expected: Any) -> ResolvedExpected:
    """Agent protocol stays as declared. A customs case becomes the workflow checks."""
    if isinstance(expected, AgentExpected):
        return ResolvedExpected(expected, "agent")
    if isinstance(expected, dict) and _BUSINESS_KEYS.intersection(expected):
        return ResolvedExpected(_workflow_expected(expected), "business")
    return ResolvedExpected(None, "missing")


def reject_keywords(expected: Any) -> list[str]:
    """Industries the case explicitly excludes. Similar categories are not in this list."""
    if not isinstance(expected, dict):
        return []
    classification = expected.get("classification")
    if not isinstance(classification, dict):
        return []
    raw = classification.get("reject_keywords")
    if not isinstance(raw, list):
        return []
    keywords: list[str] = []
    for item in raw:
        text = str(item).strip()
        if text and text not in keywords:
            keywords.append(text)
    return keywords


def _workflow_expected(expected: dict[str, Any]) -> AgentExpected:
    profile = expected.get("profile")
    profile = profile if isinstance(profile, dict) else {}
    company = str(profile.get("company_name") or "").strip()
    credit = str(profile.get("credit_code") or "").strip()
    arguments: dict[str, dict[str, Any]] = {}
    if company:
        arguments["input_parsing"] = {"raw_company_name": company}
        arguments["enterprise_profile"] = {"full_name": company}
    if credit:
        arguments.setdefault("enterprise_profile", {})["credit_code"] = credit
    return AgentExpected(
        mandatory_goals=_report_goals(expected),
        completion_checks=[
            CompletionCheck(path="reportPdf.available", equals=True),
            CompletionCheck(path="pipeline.enterprise_profile.basic_info", present=True),
            CompletionCheck(path="pipeline.comparability.comparable_companies", present=True),
            CompletionCheck(path="pipeline.pricing.profit_margin_low", present=True),
            CompletionCheck(path="pipeline.report_polish", present=True),
        ],
        tool_expectation=ToolExpectation(
            allowed_tool_groups=[list(group) for group in WORKFLOW_STAGES],
            expected_arguments=arguments,
        ),
    )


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
