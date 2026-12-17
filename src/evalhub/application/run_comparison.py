from __future__ import annotations

from typing import Any

from evalhub.application.metric_semantics import metric_semantics
from evalhub.domain.models import ComparabilityResult

_FACTOR_LABELS = {
    "dataset_version_id": "数据集版本",
    "benchmark_version_id": "评测方案版本",
    "target_version_id": "被测系统版本",
    "evaluator_set_hash": "指标集合",
    "judge_set_hash": "评分模型或提示词",
    "execution_conditions_hash": "执行条件",
    "rag_mode": "RAG 模式",
    "workflow_id": "任务流程",
}

_FACTOR_ORDER = list(_FACTOR_LABELS)

_TOP_LEVEL_METRICS = (
    "executionSuccessRate",
    "evaluationCoverage",
    "infrastructureErrorRate",
    "judgeErrorRate",
    "averageTargetLatencyMs",
    "p95TargetLatencyMs",
    "totalInputTokens",
    "totalOutputTokens",
)

_TERMINAL_STATUSES = {
    "COMPLETED",
    "COMPLETED_WITH_ERRORS",
    "INCOMPLETE",
    "FAILED",
    "CANCELLED",
}

_VALID_METRIC_STATUSES = {"PASSED", "FAILED"}
_ERROR_STATUSES = {"EVALUATOR_ERROR", "JUDGE_ERROR", "INFRASTRUCTURE_ERROR"}


def build_run_comparison(
    *,
    comparability: ComparabilityResult,
    left: dict[str, Any],
    right: dict[str, Any],
    left_summary: dict[str, Any] | None,
    right_summary: dict[str, Any] | None,
    left_metric_results: list[dict[str, Any]],
    right_metric_results: list[dict[str, Any]],
    left_case_keys: set[str],
    right_case_keys: set[str],
) -> dict[str, Any]:
    checks = _comparison_checks(comparability, left, right)
    metrics = _metric_rows(
        left_summary=left_summary,
        right_summary=right_summary,
        comparable=comparability.comparable,
    )
    case_changes = _case_changes(left_metric_results, right_metric_results)
    left_only = sorted(left_case_keys - right_case_keys)
    right_only = sorted(right_case_keys - left_case_keys)
    case_changes["coverage"] = {
        "leftCount": len(left_case_keys),
        "rightCount": len(right_case_keys),
        "matchedCount": len(left_case_keys & right_case_keys),
        "leftOnly": left_only,
        "rightOnly": right_only,
    }
    verdict = _verdict(
        comparability=comparability,
        left=left,
        right=right,
        left_summary=left_summary,
        right_summary=right_summary,
        metrics=metrics,
        case_changes=case_changes,
    )
    return {
        "comparable": comparability.comparable,
        "allowedChanges": list(comparability.allowed_changes),
        "undeclaredChanges": list(comparability.undeclared_changes),
        "missingFactors": list(comparability.missing_factors),
        "reason": comparability.reason,
        "comparisonMode": _comparison_mode(left, right),
        "left": left,
        "right": right,
        "checks": checks,
        "metrics": metrics,
        "caseChanges": case_changes,
        "verdict": verdict,
    }


def _comparison_mode(left: dict[str, Any], right: dict[str, Any]) -> str:
    left_target = str(left.get("targetId") or "")
    right_target = str(right.get("targetId") or "")
    if not left_target or not right_target:
        return "UNKNOWN"
    if left_target != right_target:
        return "CROSS_SYSTEM"
    if left.get("targetVersion") != right.get("targetVersion"):
        return "SAME_SYSTEM_VERSION"
    return "SAME_SYSTEM"


def _comparison_checks(
    comparability: ComparabilityResult,
    left: dict[str, Any],
    right: dict[str, Any],
) -> list[dict[str, Any]]:
    manifests = (left.get("manifest") or {}, right.get("manifest") or {})
    present = set(manifests[0]) | set(manifests[1])
    present |= set(comparability.allowed_changes)
    present |= set(comparability.undeclared_changes)
    present |= set(comparability.missing_factors)
    ordered = [key for key in _FACTOR_ORDER if key in present] + sorted(
        key for key in present if key not in _FACTOR_ORDER
    )
    checks = []
    for factor in ordered:
        if factor in comparability.missing_factors:
            status = "MISSING"
        elif factor in comparability.undeclared_changes:
            status = "BLOCKED"
        elif factor in comparability.allowed_changes:
            status = "ALLOWED"
        else:
            status = "MATCH"
        checks.append(
            {
                "key": factor,
                "label": _FACTOR_LABELS.get(factor, factor),
                "status": status,
                "leftValue": _factor_value(factor, left),
                "rightValue": _factor_value(factor, right),
            }
        )
    return checks


def _factor_value(factor: str, run: dict[str, Any]) -> str | None:
    if factor == "dataset_version_id":
        return _versioned_name(run.get("datasetName"), run.get("datasetVersion"))
    if factor == "benchmark_version_id":
        return _versioned_name(run.get("benchmarkName"), run.get("benchmarkVersion"))
    if factor == "target_version_id":
        return _versioned_name(run.get("targetDisplayName"), run.get("targetVersion"))
    if factor == "rag_mode":
        return _rag_mode_label(run.get("ragMode"))
    if factor == "workflow_id":
        return str(run.get("workflowId") or "未指定")
    if factor in {
        "evaluator_set_hash",
        "judge_set_hash",
        "execution_conditions_hash",
    }:
        return str((run.get("manifest") or {}).get(factor) or "未记录")
    return str((run.get("manifest") or {}).get(factor) or "未记录")


def _metric_rows(
    *,
    left_summary: dict[str, Any] | None,
    right_summary: dict[str, Any] | None,
    comparable: bool,
) -> list[dict[str, Any]]:
    left_metrics = (left_summary or {}).get("metrics") or {}
    right_metrics = (right_summary or {}).get("metrics") or {}
    keys = list(dict.fromkeys([*left_metrics, *right_metrics, *_TOP_LEVEL_METRICS]))
    rows = []
    for key in keys:
        semantics = metric_semantics(key)
        left = _metric_side(
            key=key,
            metric=(left_metrics.get(key) if isinstance(left_metrics, dict) else None),
            summary=left_summary,
        )
        right = _metric_side(
            key=key,
            metric=(right_metrics.get(key) if isinstance(right_metrics, dict) else None),
            summary=right_summary,
        )
        if (
            key in _TOP_LEVEL_METRICS
            and left["value"] is None
            and right["value"] is None
        ):
            continue
        delta = (
            round(right["value"] - left["value"], 12)
            if isinstance(left["value"], (int, float))
            and isinstance(right["value"], (int, float))
            else None
        )
        rows.append(
            {
                **semantics,
                "left": left,
                "right": right,
                "delta": delta,
                "countsAvailable": key not in _TOP_LEVEL_METRICS,
                "change": _metric_change(
                    delta=delta,
                    higher_is_better=semantics["higherIsBetter"],
                    comparable=comparable,
                    left_value=left["value"],
                    right_value=right["value"],
                ),
            }
        )
    rows.sort(key=lambda item: (item["order"], item["title"]))
    for row in rows:
        row.pop("order", None)
    return rows


def _metric_side(
    *,
    key: str,
    metric: Any,
    summary: dict[str, Any] | None,
) -> dict[str, Any]:
    record = metric if isinstance(metric, dict) else {}
    value = (summary or {}).get(key) if key in _TOP_LEVEL_METRICS else record.get("value")
    return {
        "value": (
            float(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else None
        ),
        "validCount": _integer(record.get("validCount")),
        "passedCount": _integer(record.get("passedCount")),
        "failedCount": _integer(record.get("failedCount")),
        "notApplicableCount": _integer(record.get("notApplicableCount")),
        "dataMissingCount": _integer(record.get("dataMissingCount")),
        "errorCount": sum(
            _integer(record.get(name))
            for name in (
                "evaluatorErrorCount",
                "judgeErrorCount",
                "infrastructureErrorCount",
            )
        ),
    }


def _metric_change(
    *,
    delta: float | None,
    higher_is_better: bool,
    comparable: bool,
    left_value: float | None,
    right_value: float | None,
) -> str:
    if not comparable:
        return "NOT_COMPARABLE"
    if delta is None or left_value is None or right_value is None:
        return "MISSING"
    if abs(delta) < 1e-9:
        return "UNCHANGED"
    improved = delta > 0 if higher_is_better else delta < 0
    return "IMPROVED" if improved else "REGRESSED"


def _case_changes(
    left_results: list[dict[str, Any]],
    right_results: list[dict[str, Any]],
) -> dict[str, Any]:
    left = _metric_result_index(left_results)
    right = _metric_result_index(right_results)
    rows = []
    counts = {"improved": 0, "regressed": 0, "unchanged": 0, "missing": 0, "incomplete": 0}
    for key in sorted(left.keys() | right.keys()):
        left_row = left.get(key)
        right_row = right.get(key)
        case_key, metric_key, _trial_index = key
        semantics = metric_semantics(metric_key)
        outcome = _case_outcome(left_row, right_row, semantics)
        counts[outcome.lower()] += 1
        rows.append(
            {
                "caseKey": case_key,
                "metricKey": metric_key,
                "title": semantics["title"],
                "direction": semantics["direction"],
                "leftStatus": _status(left_row),
                "rightStatus": _status(right_row),
                "leftValue": _metric_result_value(left_row),
                "rightValue": _metric_result_value(right_row),
                "delta": _result_delta(left_row, right_row),
                "change": outcome,
            }
        )
    return {**counts, "rows": rows}


def _metric_result_index(
    rows: list[dict[str, Any]],
) -> dict[tuple[str, str, int], dict[str, Any]]:
    indexed: dict[tuple[str, str, int], dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = (
            str(row.get("caseKey") or ""),
            str(row.get("metricKey") or ""),
            _integer(row.get("trialIndex")),
        )
        if key[2] < 0:
            key = (key[0], key[1], 0)
        indexed[key] = row
    return indexed


def _case_outcome(
    left: dict[str, Any] | None,
    right: dict[str, Any] | None,
    semantics: dict[str, Any],
) -> str:
    if left is None or right is None:
        return "MISSING"
    left_status = _status(left)
    right_status = _status(right)
    if left_status in _ERROR_STATUSES or right_status in _ERROR_STATUSES:
        return "INCOMPLETE"
    if left_status not in _VALID_METRIC_STATUSES or right_status not in _VALID_METRIC_STATUSES:
        return "MISSING"
    delta = _result_delta(left, right)
    if delta is None:
        left_rank = 1 if left_status == "PASSED" else 0
        right_rank = 1 if right_status == "PASSED" else 0
        if left_rank == right_rank:
            return "UNCHANGED"
        return "IMPROVED" if right_rank > left_rank else "REGRESSED"
    if abs(delta) < 1e-9:
        return "UNCHANGED"
    improved = delta > 0 if semantics["higherIsBetter"] else delta < 0
    return "IMPROVED" if improved else "REGRESSED"


def _result_delta(
    left: dict[str, Any] | None,
    right: dict[str, Any] | None,
) -> float | None:
    left_value = _metric_result_value(left)
    right_value = _metric_result_value(right)
    if left_value is None or right_value is None:
        return None
    return right_value - left_value


def _metric_result_value(row: dict[str, Any] | None) -> float | None:
    if row is None:
        return None
    value = row.get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    normalized = row.get("normalized")
    if isinstance(normalized, (int, float)) and not isinstance(normalized, bool):
        return float(normalized)
    return None


def _verdict(
    *,
    comparability: ComparabilityResult,
    left: dict[str, Any],
    right: dict[str, Any],
    left_summary: dict[str, Any] | None,
    right_summary: dict[str, Any] | None,
    metrics: list[dict[str, Any]],
    case_changes: dict[str, Any],
) -> dict[str, Any]:
    if not comparability.comparable:
        return _verdict_value(
            "INCOMPARABLE",
            "不可比",
            "固定条件不一致，不能比较分数。",
            ["先统一数据集、评测方案、指标和评分条件。"],
        )
    incomplete_reasons = _incomplete_reasons(left, right, left_summary, right_summary, case_changes)
    if incomplete_reasons:
        return _verdict_value(
            "INCOMPLETE",
            "评测不完整",
            "还有缺失或出错的证据，先补齐后再判断版本变化。",
            incomplete_reasons,
        )
    improved_metrics = [row for row in metrics if row["change"] == "IMPROVED"]
    regressed_metrics = [row for row in metrics if row["change"] == "REGRESSED"]
    improved_cases = _integer(case_changes.get("improved"))
    regressed_cases = _integer(case_changes.get("regressed"))
    has_improvement = bool(improved_metrics) or improved_cases > 0
    has_regression = bool(regressed_metrics) or regressed_cases > 0
    summary = (
        f"{len(improved_metrics)} 项指标变好，{len(regressed_metrics)} 项指标变差；"
        f"{improved_cases} 个样本指标改善，{regressed_cases} 个样本指标回归。"
    )
    if regressed_cases > 0 and improved_cases == 0:
        return _verdict_value(
            "REGRESSED",
            "出现回归",
            summary,
            ["样本级回归优先于总体平均分变化。"],
        )
    if has_improvement and has_regression:
        return _verdict_value(
            "MIXED",
            "有取有舍",
            summary,
            ["同时存在提升和回归，不能只看平均值。"],
        )
    if has_regression:
        return _verdict_value(
            "REGRESSED",
            "出现回归",
            summary,
            ["至少一项指标或样本比基线更差。"],
        )
    if has_improvement:
        return _verdict_value(
            "IMPROVED",
            "整体改善",
            summary,
            ["没有发现指标或样本回归。"],
        )
    return _verdict_value(
        "UNCHANGED",
        "没有变化",
        summary,
        [],
    )


def _incomplete_reasons(
    left: dict[str, Any],
    right: dict[str, Any],
    left_summary: dict[str, Any] | None,
    right_summary: dict[str, Any] | None,
    case_changes: dict[str, Any],
) -> list[str]:
    reasons = []
    if (
        left.get("status") not in _TERMINAL_STATUSES
        or right.get("status") not in _TERMINAL_STATUSES
    ):
        reasons.append("至少一次运行尚未结束")
    if left_summary is None or right_summary is None:
        reasons.append("至少一次运行没有汇总结果")
    coverage = case_changes.get("coverage") or {}
    if coverage.get("leftOnly") or coverage.get("rightOnly"):
        reasons.append("两次运行的用例集合不完全一致")
    if _integer(case_changes.get("missing")) > 0:
        reasons.append("存在只在单侧出现的指标结果")
    if _integer(case_changes.get("incomplete")) > 0:
        reasons.append("存在评分器或 Judge 出错的结果")
    for summary in (left_summary or {}, right_summary or {}):
        if any(
            _integer(summary.get(name)) > 0
            for name in (
                "incompleteCount",
                "evaluatorErrorCount",
                "judgeErrorCount",
                "infrastructureErrorCount",
            )
        ):
            reasons.append("运行汇总包含未完成或错误结果")
            break
    return list(dict.fromkeys(reasons))


def _verdict_value(
    status: str,
    label: str,
    summary: str,
    reasons: list[str],
) -> dict[str, Any]:
    return {
        "status": status,
        "label": label,
        "summary": summary,
        "reasons": reasons,
    }


def _versioned_name(name: Any, version: Any) -> str | None:
    if not name:
        return None
    return f"{name} v{version}" if version not in {None, ""} else str(name)


def _rag_mode_label(value: Any) -> str:
    return {
        "RETRIEVAL_ONLY": "只评检索",
        "GENERATION_ONLY": "只评生成",
        "END_TO_END": "检索加生成",
    }.get(str(value or ""), str(value or "未设置"))


def _status(row: dict[str, Any] | None) -> str:
    return str((row or {}).get("status") or "")


def _integer(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0
