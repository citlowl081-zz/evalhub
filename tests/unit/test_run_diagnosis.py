from types import SimpleNamespace

from evalhub.application.run_diagnosis import (
    build_run_diagnosis,
    summarize_trace_coverage,
)


def run_context() -> dict:
    return {
        "id": "run-1",
        "pipelineCode": "PL-0003",
        "displayName": "PL-0003 · 知识库 · 质量管理 v1 · 检索评测",
        "canonicalName": "知识库 · 质量管理 v1 · 检索评测",
        "status": "COMPLETED",
        "createdAt": "2026-12-16T04:53:57+00:00",
        "targetDisplayName": "知识库 · 质量管理",
        "targetVersion": 1,
        "datasetName": "质量管理题集",
        "datasetVersion": 1,
        "benchmarkName": "检索评测",
        "benchmarkVersion": 1,
    }


def trial_counts(**overrides) -> dict:
    return {
        "total": 5,
        "completed": 5,
        "failed": 0,
        "incomplete": 0,
        "cancelled": 0,
        "withExecution": 5,
        "maxTrialsPerCase": 1,
        **overrides,
    }


def test_diagnosis_explains_a_completed_run_with_only_not_applicable_metrics() -> None:
    result = build_run_diagnosis(
        run=run_context(),
        summary={
            "totalTrials": 5,
            "evaluationCoverage": 1.0,
            "executionSuccessRate": 1.0,
            "incompleteCount": 0,
            "evaluatorErrorCount": 0,
            "judgeErrorCount": 0,
            "infrastructureErrorCount": 0,
            "averageTargetLatencyMs": 66.6,
            "p95TargetLatencyMs": 178.0,
            "metrics": {
                "recall_at_k": {
                    "value": None,
                    "validCount": 0,
                    "passedCount": 0,
                    "failedCount": 0,
                    "notApplicableCount": 5,
                    "dataMissingCount": 0,
                    "evaluatorErrorCount": 0,
                    "judgeErrorCount": 0,
                    "infrastructureErrorCount": 0,
                }
            },
        },
        metric_results=[
            {
                "caseKey": f"case-{index}",
                "metricKey": "recall_at_k",
                "status": "NOT_APPLICABLE",
                "value": None,
                "reason": "no relevant evidence labels",
            }
            for index in range(5)
        ],
        attributions=[],
        trial_counts=trial_counts(),
        trace_summary={
            "trialsWithTrace": 5,
            "traceCount": 5,
            "spanCount": 35,
            "toolSpanCount": 0,
        },
        stability=None,
        comparison=None,
        generated_at="2026-12-16T06:00:00+00:00",
    )

    assert result["status"] == "READY"
    assert result["verdict"]["status"] == "INSUFFICIENT_EVIDENCE"
    assert result["completeness"]["traceCoverage"] == 1.0
    assert result["metrics"][0]["metricKey"] == "recall_at_k"
    assert result["metrics"][0]["status"] == "NOT_APPLICABLE"
    assert result["metrics"][0]["reasons"] == ["用例没有标准检索证据（金标）"]
    assert any("召回率" in finding["title"] for finding in result["findings"])
    assert any("标准证据" in item["action"] for item in result["recommendations"])
    assert "单运行诊断" in " ".join(result["limitations"])
    assert "PL-0003" in result["markdown"]


def test_failure_attributions_are_grouped_with_evidence_and_actions() -> None:
    result = build_run_diagnosis(
        run=run_context(),
        summary={
            "totalTrials": 2,
            "evaluationCoverage": 1.0,
            "metrics": {},
            "incompleteCount": 0,
            "evaluatorErrorCount": 0,
            "judgeErrorCount": 0,
            "infrastructureErrorCount": 0,
        },
        metric_results=[],
        attributions=[
            {
                "caseKey": "case-1",
                "category": "TOOL_EXECUTION_ERROR",
                "severity": "WARNING",
                "reason": "tool failed",
                "evidenceSufficiency": "SUFFICIENT",
                "relatedSpanIds": ["span-1"],
                "relatedToolCallIds": ["tool-1"],
            },
            {
                "caseKey": "case-2",
                "category": "TOOL_EXECUTION_ERROR",
                "severity": "WARNING",
                "reason": "tool failed",
                "evidenceSufficiency": "SUFFICIENT",
                "relatedSpanIds": ["span-2"],
                "relatedToolCallIds": ["tool-2"],
            },
        ],
        trial_counts=trial_counts(total=2, completed=2, withExecution=2),
        trace_summary={
            "trialsWithTrace": 2,
            "traceCount": 2,
            "spanCount": 6,
            "toolSpanCount": 2,
        },
        stability=None,
        comparison=None,
    )

    assert len(result["failureGroups"]) == 1
    group = result["failureGroups"][0]
    assert group["category"] == "TOOL_EXECUTION_ERROR"
    assert group["count"] == 2
    assert group["caseKeys"] == ["case-1", "case-2"]
    assert group["relatedSpanIds"] == ["span-1", "span-2"]
    assert group["recommendations"]
    assert any(item["priority"] == "MEDIUM" for item in result["findings"])


def test_baseline_regression_is_promoted_to_the_top_of_the_diagnosis() -> None:
    result = build_run_diagnosis(
        run=run_context(),
        summary={
            "totalTrials": 2,
            "evaluationCoverage": 1.0,
            "metrics": {},
            "incompleteCount": 0,
            "evaluatorErrorCount": 0,
            "judgeErrorCount": 0,
            "infrastructureErrorCount": 0,
        },
        metric_results=[],
        attributions=[],
        trial_counts=trial_counts(total=2, completed=2, withExecution=2),
        trace_summary={"trialsWithTrace": 2, "traceCount": 2, "spanCount": 4},
        stability=None,
        comparison={
            "comparable": True,
            "verdict": {
                "status": "REGRESSED",
                "label": "出现回归",
                "summary": "1 个样本指标回归。",
                "reasons": ["样本级回归优先于总体平均分变化。"],
            },
            "caseChanges": {"improved": 0, "regressed": 1, "unchanged": 0, "missing": 0},
        },
    )

    assert result["verdict"]["status"] == "REGRESSED"
    assert result["findings"][0]["title"] == "与基线相比出现回归"
    assert result["comparison"]["caseChanges"]["regressed"] == 1


def test_active_run_returns_a_running_diagnosis_instead_of_an_error() -> None:
    result = build_run_diagnosis(
        run={**run_context(), "status": "RUNNING"},
        summary=None,
        metric_results=[],
        attributions=[],
        trial_counts=trial_counts(
            completed=2,
            failed=0,
            withExecution=2,
            total=5,
        ),
        trace_summary={
            "trialsWithTrace": 2,
            "traceCount": 2,
            "spanCount": 8,
            "toolSpanCount": 1,
        },
        stability=None,
        comparison=None,
    )

    assert result["status"] == "RUNNING"
    assert result["verdict"]["status"] == "RUNNING"
    assert "完成后" in result["verdict"]["summary"]


def test_trace_summary_reads_the_frozen_span_type_field() -> None:
    execution = SimpleNamespace(
        trace=SimpleNamespace(
            spans=[
                SimpleNamespace(span_type="TOOL"),
                SimpleNamespace(span_type="RETRIEVER"),
            ]
        )
    )
    trial = SimpleNamespace(execution_result_id="execution-1")

    result = summarize_trace_coverage(
        trials=[trial],
        executions={"execution-1": execution},
    )

    assert result == {
        "trialsWithTrace": 1,
        "traceCount": 1,
        "spanCount": 2,
        "toolSpanCount": 1,
    }
