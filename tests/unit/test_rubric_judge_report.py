from __future__ import annotations

import json

import pytest

from evalhub.adapters.customs import report_text
from evalhub.domain.models import (
    CaseType,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    JudgeConfigVersion,
    JudgeRequest,
    JudgeResponse,
    TargetInput,
    TestCase,
    Usage,
)
from evalhub.evaluators import judge_backed
from evalhub.evaluators.judge_backed import RubricJudgeEvaluator
from evalhub.protocols.core import EvaluationRuntime


class _Judge:
    def __init__(self, scores: list[float | None]) -> None:
        self.scores = scores
        self.prompts: list[str] = []

    async def invoke(self, request: JudgeRequest, runtime: EvaluationRuntime) -> JudgeResponse:
        self.prompts.append(request.prompt)
        score = self.scores[len(self.prompts) - 1]
        if score is None:
            return JudgeResponse(status="INVALID_JSON", raw_text="oops")
        return JudgeResponse(
            status="PARSED",
            parsed={"score": score, "reason": f"r{len(self.prompts)}"},
            usage=Usage(input_tokens=10, output_tokens=2, latency_ms=5),
        )


def _case() -> TestCase:
    options = {"auditReport": {"filename": "a.pdf", "contentBase64": "QUJD" * 500}}
    return TestCase(
        case_key="customs",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="可比分析", options=options),
        evaluation_context=EvaluationContext(),
    )


def _execution(report: str) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="可比分析"),
        output={"answer": "完成", "report": report},
    )


def _evaluator() -> RubricJudgeEvaluator:
    return RubricJudgeEvaluator(
        judge_config=JudgeConfigVersion(
            model="judge",
            prompt_template="input={input}\nexpected={expected}\noutput={output}",
            response_schema={"type": "object"},
        )
    )


@pytest.mark.asyncio
async def test_long_reports_are_judged_chapter_by_chapter(monkeypatch) -> None:
    monkeypatch.setattr(judge_backed, "_PROMPT_CHAR_BUDGET", 600)
    monkeypatch.setattr(judge_backed, "_MIN_SECTION", 100)
    report = "## 一、概述\n" + "甲" * 190 + "\n## 二、筛选\n" + "乙" * 170 + "\n"
    judge = _Judge([1.0, 0.0])

    result = await _evaluator().evaluate(
        _case(), _execution(report), EvaluationRuntime(judge_provider=judge)
    )

    assert len(judge.prompts) == 2
    assert all("QUJD" not in prompt for prompt in judge.prompts)
    first = json.loads(judge.prompts[0].split("output=", 1)[1])
    assert first["reportPart"] == "1/2 一、概述"
    sections = result.score.evidence["judge"]["sections"]
    assert [item["section"] for item in sections] == ["一、概述", "二、筛选"]
    weights = [item["chars"] for item in sections]
    assert result.score.value.numeric == pytest.approx(weights[0] / sum(weights))
    assert result.usage.input_tokens == 20
    assert result.usage.cost is None


@pytest.mark.asyncio
async def test_a_failed_chapter_is_a_judge_error_not_a_low_score(monkeypatch) -> None:
    monkeypatch.setattr(judge_backed, "_PROMPT_CHAR_BUDGET", 600)
    monkeypatch.setattr(judge_backed, "_MIN_SECTION", 100)
    report = "## 一\n" + "甲" * 190 + "\n## 二\n" + "乙" * 190 + "\n"

    result = await _evaluator().evaluate(
        _case(), _execution(report), EvaluationRuntime(judge_provider=_Judge([1.0, None]))
    )

    assert result.status.value == "JUDGE_ERROR"
    assert result.score.value.numeric is None


@pytest.mark.asyncio
async def test_short_reports_stay_one_judge_call() -> None:
    judge = _Judge([0.8])

    result = await _evaluator().evaluate(
        _case(), _execution("## 一\n短"), EvaluationRuntime(judge_provider=judge)
    )

    assert len(judge.prompts) == 1
    assert result.score.value.numeric == 0.8


def test_report_text_keeps_table_cells_and_drops_styling() -> None:
    report = (
        "## 结果\n<table><tr><th style='color:red'>企业</th><th>利润率</th></tr>"
        "<tr><td style='padding:7px'>A &amp; B</td><td>6.5%</td></tr></table>"
    )

    assert report_text(report) == "## 结果\n企业 | 利润率\nA & B | 6.5%"
