from evalhub.application.report_analysis import analysis_brief, analysis_prompt, read_analysis
from evalhub.domain.models import ErrorClass, ErrorInfo, JudgeResponse


def test_a_missing_rate_stays_uncollected_and_a_real_zero_stays_zero() -> None:
    brief = analysis_brief(
        lane="AGENT",
        status="COMPLETED",
        summary={
            "executionSuccessRate": 1.0,
            "conditionalQualityScore": None,
            "metrics": {
                "redundant_tool_call_count": {
                    "value": 0.0,
                    "passedCount": 1,
                    "validCount": 1,
                    "notApplicableCount": 0,
                    "dataMissingCount": 0,
                }
            },
        },
        metric_results=[
            {
                "caseKey": "ny-terminal",
                "metricKey": "recovery_success_rate",
                "status": "NOT_APPLICABLE",
                "value": None,
                "reason": "这次没有失败的工具，不适用",
            }
        ],
        judge_scores=[
            {
                "caseKey": "ny-terminal",
                "status": "PASSED",
                "score": 0.65,
                "reason": "画像基本一致",
            }
        ],
    )

    assert "条件质量分: 未给出" in brief
    assert "重复调用: 数值 0.000" in brief
    assert "恢复成功率: 状态 NOT_APPLICABLE，数值 未给出" in brief
    assert "提示词分数 ny-terminal: 状态 PASSED，分数 0.650" in brief
    prompt = analysis_prompt("AGENT", brief)
    assert "不要打新的分数" in prompt
    assert "不适用不是失败" in prompt
    assert "0.650" in prompt


def test_unstructured_model_text_is_kept_and_a_timeout_is_not_rewritten() -> None:
    prose = read_analysis(
        JudgeResponse(status="INVALID_JSON", raw_text="工具七次都成功，恢复这项不适用。")
    )
    assert prose["status"] == "READY"
    assert prose["summary"] == "工具七次都成功，恢复这项不适用。"
    assert prose["points"] == []

    failed = read_analysis(
        JudgeResponse(
            status="TIMEOUT",
            error=ErrorInfo(
                error_class=ErrorClass.JUDGE,
                code="JUDGE_TRANSPORT_ERROR",
                message="TimeoutException",
            ),
        )
    )
    assert failed == {
        "status": "FAILED",
        "summary": None,
        "points": [],
        "error": "TimeoutException",
    }
