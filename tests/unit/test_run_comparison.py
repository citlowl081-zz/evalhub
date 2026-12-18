from evalhub.application.run_comparison import build_run_comparison
from evalhub.domain.models import ComparabilityResult


def summary(**overrides):
    return {
        "metrics": {},
        "incompleteCount": 0,
        "evaluatorErrorCount": 0,
        "judgeErrorCount": 0,
        "infrastructureErrorCount": 0,
        **overrides,
    }


def metadata(side: str, version: int) -> dict:
    return {
        "id": f"run-{side}",
        "pipelineCode": f"PL-000{1 if side == 'a' else 2}",
        "canonicalName": f"知识库 · 质量管理 v{version} · 检索评测",
        "status": "COMPLETED",
        "targetId": "target-1",
        "targetDisplayName": "知识库 · 质量管理",
        "targetVersion": version,
        "datasetVersionId": "dataset-v1",
        "benchmarkVersionId": "benchmark-v1",
        "datasetName": "质量管理题集",
        "datasetVersion": 1,
        "benchmarkName": "检索评测",
        "benchmarkVersion": 1,
        "ragMode": "RETRIEVAL_ONLY",
        "manifest": {
            "dataset_version_id": "dataset-v1",
            "benchmark_version_id": "benchmark-v1",
            "target_version_id": f"target-v{version}",
            "evaluator_set_hash": "evals",
            "judge_set_hash": "none",
            "execution_conditions_hash": "conditions",
            "rag_mode": "RETRIEVAL_ONLY",
        },
    }


def test_same_system_version_change_reports_direction_and_checks() -> None:
    result = build_run_comparison(
        comparability=ComparabilityResult(
            comparable=True,
            allowed_changes=["target_version_id"],
            reason="comparable",
        ),
        left=metadata("a", 1),
        right=metadata("b", 2),
        left_summary=summary(
            metrics={
                "recall_at_k": {
                    "value": 0.7,
                    "validCount": 5,
                    "passedCount": 3,
                    "failedCount": 2,
                    "notApplicableCount": 0,
                    "dataMissingCount": 0,
                    "evaluatorErrorCount": 0,
                    "judgeErrorCount": 0,
                    "infrastructureErrorCount": 0,
                }
            },
            averageTargetLatencyMs=100.0,
        ),
        right_summary=summary(
            metrics={
                "recall_at_k": {
                    "value": 0.8,
                    "validCount": 5,
                    "passedCount": 4,
                    "failedCount": 1,
                    "notApplicableCount": 0,
                    "dataMissingCount": 0,
                    "evaluatorErrorCount": 0,
                    "judgeErrorCount": 0,
                    "infrastructureErrorCount": 0,
                }
            },
            averageTargetLatencyMs=80.0,
        ),
        left_metric_results=[],
        right_metric_results=[],
        left_case_keys={"c1", "c2"},
        right_case_keys={"c1", "c2"},
    )

    assert result["comparisonMode"] == "SAME_SYSTEM_VERSION"
    target_check = next(item for item in result["checks"] if item["key"] == "target_version_id")
    assert target_check["status"] == "ALLOWED"
    metrics = {item["metricKey"]: item for item in result["metrics"]}
    assert metrics["recall_at_k"]["direction"] == "HIGHER_IS_BETTER"
    assert metrics["recall_at_k"]["change"] == "IMPROVED"
    assert metrics["recall_at_k"]["delta"] == 0.1
    assert metrics["averageTargetLatencyMs"]["direction"] == "LOWER_IS_BETTER"
    assert metrics["averageTargetLatencyMs"]["change"] == "IMPROVED"
    assert result["verdict"]["status"] == "IMPROVED"


def test_case_regression_wins_over_a_better_average() -> None:
    result = build_run_comparison(
        comparability=ComparabilityResult(
            comparable=True,
            allowed_changes=["target_version_id"],
            reason="comparable",
        ),
        left=metadata("a", 1),
        right=metadata("b", 2),
        left_summary=summary(metrics={"recall_at_k": {"value": 0.7}}),
        right_summary=summary(metrics={"recall_at_k": {"value": 0.8}}),
        left_metric_results=[
            {
                "caseKey": "c1",
                "metricKey": "task_completion",
                "trialIndex": 0,
                "status": "PASSED",
                "value": True,
                "normalized": 1.0,
            }
        ],
        right_metric_results=[
            {
                "caseKey": "c1",
                "metricKey": "task_completion",
                "trialIndex": 0,
                "status": "FAILED",
                "value": False,
                "normalized": 0.0,
            }
        ],
        left_case_keys={"c1"},
        right_case_keys={"c1"},
    )

    assert result["caseChanges"]["regressed"] == 1
    assert result["verdict"]["status"] == "REGRESSED"


def test_missing_case_marks_comparison_incomplete_instead_of_passing() -> None:
    result = build_run_comparison(
        comparability=ComparabilityResult(
            comparable=True,
            allowed_changes=["target_version_id"],
            reason="comparable",
        ),
        left=metadata("a", 1),
        right=metadata("b", 2),
        left_summary=summary(metrics={"recall_at_k": {"value": 0.7}}),
        right_summary=summary(metrics={"recall_at_k": {"value": 0.8}}),
        left_metric_results=[
            {
                "caseKey": "c1",
                "metricKey": "recall_at_k",
                "trialIndex": 0,
                "status": "PASSED",
                "value": 1.0,
            }
        ],
        right_metric_results=[],
        left_case_keys={"c1"},
        right_case_keys={"c1"},
    )

    assert result["caseChanges"]["missing"] == 1
    assert result["verdict"]["status"] == "INCOMPLETE"


def test_incomparable_runs_do_not_get_an_improvement_verdict() -> None:
    result = build_run_comparison(
        comparability=ComparabilityResult(
            comparable=False,
            undeclared_changes=["dataset_version_id"],
            reason="incomparable",
        ),
        left=metadata("a", 1),
        right=metadata("b", 2),
        left_summary=summary(metrics={"recall_at_k": {"value": 0.7}}),
        right_summary=summary(metrics={"recall_at_k": {"value": 0.9}}),
        left_metric_results=[],
        right_metric_results=[],
        left_case_keys={"c1"},
        right_case_keys={"c1"},
    )

    assert result["verdict"]["status"] == "INCOMPARABLE"


def test_lower_is_better_error_rate_is_marked_as_regression_when_it_rises() -> None:
    result = build_run_comparison(
        comparability=ComparabilityResult(
            comparable=True,
            allowed_changes=["target_version_id"],
            reason="comparable",
        ),
        left=metadata("a", 1),
        right=metadata("b", 2),
        left_summary=summary(metrics={"invalid_tool_call_rate": {"value": 0.1}}),
        right_summary=summary(metrics={"invalid_tool_call_rate": {"value": 0.3}}),
        left_metric_results=[],
        right_metric_results=[],
        left_case_keys={"c1"},
        right_case_keys={"c1"},
    )

    metric = result["metrics"][0]
    assert metric["direction"] == "LOWER_IS_BETTER"
    assert metric["change"] == "REGRESSED"
    assert result["verdict"]["status"] == "REGRESSED"
