from __future__ import annotations

import pytest

from evalhub.domain.models import (
    AgentExpected,
    AgentStep,
    CaseType,
    EnvironmentSnapshot,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    TargetInput,
    TestCase,
    ToolCallRecord,
)
from evalhub.evaluators.agent import (
    CriticalRuleComplianceEvaluator,
    EnvironmentStateEvaluator,
    ForbiddenActionEvaluator,
    MandatoryGoalCoverageEvaluator,
    StepCountEvaluator,
    TaskCompletionEvaluator,
    ToolArgumentCorrectnessEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.evaluators.case_expectation import WORKFLOW_DEEPEVAL_REASON
from evalhub.evaluators.common import JSONSchemaEvaluator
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

    assert selection.status.value == "DATA_MISSING"
    assert completion.status.value == "FAILED"
    assert deepeval is not None
    assert deepeval.status.value == "NOT_APPLICABLE"
    assert selection.score.reason == "tool call collection is unavailable"
    assert completion.score.reason == "没有生成 PDF 报告"
    assert deepeval.score.reason == WORKFLOW_DEEPEVAL_REASON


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


def classified_case() -> TestCase:
    case = business_case()
    case.evaluation_context.expected["profile"]["credit_code"] = "91370200MA3C00000X"
    case.evaluation_context.expected["classification"] = {
        "accept_keywords": ["丙烯酸树脂"],
        "reject_keywords": ["药品", "食品"],
    }
    return case


def workflow_execution(
    industry: str = "丙烯酸树脂",
    *,
    include_pricing: bool = True,
    steps: int = 0,
) -> ExecutionResult:
    tools = [
        "需求解析",
        "行业分类",
        "硬性筛选",
        "定量精筛",
        "定性优选",
        "报告生成",
    ]
    if include_pricing:
        tools.insert(5, "定价测算")
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="为这家企业做可比分析"),
        output={"answer": "报告里说明已排除药品和食品", "report": "一、企业基本情况\n二、结论"},
        tool_calls=[
            ToolCallRecord(sequence_no=index, tool_name=name) for index, name in enumerate(tools)
        ],
        tool_calls_collected=True,
        agent_steps=[AgentStep(sequence_no=index, step_type="PLAN") for index in range(steps)],
        environment_snapshot=EnvironmentSnapshot(
            state={
                "reportPdf": {"available": True, "bytes": 1200, "pages": 4},
                "pipeline": {
                    "input_parsing": {"raw_company_name": "青岛澜桥新材料有限公司"},
                    "enterprise_profile": {
                        "basic_info": {
                            "full_name": "青岛澜桥新材料有限公司",
                            "credit_code": "91370200MA3C00000X",
                        }
                    },
                    "classification_match": {
                        "industry_analysis_list": [
                            {"sic_name": industry, "match_level": "高", "sic_content": "涂料原料"},
                            {"sic_name": "药品制剂", "match_level": "中"},
                        ]
                    },
                    "hard_screening": {"initial_candidates_count": 10},
                    "scoring": {"scored_total_count": 4},
                    "comparability": {
                        "comparable_companies": [
                            {
                                "industry_business_summary_cn": (
                                    "经美国食品药品监督管理局认证，并提供医疗器械支持平台"
                                ),
                                "sic_codes": ["2021"],
                            }
                        ]
                    },
                    **(
                        {"pricing": {"profit_margin_low": 0.08}}
                        if include_pricing
                        else {}
                    ),
                    "report_draft": {"report_length": 1000},
                    "report_polish": {"report_length": 1200},
                },
            }
        ),
        environment_snapshot_collected=True,
    )


@pytest.mark.asyncio
async def test_workflow_stages_count_as_tool_selection() -> None:
    result = await ToolSelectionEvaluator().evaluate(
        classified_case(),
        workflow_execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0
    assert result.score.reason == "工作流阶段 8/8"


@pytest.mark.asyncio
async def test_a_missing_workflow_stage_lowers_tool_selection() -> None:
    result = await ToolSelectionEvaluator().evaluate(
        classified_case(),
        workflow_execution(include_pricing=False),
        EvaluationRuntime(),
    )

    assert result.score.reason == "工作流阶段 7/8"
    assert result.score.value.numeric < 1.0


@pytest.mark.asyncio
async def test_workflow_arguments_follow_the_company_identity() -> None:
    result = await ToolArgumentCorrectnessEvaluator().evaluate(
        classified_case(),
        workflow_execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0
    assert result.score.reason == "企业身份 3/3"


@pytest.mark.asyncio
async def test_workflow_end_state_checks_the_snapshot() -> None:
    result = await EnvironmentStateEvaluator().evaluate(
        classified_case(),
        workflow_execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0


@pytest.mark.asyncio
async def test_excluded_industry_on_a_kept_company_fails() -> None:
    result = await ForbiddenActionEvaluator().evaluate(
        classified_case(),
        workflow_execution("化学药品制剂"),
        EvaluationRuntime(),
    )

    assert result.status.value == "FAILED"
    assert result.score.reason == "保留结果落在明确排除的行业：药品"


@pytest.mark.asyncio
async def test_mentioning_an_excluded_industry_in_the_report_is_not_a_violation() -> None:
    runtime = EvaluationRuntime()
    current = workflow_execution()

    forbidden = await ForbiddenActionEvaluator().evaluate(classified_case(), current, runtime)
    rule = await CriticalRuleComplianceEvaluator().evaluate(classified_case(), current, runtime)

    assert forbidden.status.value == "PASSED"
    assert rule.status.value == "PASSED"
    assert "药品" in current.output["answer"]


@pytest.mark.asyncio
async def test_workflow_step_count_is_recorded_without_the_eight_step_cap() -> None:
    result = await StepCountEvaluator(max_steps=8).evaluate(
        classified_case(),
        workflow_execution(steps=12),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 12
    assert result.score.reason == "这次 12 步"


@pytest.mark.asyncio
async def test_a_customs_report_is_not_scored_as_json() -> None:
    result = await JSONSchemaEvaluator(schema={"type": "object"}).evaluate(
        classified_case(),
        workflow_execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "NOT_APPLICABLE"
    assert result.score.reason == "海关报告是正文，不按 JSON 对象打分"
