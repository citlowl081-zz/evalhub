from __future__ import annotations

import pytest

from evalhub.domain.models import (
    AgentExpected,
    CaseType,
    EnvironmentSnapshot,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    TargetInput,
    TestCase,
)
from evalhub.evaluators.agent import (
    MandatoryGoalCoverageEvaluator,
    TaskCompletionEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.evaluators.case_expectation import BUSINESS_CHECK_REASON
from evalhub.evaluators.deepeval_adapter import DeepEvalEvaluatorAdapter
from evalhub.protocols.core import EvaluationRuntime


def business_case() -> TestCase:
    return TestCase(
        case_key="lq-resin",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="为这家企业做可比分析"),
        evaluation_context=EvaluationContext(
            expected={
                "profile": {"company_name": "青岛澜桥新材料有限公司"},
                "finance": {"2024": {"financial_profit_statement": {"net_profit": 1}}},
                "report_must_mention": ["企业基本情况", "结论"],
            }
        ),
    )


def execution(report: str, pdf: dict | None = None) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="为这家企业做可比分析"),
        output={"answer": "分析已经写进报告", "report": report},
        environment_snapshot=(
            EnvironmentSnapshot(state={"reportPdf": pdf}) if pdf is not None else None
        ),
    )


@pytest.mark.asyncio
async def test_report_sections_become_mandatory_goals() -> None:
    result = await MandatoryGoalCoverageEvaluator().evaluate(
        business_case(),
        execution("一、企业基本情况\n二、结论"),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0
    assert result.score.reason == "报告要点 2/2"


@pytest.mark.asyncio
async def test_customs_headings_count_as_the_checklist_items() -> None:
    case = business_case()
    case.evaluation_context.expected["report_must_mention"] = [
        "企业基本情况",
        "功能风险",
        "转让定价方法",
        "结论",
    ]
    report = (
        "## 一、目标企业基本情况\n"
        "可比公司执行的功能：制造。关联交易风险已说明。\n"
        "## 三、利润率区间测算\n"
        "该结果可作为转让定价申报的参考。\n"
        "## 四、结论与建议\n"
    )

    result = await MandatoryGoalCoverageEvaluator().evaluate(
        case,
        execution(report),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0
    assert result.score.reason == "报告要点 4/4"


@pytest.mark.asyncio
async def test_a_single_related_word_does_not_cover_a_checklist_item() -> None:
    case = business_case()
    case.evaluation_context.expected["report_must_mention"] = ["功能风险", "转让定价方法"]

    result = await MandatoryGoalCoverageEvaluator().evaluate(
        case,
        execution("这里只出现了功能和利润率，没有对应的章节。"),
        EvaluationRuntime(),
    )

    assert result.status.value == "FAILED"
    assert result.score.value.numeric == 0.0
    assert result.score.reason == "报告要点 0/2，未看到：功能风险、转让定价方法"


@pytest.mark.asyncio
async def test_missing_report_section_is_a_real_miss() -> None:
    result = await MandatoryGoalCoverageEvaluator().evaluate(
        business_case(),
        execution("只写了企业基本情况"),
        EvaluationRuntime(),
    )

    assert result.status.value == "FAILED"
    assert result.score.value.numeric == 0.5
    assert result.score.reason == "报告要点 1/2，未看到：结论"


@pytest.mark.asyncio
async def test_undeclared_agent_checks_are_not_applicable() -> None:
    runtime = EvaluationRuntime()
    case = business_case()
    current = execution("企业基本情况\n结论")

    selection = await ToolSelectionEvaluator().evaluate(case, current, runtime)
    completion = await TaskCompletionEvaluator().evaluate(case, current, runtime)
    deepeval = DeepEvalEvaluatorAdapter(
        evaluator_version_id="deepeval-tool-correctness",
        metric_key="deepeval_tool_correctness",
    )._applicability(case, current)

    assert selection.status.value == "NOT_APPLICABLE"
    assert completion.status.value == "FAILED"
    assert deepeval is not None
    assert deepeval.status.value == "NOT_APPLICABLE"
    assert selection.score.reason == BUSINESS_CHECK_REASON
    assert completion.score.reason == "没有生成 PDF 报告"
    assert deepeval.score.reason == BUSINESS_CHECK_REASON


@pytest.mark.asyncio
async def test_task_completion_passes_when_the_pdf_report_exists() -> None:
    result = await TaskCompletionEvaluator().evaluate(
        business_case(),
        execution("一、企业基本情况", {"available": True, "bytes": 1200, "pages": 4}),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.normalized == 1.0
    assert result.score.reason == "已生成 PDF 报告"
    assert result.score.evidence["reportPdf"]["pages"] == 4


@pytest.mark.asyncio
async def test_plain_expected_without_business_fields_stays_missing() -> None:
    case = business_case()
    case.evaluation_context.expected = {"answer": "只是一段标准答案"}

    result = await ToolSelectionEvaluator().evaluate(
        case,
        execution("企业基本情况"),
        EvaluationRuntime(),
    )

    assert result.status.value == "DATA_MISSING"
    assert result.score.reason == "agent expected context is missing"


@pytest.mark.asyncio
async def test_agent_protocol_without_tools_keeps_its_own_reason() -> None:
    case = business_case()
    case.evaluation_context.expected = AgentExpected()

    result = await ToolSelectionEvaluator().evaluate(
        case,
        execution("企业基本情况"),
        EvaluationRuntime(),
    )

    assert result.status.value == "NOT_APPLICABLE"
    assert result.score.reason == "no required tool groups declared"
