from __future__ import annotations

from collections import defaultdict
from typing import Any

from evalhub.application.metric_semantics import metric_semantics
from evalhub.domain.models import utc_now

_TOP_LEVEL_METRICS = (
    "executionSuccessRate",
    "evaluationCoverage",
    "infrastructureErrorRate",
    "judgeErrorRate",
)

_RESOURCE_LABELS = {
    "averageTargetLatencyMs": ("平均目标延迟", "ms"),
    "p95TargetLatencyMs": ("P95 目标延迟", "ms"),
    "totalInputTokens": ("输入 Token", "Token"),
    "totalOutputTokens": ("输出 Token", "Token"),
    "durationSeconds": ("运行总用时", "秒"),
}

_CATEGORY_LABELS = {
    "KNOWLEDGE_MISSING": "知识缺失",
    "RETRIEVAL_MISS": "没检索到",
    "RETRIEVAL_RANKING_ERROR": "检索排序错误",
    "CONTEXT_SELECTION_ERROR": "上下文选错",
    "GENERATION_ERROR": "生成错误",
    "UNSUPPORTED_CLAIM": "没有依据的说法",
    "INCORRECT_REFUSAL": "不该拒答",
    "CITATION_ERROR": "引用错误",
    "TARGET_EXECUTION_ERROR": "被测系统执行失败",
    "JUDGE_ERROR": "打分出错",
    "INFRASTRUCTURE_ERROR": "平台基础设施错误",
    "INSUFFICIENT_EVIDENCE": "证据不足",
    "GOAL_NOT_COMPLETED": "目标没完成",
    "TOOL_SELECTION_ERROR": "工具选错",
    "TOOL_ARGUMENT_ERROR": "工具参数错",
    "TOOL_EXECUTION_ERROR": "工具执行失败",
    "TOOL_RESULT_MISINTERPRETATION": "误读工具结果",
    "MISSING_REQUIRED_ACTION": "漏了必要动作",
    "REDUNDANT_ACTION": "多余动作",
    "CONTEXT_INCONSISTENCY": "前后不一致",
    "POLICY_VIOLATION": "违反规则",
    "ENVIRONMENT_STATE_MISMATCH": "终态不对",
    "FALSE_SUCCESS_RESPONSE": "谎报成功",
    "RECOVERY_FAILED": "没能恢复",
    "MAX_STEPS_EXCEEDED": "超过最大步数",
    "TIMEOUT": "超时",
}

_CATEGORY_ACTIONS = {
    "KNOWLEDGE_MISSING": "检查知识库是否包含标准证据，并确认文档版本已正确发布。",
    "RETRIEVAL_MISS": "检查查询改写、检索召回和知识索引版本，优先复核漏检样本。",
    "RETRIEVAL_RANKING_ERROR": "对比初检、融合和重排阶段，检查排序策略是否把正确证据排低。",
    "CONTEXT_SELECTION_ERROR": "检查最终上下文预算和筛选规则，避免把已召回的正确证据丢掉。",
    "GENERATION_ERROR": "使用相同上下文对照不同生成配置，定位回答生成问题。",
    "UNSUPPORTED_CLAIM": "检查回答是否超出检索证据，并复核忠实度评分理由。",
    "INCORRECT_REFUSAL": "检查可答判定和拒答策略，确认可回答问题没有被错误拒绝。",
    "CITATION_ERROR": "核对引用映射，确保最终回答引用实际使用的证据。",
    "TARGET_EXECUTION_ERROR": "检查被测系统可用性、超时和业务错误返回。",
    "JUDGE_ERROR": "先检查评分模型、提示词、JSON Schema 和凭据，不要把评分错误当作 0 分。",
    "INFRASTRUCTURE_ERROR": "检查 Worker、数据库、Redis 和调度链路，再判断业务效果。",
    "GOAL_NOT_COMPLETED": "复核失败样本的目标要求和最终业务状态。",
    "TOOL_SELECTION_ERROR": "检查工具目录和工具选择策略，补充必要工具约束。",
    "TOOL_ARGUMENT_ERROR": "检查参数 Schema、字段映射和工具调用前的参数校验。",
    "TOOL_EXECUTION_ERROR": "检查外部工具返回、重试和超时处理。",
    "TOOL_RESULT_MISINTERPRETATION": "检查 Agent 是否正确读取工具结果，避免失败后仍宣称成功。",
    "MISSING_REQUIRED_ACTION": "检查必要动作是否被跳过，并补充流程约束或终态验证。",
    "REDUNDANT_ACTION": "检查重复调用策略和停止条件，减少无效步骤。",
    "CONTEXT_INCONSISTENCY": "检查多轮状态和上下文保持逻辑。",
    "POLICY_VIOLATION": "立即复核规则命中证据，修复策略约束后再回归。",
    "ENVIRONMENT_STATE_MISMATCH": "对比业务终态与预期终态，定位状态写入或同步问题。",
    "FALSE_SUCCESS_RESPONSE": "优先复核谎报成功样本，确保最终文字与业务终态一致。",
    "RECOVERY_FAILED": "检查失败后的恢复策略和重试条件。",
    "MAX_STEPS_EXCEEDED": "检查循环退出条件和步骤预算。",
    "TIMEOUT": "检查超时预算和目标响应时间，定位慢步骤。",
    "INSUFFICIENT_EVIDENCE": "补充可观测字段或人工复核，不要从现有证据中猜根因。",
}

_PRIORITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
_SEVERITY_ORDER = {"CRITICAL": 0, "ERROR": 1, "WARNING": 2, "INFO": 3}


def summarize_trace_coverage(*, trials: list[Any], executions: dict[str, Any]) -> dict[str, int]:
    traces = []
    for trial in trials:
        execution_id = getattr(trial, "execution_result_id", None)
        execution = executions.get(execution_id) if execution_id else None
        trace = getattr(execution, "trace", None) if execution is not None else None
        if trace is not None:
            traces.append(trace)
    return {
        "trialsWithTrace": len(traces),
        "traceCount": len(traces),
        "spanCount": sum(len(trace.spans) for trace in traces),
        "toolSpanCount": sum(
            getattr(span, "span_type", getattr(span, "type", None)) == "TOOL"
            for trace in traces
            for span in trace.spans
        ),
    }


def build_run_diagnosis(
    *,
    run: dict[str, Any],
    summary: dict[str, Any] | None,
    metric_results: list[dict[str, Any]],
    attributions: list[dict[str, Any]],
    trial_counts: dict[str, Any],
    trace_summary: dict[str, Any],
    stability: dict[str, Any] | None,
    comparison: dict[str, Any] | None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    completeness = _completeness(
        summary=summary,
        trial_counts=trial_counts,
        trace_summary=trace_summary,
    )
    metrics = _metrics(summary, metric_results, comparison)
    failure_groups = _failure_groups(attributions)
    stability_view = _stability(summary, trial_counts, stability)
    resources = _resources(run, summary)
    verdict = _verdict(
        run=run,
        summary=summary,
        completeness=completeness,
        metrics=metrics,
        failure_groups=failure_groups,
        comparison=comparison,
    )
    findings = _findings(
        completeness=completeness,
        metrics=metrics,
        failure_groups=failure_groups,
        stability=stability_view,
        comparison=comparison,
    )
    recommendations = _recommendations(
        completeness=completeness,
        metrics=metrics,
        failure_groups=failure_groups,
        stability=stability_view,
        comparison=comparison,
    )
    limitations = _limitations(
        run=run,
        completeness=completeness,
        metrics=metrics,
        resources=resources,
        comparison=comparison,
    )
    result: dict[str, Any] = {
        "schemaVersion": "evalhub-diagnosis-v1",
        "generatedAt": generated_at or utc_now().isoformat(),
        "status": _diagnosis_status(run, summary),
        "run": run,
        "verdict": verdict,
        "completeness": completeness,
        "metrics": metrics,
        "failureGroups": failure_groups,
        "stability": stability_view,
        "resources": resources,
        "comparison": (
            {
                "comparable": comparison.get("comparable"),
                "comparisonMode": comparison.get("comparisonMode"),
                "verdict": comparison.get("verdict"),
                "caseChanges": comparison.get("caseChanges"),
            }
            if comparison is not None
            else None
        ),
        "findings": findings,
        "recommendations": recommendations,
        "limitations": limitations,
    }
    result["markdown"] = render_diagnosis_markdown(result)
    return result


def _diagnosis_status(run: dict[str, Any], summary: dict[str, Any] | None) -> str:
    if summary is not None:
        return "READY"
    return "RUNNING" if run.get("status") in {"QUEUED", "RUNNING"} else "INCOMPLETE"


def _completeness(
    *,
    summary: dict[str, Any] | None,
    trial_counts: dict[str, Any],
    trace_summary: dict[str, Any],
) -> dict[str, Any]:
    total = int(trial_counts.get("total") or (summary or {}).get("totalTrials") or 0)
    with_execution = int(trial_counts.get("withExecution") or 0)
    with_trace = int(trace_summary.get("trialsWithTrace") or 0)
    trace_coverage = round(with_trace / with_execution, 6) if with_execution else None
    issues = []
    if int(trial_counts.get("failed") or 0):
        issues.append(f"{trial_counts['failed']} 个用例执行失败")
    if int(trial_counts.get("incomplete") or 0):
        issues.append(f"{trial_counts['incomplete']} 个用例评测不完整")
    if int(trial_counts.get("cancelled") or 0):
        issues.append(f"{trial_counts['cancelled']} 个用例已取消")
    if with_execution < total:
        issues.append(f"只有 {with_execution}/{total} 个用例保存了执行结果")
    if with_execution and with_trace < with_execution:
        issues.append(f"只有 {with_trace}/{with_execution} 个已执行用例保存了 Trace")
    body = summary or {}
    for key, label in (
        ("infrastructureErrorCount", "平台基础设施错误"),
        ("evaluatorErrorCount", "Evaluator 错误"),
        ("judgeErrorCount", "Judge 错误"),
    ):
        if int(body.get(key) or 0):
            issues.append(f"{label} {body[key]} 次")
    return {
        "totalTrials": total,
        "completedTrials": int(trial_counts.get("completed") or 0),
        "failedTrials": int(trial_counts.get("failed") or 0),
        "incompleteTrials": int(trial_counts.get("incomplete") or 0),
        "cancelledTrials": int(trial_counts.get("cancelled") or 0),
        "withExecution": with_execution,
        "withTrace": with_trace,
        "traceCoverage": trace_coverage,
        "traceCount": int(trace_summary.get("traceCount") or 0),
        "spanCount": int(trace_summary.get("spanCount") or 0),
        "toolSpanCount": int(trace_summary.get("toolSpanCount") or 0),
        "evaluationCoverage": _number(body.get("evaluationCoverage")),
        "issues": issues,
    }


def _metrics(
    summary: dict[str, Any] | None,
    metric_results: list[dict[str, Any]],
    comparison: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    body = summary or {}
    source_metrics = body.get("metrics") if isinstance(body.get("metrics"), dict) else {}
    comparison_metrics = {
        str(row.get("metricKey")): row
        for row in (comparison or {}).get("metrics", [])
        if isinstance(row, dict)
    }
    rows = []
    for key, raw in source_metrics.items():
        record = raw if isinstance(raw, dict) else {}
        delta = comparison_metrics.get(str(key))
        rows.append(
            _metric_row(
                key=str(key),
                value=_number(record.get("value")),
                record=record,
                metric_results=metric_results,
                comparison=delta,
                scope="DOMAIN",
            )
        )
    for key in _TOP_LEVEL_METRICS:
        value = _number(body.get(key))
        if value is None:
            continue
        delta = comparison_metrics.get(key)
        rows.append(
            _metric_row(
                key=key,
                value=value,
                record=None,
                metric_results=metric_results,
                comparison=delta,
                scope="OPERATIONAL",
            )
        )
    rows.sort(
        key=lambda item: (
            _priority_index(
                "HIGH"
                if item["status"] == "ERROR"
                else "MEDIUM"
                if item["status"] in {"DATA_MISSING", "NOT_APPLICABLE"}
                else "INFO"
            ),
            item["metricKey"],
        )
    )
    return rows


def _metric_row(
    *,
    key: str,
    value: float | None,
    record: dict[str, Any] | None,
    metric_results: list[dict[str, Any]],
    comparison: dict[str, Any] | None,
    scope: str,
) -> dict[str, Any]:
    semantics = metric_semantics(key)
    source = record or {}
    valid = int(source.get("validCount") or 0)
    not_applicable = int(source.get("notApplicableCount") or 0)
    missing = int(source.get("dataMissingCount") or 0)
    errors = sum(
        int(source.get(name) or 0)
        for name in (
            "evaluatorErrorCount",
            "judgeErrorCount",
            "infrastructureErrorCount",
        )
    )
    if errors:
        status = "ERROR"
    elif record is not None and valid == 0 and not_applicable:
        status = "NOT_APPLICABLE"
    elif record is not None and valid == 0 and missing:
        status = "DATA_MISSING"
    elif record is not None and valid == 0:
        status = "NO_RESULT"
    elif missing or not_applicable:
        status = "PARTIAL"
    else:
        status = "SCORED"
    reasons = list(
        dict.fromkeys(
            _reason_text(str(row.get("reason") or ""))
            for row in metric_results
            if isinstance(row, dict)
            and str(row.get("metricKey") or "") == key
            and str(row.get("reason") or "").strip()
        )
    )[:5]
    return {
        "metricKey": key,
        "title": semantics["title"],
        "direction": semantics["direction"],
        "unit": semantics["unit"],
        "category": semantics["category"],
        "scope": scope,
        "value": value,
        "status": status,
        "validCount": valid,
        "passedCount": int(source.get("passedCount") or 0),
        "failedCount": int(source.get("failedCount") or 0),
        "notApplicableCount": not_applicable,
        "dataMissingCount": missing,
        "errorCount": errors,
        "reasons": reasons,
        "baselineDelta": _number((comparison or {}).get("delta")),
        "baselineChange": str((comparison or {}).get("change") or "") or None,
    }


def _failure_groups(attributions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in attributions:
        if isinstance(row, dict) and row.get("category"):
            grouped[str(row["category"])].append(row)
    groups = []
    for category, rows in grouped.items():
        case_keys = sorted(
            {str(row.get("caseKey")) for row in rows if row.get("caseKey")}
        )
        severity = min(
            (str(row.get("severity") or "WARNING") for row in rows),
            key=lambda item: _SEVERITY_ORDER.get(item, 9),
        )
        span_ids = sorted(
            {
                str(item)
                for row in rows
                for item in (row.get("relatedSpanIds") or [])
                if item
            }
        )
        tool_call_ids = sorted(
            {
                str(item)
                for row in rows
                for item in (row.get("relatedToolCallIds") or [])
                if item
            }
        )
        sufficient = any(
            str(row.get("evidenceSufficiency") or "SUFFICIENT") == "SUFFICIENT"
            for row in rows
        )
        groups.append(
            {
                "category": category,
                "label": _CATEGORY_LABELS.get(category, category),
                "count": len(rows),
                "severity": severity,
                "reason": next(
                    (str(row.get("reason")) for row in rows if row.get("reason")),
                    "",
                ),
                "evidenceSufficiency": "SUFFICIENT" if sufficient else "INSUFFICIENT",
                "caseKeys": case_keys,
                "trialIds": sorted(
                    {str(row.get("trialId")) for row in rows if row.get("trialId")}
                ),
                "relatedSpanIds": span_ids,
                "relatedToolCallIds": tool_call_ids,
                "recommendations": (
                    [_CATEGORY_ACTIONS[category]]
                    if category in _CATEGORY_ACTIONS
                    else []
                ),
            }
        )
    groups.sort(
        key=lambda item: (
            _SEVERITY_ORDER.get(item["severity"], 9),
            -item["count"],
            item["category"],
        )
    )
    return groups


def _stability(
    summary: dict[str, Any] | None,
    trial_counts: dict[str, Any],
    stability: dict[str, Any] | None,
) -> dict[str, Any]:
    record = stability if stability is not None else (summary or {}).get("stability")
    if isinstance(record, dict) and record.get("evidenceSufficient") is True:
        return {
            "evidenceSufficient": True,
            "k": record.get("k"),
            "passAtK": _number(record.get("passAtK")),
            "passHatK": _number(record.get("passHatK")),
            "validTrials": int(record.get("validTrials") or 0),
            "excludedTrials": int(record.get("excludedTrials") or 0),
            "reason": None,
        }
    if summary is None:
        reason = "运行完成后才能判断稳定性。"
    elif int(trial_counts.get("maxTrialsPerCase") or 0) <= 1:
        reason = "每个用例只运行了 1 次，没有重复执行稳定性数据。"
    else:
        reason = "有重复试验，但没有足够的任务完成类有效结果。"
    return {
        "evidenceSufficient": False,
        "k": (record or {}).get("k") if isinstance(record, dict) else None,
        "passAtK": None,
        "passHatK": None,
        "validTrials": int((record or {}).get("validTrials") or 0)
        if isinstance(record, dict)
        else 0,
        "excludedTrials": int((record or {}).get("excludedTrials") or 0)
        if isinstance(record, dict)
        else 0,
        "reason": reason,
    }


def _resources(
    run: dict[str, Any],
    summary: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    body = summary or {}
    resources = []
    for key, (title, unit) in _RESOURCE_LABELS.items():
        value = _number(run.get(key) if key == "durationSeconds" else body.get(key))
        resources.append(
            {
                "key": key,
                "title": title,
                "value": value,
                "unit": unit,
                "direction": "LOWER_IS_BETTER",
                "collected": value is not None,
            }
        )
    return resources


def _verdict(
    *,
    run: dict[str, Any],
    summary: dict[str, Any] | None,
    completeness: dict[str, Any],
    metrics: list[dict[str, Any]],
    failure_groups: list[dict[str, Any]],
    comparison: dict[str, Any] | None,
) -> dict[str, Any]:
    if summary is None:
        if run.get("status") in {"QUEUED", "RUNNING"}:
            return _verdict_value(
                "RUNNING",
                "运行中",
                "这条测评还在运行，完成后会自动生成完整诊断。",
                [],
            )
        return _verdict_value(
            "INCOMPLETE",
            "没有汇总结果",
            "当前没有可用于诊断的汇总结果。",
            list(completeness["issues"]),
        )
    if comparison is not None and isinstance(comparison.get("verdict"), dict):
        verdict = comparison["verdict"]
        return {
            "status": str(verdict.get("status") or "UNKNOWN"),
            "label": str(verdict.get("label") or "已完成对比"),
            "summary": str(verdict.get("summary") or ""),
            "reasons": list(verdict.get("reasons") or []),
        }
    valid_metrics = [
        item
        for item in metrics
        if item["scope"] == "DOMAIN" and item["status"] in {"SCORED", "PARTIAL"}
    ]
    not_applicable = [
        item
        for item in metrics
        if item["scope"] == "DOMAIN" and item["status"] == "NOT_APPLICABLE"
    ]
    if completeness["issues"] or failure_groups:
        return _verdict_value(
            "ATTENTION",
            "需要处理",
            "已发现执行失败、评分错误或需要归因的问题。",
            list(completeness["issues"]),
        )
    if not valid_metrics and not_applicable:
        titles = "、".join(item["title"] for item in not_applicable)
        return _verdict_value(
            "INSUFFICIENT_EVIDENCE",
            "质量指标不足",
            (
                f"{completeness['completedTrials']} 个用例已完成并保存 Trace，"
                f"但{titles}不适用，不能据此判断质量。"
            ),
            ["质量指标缺少标准证据或金标。"],
        )
    if not valid_metrics:
        return _verdict_value(
            "INSUFFICIENT_EVIDENCE",
            "没有有效指标",
            "执行已经结束，但没有算出可用于判断的质量指标。",
            ["检查指标配置和数据采集。"],
        )
    return _verdict_value(
        "HEALTHY",
        "执行正常",
        f"{completeness['completedTrials']} 个用例完成，{len(valid_metrics)} 项指标有有效结果。",
        [],
    )


def _findings(
    *,
    completeness: dict[str, Any],
    metrics: list[dict[str, Any]],
    failure_groups: list[dict[str, Any]],
    stability: dict[str, Any],
    comparison: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if comparison and isinstance(comparison.get("verdict"), dict):
        verdict = comparison["verdict"]
        status = str(verdict.get("status") or "")
        title = (
            "与基线相比出现回归"
            if status == "REGRESSED"
            else "与基线相比有提升也有回归"
            if status == "MIXED"
            else "本次运行不能与基线直接比较"
            if status in {"INCOMPARABLE", "INCOMPLETE"}
            else "与基线相比整体改善"
            if status == "IMPROVED"
            else "与基线相比没有明显变化"
        )
        priority = (
            "HIGH"
            if status in {"REGRESSED", "INCOMPARABLE"}
            else "MEDIUM"
            if status in {"MIXED", "INCOMPLETE"}
            else "INFO"
        )
        findings.append(
            {
                "priority": priority,
                "title": title,
                "detail": str(verdict.get("summary") or ""),
                "evidence": list(verdict.get("reasons") or []),
            }
        )
    for group in failure_groups[:3]:
        findings.append(
            {
                "priority": (
                    "HIGH"
                    if group["severity"] in {"CRITICAL", "ERROR"}
                    else "MEDIUM"
                ),
                "title": f"{group['label']}：{group['count']} 个用例",
                "detail": group["reason"] or "已保存可复核证据。",
                "evidence": group["caseKeys"][:10],
            }
        )
    error_metrics = [item for item in metrics if item["status"] == "ERROR"]
    if error_metrics:
        findings.append(
            {
                "priority": "HIGH",
                "title": f"{len(error_metrics)} 项指标存在评分或基础设施错误",
                "detail": "、".join(item["title"] for item in error_metrics),
                "evidence": [item["metricKey"] for item in error_metrics],
            }
        )
    missing_metrics = [
        item for item in metrics if item["status"] in {"DATA_MISSING", "NO_RESULT"}
    ]
    if missing_metrics:
        findings.append(
            {
                "priority": "MEDIUM",
                "title": f"{len(missing_metrics)} 项指标缺少数据",
                "detail": "、".join(item["title"] for item in missing_metrics),
                "evidence": [
                    reason for item in missing_metrics for reason in item["reasons"]
                ][:10],
            }
        )
    not_applicable = [item for item in metrics if item["status"] == "NOT_APPLICABLE"]
    if not_applicable:
        findings.append(
            {
                "priority": "MEDIUM" if len(not_applicable) == len(metrics) else "INFO",
                "title": (
                    f"{not_applicable[0]['title']}不适用"
                    if len(not_applicable) == 1
                    else f"{len(not_applicable)} 项指标不适用"
                ),
                "detail": "、".join(item["title"] for item in not_applicable),
                "evidence": [
                    reason for item in not_applicable for reason in item["reasons"]
                ][:10],
            }
        )
    if not stability["evidenceSufficient"] and stability["reason"]:
        findings.append(
            {
                "priority": "INFO",
                "title": "暂时没有稳定性结论",
                "detail": stability["reason"],
                "evidence": [],
            }
        )
    if not findings:
        findings.append(
            {
                "priority": "INFO",
                "title": "没有发现需要处理的失败",
                "detail": (
                    f"{completeness['completedTrials']} 个用例完成，"
                    f"Trace 覆盖 {completeness['withTrace']}/{completeness['withExecution']}。"
                ),
                "evidence": [],
            }
        )
    return sorted(findings, key=lambda item: _PRIORITY_ORDER.get(item["priority"], 9))


def _recommendations(
    *,
    completeness: dict[str, Any],
    metrics: list[dict[str, Any]],
    failure_groups: list[dict[str, Any]],
    stability: dict[str, Any],
    comparison: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    recommendations: list[dict[str, Any]] = []
    verdict_status = (
        str((comparison or {}).get("verdict", {}).get("status") or "")
        if comparison
        else ""
    )
    if verdict_status in {"REGRESSED", "MIXED"}:
        recommendations.append(
            {
                "priority": "HIGH",
                "action": "优先打开回归样本的两侧输出和 Trace，确认修改是否引入副作用。",
                "reason": "样本级回归优先于总体平均分变化。",
            }
        )
    if any(item["status"] == "ERROR" for item in metrics):
        recommendations.append(
            {
                "priority": "HIGH",
                "action": "先排查 Evaluator、Judge 和平台错误，再判断业务质量。",
                "reason": "评分错误不能视为 0 分，也不能进入完整质量结论。",
            }
        )
    for group in failure_groups[:2]:
        for action in group["recommendations"]:
            recommendations.append(
                {
                    "priority": (
                        "HIGH"
                        if group["severity"] in {"CRITICAL", "ERROR"}
                        else "MEDIUM"
                    ),
                    "action": action,
                    "reason": f"命中 {group['count']} 个{group['label']}样本。",
                }
            )
    not_applicable = [
        item
        for item in metrics
        if item["scope"] == "DOMAIN" and item["status"] == "NOT_APPLICABLE"
    ]
    valid = [
        item
        for item in metrics
        if item["scope"] == "DOMAIN" and item["status"] in {"SCORED", "PARTIAL"}
    ]
    if not_applicable and not valid:
        recommendations.append(
            {
                "priority": "MEDIUM",
                "action": "先补齐标准证据或金标，再判断检索与回答质量；当前只确认执行链路可用。",
                "reason": "全部质量指标均为不适用。",
            }
        )
    if (
        completeness["withExecution"]
        and completeness["withTrace"] < completeness["withExecution"]
    ):
        recommendations.append(
            {
                "priority": "MEDIUM",
                "action": "检查被测系统的 Trace 采集和响应映射，补齐后重新运行。",
                "reason": "部分已执行用例没有保存 Trace。",
            }
        )
    if not stability["evidenceSufficient"] and stability["reason"]:
        recommendations.append(
            {
                "priority": "LOW",
                "action": "需要对稳定性下结论时，为关键用例增加重复试验后再看 pass@k 和 pass^k。",
                "reason": stability["reason"],
            }
        )
    if not recommendations:
        recommendations.append(
            {
                "priority": "LOW",
                "action": "保留当前结果作为后续基线，修改被测系统后再做同配置版本对比。",
                "reason": "本次没有发现必须立即处理的失败。",
            }
        )
    deduped = []
    seen = set()
    for item in sorted(
        recommendations,
        key=lambda row: _PRIORITY_ORDER.get(row["priority"], 9),
    ):
        if item["action"] in seen:
            continue
        seen.add(item["action"])
        deduped.append(item)
    return deduped[:6]


def _limitations(
    *,
    run: dict[str, Any],
    completeness: dict[str, Any],
    metrics: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    comparison: dict[str, Any] | None,
) -> list[str]:
    limitations = [
        (
            "本次包含与基线运行的对比。"
            if comparison is not None
            else "本次是单运行诊断，不含版本对比。"
        ),
        f"结论只基于本次 {completeness['totalTrials']} 个 Trial 的已保存证据。",
    ]
    if completeness["issues"]:
        limitations.extend(completeness["issues"])
    for item in metrics:
        if item["status"] == "NOT_APPLICABLE":
            reason = item["reasons"][0] if item["reasons"] else "没有标准证据"
            limitations.append(f"{item['title']}不适用：{reason}。")
    uncollected = [item["title"] for item in resources if not item["collected"]]
    if uncollected:
        limitations.append(f"未采集到：{'、'.join(uncollected)}。")
    if comparison is not None and comparison.get("comparable") is not True:
        limitations.append("两次运行固定条件不一致，不生成提升或回归结论。")
    return list(dict.fromkeys(limitations))


def render_diagnosis_markdown(report: dict[str, Any]) -> str:
    run = report.get("run") or {}
    verdict = report.get("verdict") or {}
    completeness = report.get("completeness") or {}
    lines = [
        "# 测评诊断报告",
        "",
        f"- 运行：{_plain(run.get('displayName') or run.get('name') or run.get('id'))}",
        f"- 状态：{_plain(verdict.get('label'))}",
        f"- 结论：{_plain(verdict.get('summary'))}",
        "",
        "## 完整性",
        "",
        (
            f"- Trial：{completeness.get('completedTrials', 0)}/"
            f"{completeness.get('totalTrials', 0)} 完成"
        ),
        f"- 执行结果：{completeness.get('withExecution', 0)}",
        (
            f"- Trace：{completeness.get('withTrace', 0)}"
            f"（覆盖 {_percent(completeness.get('traceCoverage'))}）"
        ),
        f"- Span：{completeness.get('spanCount', 0)}",
        "",
        "## 指标",
        "",
        "| 指标 | 数值 | 方向 | 状态 | 基线变化 |",
        "| --- | ---: | --- | --- | --- |",
    ]
    for item in report.get("metrics") or []:
        lines.append(
            f"| {_plain(item.get('title'))} | {_value(item.get('value'), item.get('unit'))} "
            f"| {'越低越好' if item.get('direction') == 'LOWER_IS_BETTER' else '越高越好'} "
            f"| {_metric_status_label(item.get('status'))} "
            f"| {_change_label(item.get('baselineChange'))} |"
        )
    lines.extend(["", "## 失败与证据", ""])
    groups = report.get("failureGroups") or []
    if groups:
        for group in groups:
            lines.append(
                f"- **{_plain(group.get('label'))} × {group.get('count')}**："
                f"{_plain(group.get('reason') or '见原始证据')}；"
                f"用例：{', '.join(group.get('caseKeys') or []) or '未记录'}。"
            )
    else:
        lines.append("- 没有需要归因的失败。")
    stability = report.get("stability") or {}
    lines.extend(["", "## 稳定性", ""])
    if stability.get("evidenceSufficient"):
        lines.append(
            f"- pass@k={_value(stability.get('passAtK'), '')}，"
            f"pass^k={_value(stability.get('passHatK'), '')}，"
            f"有效试验 {stability.get('validTrials', 0)} 次。"
        )
    else:
        lines.append(f"- {_plain(stability.get('reason'))}")
    lines.extend(["", "## 性能与资源", ""])
    for item in report.get("resources") or []:
        lines.append(
            f"- {_plain(item.get('title'))}：{_value(item.get('value'), item.get('unit'))}"
        )
    lines.extend(["", "## 建议", ""])
    for item in report.get("recommendations") or []:
        lines.append(
            f"- [{item.get('priority')}] {_plain(item.get('action'))} "
            f"（{_plain(item.get('reason'))}）"
        )
    lines.extend(["", "## 限制", ""])
    for item in report.get("limitations") or []:
        lines.append(f"- {_plain(item)}")
    return "\n".join(lines).rstrip() + "\n"


def _verdict_value(
    status: str,
    label: str,
    summary: str,
    reasons: list[str],
) -> dict[str, Any]:
    return {"status": status, "label": label, "summary": summary, "reasons": reasons}


def _priority_index(value: str) -> int:
    return _PRIORITY_ORDER.get(value, 9)


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _metric_status_label(value: Any) -> str:
    return {
        "SCORED": "有效",
        "PARTIAL": "部分有效",
        "NOT_APPLICABLE": "不适用",
        "DATA_MISSING": "缺少数据",
        "ERROR": "出错",
        "NO_RESULT": "没有结果",
    }.get(str(value or ""), str(value or "未记录"))


def _change_label(value: Any) -> str:
    return {
        "IMPROVED": "改善",
        "REGRESSED": "回归",
        "UNCHANGED": "不变",
        "MISSING": "缺数据",
        "NOT_COMPARABLE": "不可比",
    }.get(str(value or ""), "—")


def _value(value: Any, unit: Any) -> str:
    number = _number(value)
    if number is None:
        return "未采集"
    unit_text = str(unit or "")
    if unit_text == "ms":
        return f"{number:.0f} ms"
    if unit_text in {"Token", "次", "步"}:
        return f"{number:.0f} {unit_text}"
    if unit_text == "秒":
        return f"{number:.1f} 秒"
    return f"{number:.3f}"


def _percent(value: Any) -> str:
    number = _number(value)
    return "—" if number is None else f"{number * 100:.1f}%"


def _plain(value: Any) -> str:
    return " ".join(str(value or "").split()).replace("|", "/") or "—"


def _reason_text(value: str) -> str:
    compact = " ".join(value.split())
    patterns = (
        ("no relevant evidence labels", "用例没有标准检索证据（金标）"),
        ("no expected evidence", "用例没有标准证据"),
        ("expected context is missing", "用例没有提供预期上下文"),
        ("no expected answer", "用例没有标准答案"),
        ("no tool calls were made", "没有发生工具调用"),
        ("tool call collection is unavailable", "未采集到工具调用"),
        ("failed json schema validation", "输出不符合 JSON 结构"),
    )
    folded = compact.casefold()
    for marker, translated in patterns:
        if marker in folded:
            return translated
    return compact
