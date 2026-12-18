from __future__ import annotations

from typing import Any

_TITLES = {
    "recall_at_k": "召回率",
    "precision_at_k": "精确率",
    "mrr": "首位命中",
    "ndcg_at_k": "排序质量",
    "citation_accuracy": "引用准确率",
    "refusal_accuracy": "拒答准确率",
    "ragas_context_precision": "上下文精确率",
    "ragas_context_recall": "上下文召回率",
    "ragas_faithfulness": "忠实度",
    "ragas_answer_correctness": "答案正确性",
    "ragas_answer_relevancy": "答案相关性",
    "task_completion": "任务完成",
    "environment_state": "环境终态",
    "tool_selection": "工具选择",
    "tool_argument_correctness": "工具参数",
    "critical_rule_compliance": "关键规则",
    "mandatory_goal_coverage": "必要目标",
    "forbidden_action": "禁止动作",
    "tool_execution_success_rate": "工具成功率",
    "invalid_tool_call_rate": "无效调用率",
    "redundant_tool_call_count": "重复调用",
    "recovery_success_rate": "恢复成功率",
    "step_count": "步骤数",
    "step_efficiency": "步骤效率",
    "deepeval_task_completion": "任务完成（DeepEval）",
    "deepeval_tool_correctness": "工具正确性（DeepEval）",
    "deepeval_argument_correctness": "参数正确性（DeepEval）",
    "deepeval_step_efficiency": "步骤效率（DeepEval）",
    "deepeval_g_eval": "标准评分（DeepEval）",
    "rubric_judge": "提示词评分",
    "exact_match": "精确匹配",
    "json_schema": "JSON 结构",
    "tool_call_count": "工具调用数",
    "token_usage": "Token 用量",
    "latency_ms": "延迟",
    "executionSuccessRate": "执行成功率",
    "evaluationCoverage": "评测覆盖率",
    "infrastructureErrorRate": "基础设施错误率",
    "judgeErrorRate": "评分错误率",
    "averageTargetLatencyMs": "平均目标延迟",
    "p95TargetLatencyMs": "P95 目标延迟",
    "totalInputTokens": "输入 Token",
    "totalOutputTokens": "输出 Token",
}

_LOWER_IS_BETTER = {
    "invalid_tool_call_rate",
    "redundant_tool_call_count",
    "step_count",
    "tool_call_count",
    "token_usage",
    "latency_ms",
    "infrastructureErrorRate",
    "judgeErrorRate",
    "averageTargetLatencyMs",
    "p95TargetLatencyMs",
    "totalInputTokens",
    "totalOutputTokens",
}

_UNITS = {
    "step_count": "步",
    "redundant_tool_call_count": "次",
    "tool_call_count": "次",
    "token_usage": "Token",
    "latency_ms": "ms",
    "averageTargetLatencyMs": "ms",
    "p95TargetLatencyMs": "ms",
    "totalInputTokens": "Token",
    "totalOutputTokens": "Token",
}

_EFFICIENCY = {
    "redundant_tool_call_count",
    "step_count",
    "step_efficiency",
    "tool_call_count",
    "token_usage",
    "latency_ms",
    "averageTargetLatencyMs",
    "p95TargetLatencyMs",
    "totalInputTokens",
    "totalOutputTokens",
}

_RELIABILITY = {
    "executionSuccessRate",
    "evaluationCoverage",
    "infrastructureErrorRate",
    "judgeErrorRate",
    "tool_execution_success_rate",
    "recovery_success_rate",
}

_CRITICAL = {
    "task_completion",
    "environment_state",
    "critical_rule_compliance",
    "forbidden_action",
}

_ORDER = {key: index for index, key in enumerate(_TITLES)}


def metric_semantics(metric_key: str) -> dict[str, Any]:
    key = str(metric_key or "")
    category = (
        "EFFICIENCY"
        if key in _EFFICIENCY
        else "RELIABILITY"
        if key in _RELIABILITY
        else "QUALITY"
    )
    return {
        "metricKey": key,
        "title": _TITLES.get(key, key or "未命名指标"),
        "unit": _UNITS.get(key, ""),
        "higherIsBetter": key not in _LOWER_IS_BETTER,
        "direction": "LOWER_IS_BETTER" if key in _LOWER_IS_BETTER else "HIGHER_IS_BETTER",
        "category": category,
        "critical": key in _CRITICAL,
        "order": _ORDER.get(key, len(_ORDER)),
    }
