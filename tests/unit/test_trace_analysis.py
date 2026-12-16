from __future__ import annotations

from datetime import UTC, datetime, timedelta

from evalhub.application.trace_analysis import case_trace_row, stage_order
from evalhub.domain.models import (
    ExecutionResult,
    ExecutionStatus,
    Span,
    TargetInput,
    ToolCallRecord,
    Trace,
)

START = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)


def stage(stage_id: str, name: str, begin: float, seconds: float, status: str = "OK") -> Span:
    return Span(
        span_type="AGENT",
        name=name,
        started_at=START + timedelta(seconds=begin),
        ended_at=START + timedelta(seconds=begin + seconds),
        status=status,
        attributes={"stageId": stage_id},
    )


def execution(spans: list[Span]) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="可比分析"),
        output={"answer": "完成"},
        tool_calls=[ToolCallRecord(sequence_no=0, tool_name="行业分类")],
        tool_calls_collected=True,
        trace=Trace(spans=spans),
    )


def row(spans: list[Span], case_key: str = "lq-resin", stage_groups=None) -> dict:
    return case_trace_row(
        execution(spans),
        trial_id=f"trial-{case_key}",
        case_key=case_key,
        trial_index=0,
        trial_status="COMPLETED",
        stage_groups=stage_groups,
    )


def test_sub_stages_in_one_group_are_one_stage_and_not_a_repeat() -> None:
    groups = {
        "report_draft": ("report", "报告生成"),
        "report_polish": ("report", "报告生成"),
    }
    result = row(
        [
            stage("classification_match", "行业分类", 0, 45),
            stage("report_draft", "报告草稿", 50, 1),
            stage("report_polish", "报告润色", 51, 0.5),
        ],
        stage_groups=groups,
    )

    assert [(item["key"], item["label"]) for item in result["stages"]] == [
        ("classification_match", "行业分类"),
        ("report", "报告生成"),
    ]
    report = result["stages"][1]
    assert report["durationMs"] == 1500
    assert report["runs"] == 2
    assert report["repeated"] == 0
    assert result["toolCalls"] == 1
    assert result["failedSteps"] == 0


def test_a_group_declared_on_the_span_wins_and_needs_no_table() -> None:
    draft = stage("draft", "起草", 0, 1)
    review = stage("review", "复核", 1, 1)
    for span in (draft, review):
        span.attributes.update(stageGroup="answer", stageGroupLabel="生成回答")

    result = row([draft, review, stage("draft", "起草", 2, 1)])

    assert [(item["key"], item["label"]) for item in result["stages"]] == [
        ("answer", "生成回答"),
        ("draft", "起草"),
    ]
    assert result["stages"][0]["repeated"] == 0


def test_without_groups_each_stage_id_stands_alone() -> None:
    result = row(
        [stage("report_draft", "报告草稿", 0, 1), stage("report_polish", "报告润色", 1, 1)]
    )

    assert [item["key"] for item in result["stages"]] == ["report_draft", "report_polish"]


def test_a_stage_that_ran_twice_counts_as_a_repeat_and_keeps_its_error() -> None:
    result = row(
        [
            stage("scoring", "定量精筛", 0, 2, status="ERROR"),
            stage("scoring", "定量精筛", 3, 4),
        ]
    )

    scoring = result["stages"][0]
    assert scoring["repeated"] == 1
    assert scoring["status"] == "ERROR"
    assert scoring["durationMs"] == 6000
    assert result["failedSteps"] == 1


def test_a_case_without_execution_has_no_numbers_instead_of_zero() -> None:
    result = case_trace_row(
        None, trial_id="t", case_key="bh", trial_index=0, trial_status="TARGET_FAILED"
    )

    assert result["durationMs"] is None
    assert result["toolCalls"] is None
    assert result["stages"] == []


def test_stage_order_follows_where_stages_usually_appear() -> None:
    first = row([stage("input_parsing", "需求输入", 0, 1), stage("pricing", "定价测算", 2, 1)])
    second = row(
        [stage("input_parsing", "需求输入", 0, 1), stage("scoring", "定量精筛", 1, 1)],
        case_key="bh",
    )

    assert [item["key"] for item in stage_order([first, second])] == [
        "input_parsing",
        "pricing",
        "scoring",
    ]
