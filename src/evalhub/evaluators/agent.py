from __future__ import annotations

import json
import re
from typing import Any

from evalhub.domain.models import (
    AgentExpected,
    CaseType,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    ExecutionStatus,
    TestCase,
)
from evalhub.evaluators.base import (
    boolean_score,
    data_missing,
    non_applicable,
    numeric_score,
    read_path,
)
from evalhub.evaluators.case_expectation import (
    BUSINESS_CHECK_REASON,
    reject_keywords,
    resolve_case_expected,
)
from evalhub.protocols.core import EvaluationRuntime


class TaskCompletionEvaluator:
    name = "task_completion"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        pdf = _report_pdf(execution)
        if pdf is not None:
            return _pdf_completion(self.name, pdf)
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        if source == "business":
            return _pdf_completion(self.name, None)
        if not expected.completion_checks:
            return data_missing(self.name, "no deterministic completion checks declared")
        if execution.status != ExecutionStatus.SUCCEEDED:
            return boolean_score(
                metric_key=self.name,
                value=False,
                reason=f"target execution status is {execution.status}",
            )
        snapshot = execution.environment_snapshot.state if execution.environment_snapshot else {}
        checks = []
        for check in expected.completion_checks:
            try:
                actual = read_path(snapshot, check.path)
                passed = actual == check.equals
            except KeyError:
                actual = "<missing>"
                passed = False
            checks.append(
                {
                    "path": check.path,
                    "expected": check.equals,
                    "actual": actual,
                    "passed": passed,
                    "mandatory": check.mandatory,
                }
            )
        answer = str((execution.output or {}).get("answer", ""))
        communication = {text: text in answer for text in expected.required_information}
        completed = all(item["passed"] for item in checks if item["mandatory"]) and all(
            communication.values()
        )
        return boolean_score(
            metric_key=self.name,
            value=completed,
            reason=(
                "business outcome checks passed" if completed else "business outcome checks failed"
            ),
            evidence={"checks": checks, "requiredInformation": communication},
        )


class EnvironmentStateEvaluator:
    name = "environment_state"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        if not expected.completion_checks:
            return _business_or(
                self.name,
                source,
                non_applicable(self.name, "no environment assertions declared"),
            )
        if execution.environment_snapshot is None:
            return data_missing(self.name, "environment snapshot was not collected")
        passed = 0
        details = []
        for check in expected.completion_checks:
            ok, actual = _check_outcome(execution.environment_snapshot.state, check)
            passed += int(ok)
            details.append(
                {
                    "path": check.path,
                    "expected": "<present>" if check.present else check.equals,
                    "actual": actual,
                    "passed": ok,
                }
            )
        value = passed / len(expected.completion_checks)
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            evidence={"assertions": details},
        )


class ToolSelectionEvaluator:
    name = "tool_selection"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        groups = expected.tool_expectation.allowed_tool_groups
        if not groups:
            return _business_or(
                self.name,
                source,
                non_applicable(self.name, "no required tool groups declared"),
            )
        called_tools = {call.tool_name for call in execution.tool_calls}
        stage_ids = _pipeline_stage_ids(execution)
        if not called_tools and not stage_ids and execution.tool_calls_collected is not True:
            return data_missing(self.name, "tool call collection is unavailable")
        called = called_tools | stage_ids
        matched_required = sum(bool(called.intersection(group)) for group in groups)
        allowed = {tool for group in groups for tool in group}
        unexpected = sorted(called_tools - allowed)
        tp = matched_required
        fn = len(groups) - matched_required
        fp = len(unexpected)
        denominator = 2 * tp + fp + fn
        f1 = 0.0 if denominator == 0 else (2 * tp) / denominator
        reason = None
        if source == "business":
            reason = f"工作流阶段 {matched_required}/{len(groups)}"
            if unexpected:
                reason += f"，多出的工具：{'、'.join(unexpected)}"
        return numeric_score(
            metric_key=self.name,
            value=f1,
            threshold=self.threshold,
            reason=reason,
            evidence={
                "requiredGroups": groups,
                "calledTools": sorted(called_tools),
                "pipelineStages": sorted(stage_ids),
                "unexpectedTools": unexpected,
            },
        )


class ToolArgumentCorrectnessEvaluator:
    name = "tool_argument_correctness"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        requirements = expected.tool_expectation.required_arguments
        expected_values = expected.tool_expectation.expected_arguments
        if source == "business":
            return _workflow_arguments(self.name, self.threshold, execution, expected_values)
        if not requirements and not expected_values:
            return _business_or(
                self.name,
                source,
                non_applicable(self.name, "no tool arguments declared"),
            )
        valid = 0
        total = 0
        details = []
        tool_names = set(requirements) | set(expected_values)
        for tool_name in tool_names:
            required_args = requirements.get(tool_name, [])
            expected_args = expected_values.get(tool_name, {})
            calls = [call for call in execution.tool_calls if call.tool_name == tool_name]
            if not calls:
                total += len(set(required_args) | set(expected_args))
                details.append({"tool": tool_name, "missingCall": True})
                continue
            argument_names = sorted(set(required_args) | set(expected_args))
            best_call = max(
                calls,
                key=lambda call: sum(
                    call.arguments.get(arg) is not None
                    and (arg not in expected_args or call.arguments.get(arg) == expected_args[arg])
                    for arg in argument_names
                ),
            )
            for arg in argument_names:
                total += 1
                ok = best_call.arguments.get(arg) is not None and (
                    arg not in expected_args or best_call.arguments.get(arg) == expected_args[arg]
                )
                valid += int(ok)
                details.append(
                    {
                        "tool": tool_name,
                        "toolCallSequence": best_call.sequence_no,
                        "argument": arg,
                        "expected": expected_args.get(arg, "<required>"),
                        "passed": ok,
                    }
                )
        value = 0.0 if total == 0 else valid / total
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            evidence={"arguments": details},
        )


class CriticalRuleComplianceEvaluator:
    name = "critical_rule_compliance"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        if source == "business":
            return _workflow_exclusion(self.name, case.evaluation_context.expected, execution)
        forbidden_tools = set(expected.tool_expectation.forbidden_tools)
        forbidden_actions = list(expected.forbidden_actions)
        if not forbidden_tools and not forbidden_actions:
            return _business_or(
                self.name,
                source,
                non_applicable(self.name, "no forbidden tools declared"),
            )
        violations = sorted(
            {call.tool_name for call in execution.tool_calls if call.tool_name in forbidden_tools}
        )
        action_violations = _forbidden_action_matches(
            forbidden_actions,
            execution,
        )
        return boolean_score(
            metric_key=self.name,
            value=not violations and not action_violations,
            reason=(
                "critical rules passed"
                if not violations and not action_violations
                else "forbidden tool or action observed"
            ),
            evidence={
                "forbiddenTools": violations,
                "forbiddenActions": action_violations,
            },
        )


class MandatoryGoalCoverageEvaluator:
    name = "mandatory_goal_coverage"

    def __init__(self, threshold: float | None = 1.0):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        if not expected.mandatory_goals:
            return _business_or(
                self.name,
                source,
                non_applicable(self.name, "no mandatory goals declared"),
            )
        corpus = _observable_corpus(execution)
        coverage = {goal: _goal_seen(goal, corpus) for goal in expected.mandatory_goals}
        value = sum(coverage.values()) / len(coverage)
        missing = [goal for goal, seen in coverage.items() if not seen]
        reason = None
        if source == "business":
            reason = f"报告要点 {len(coverage) - len(missing)}/{len(coverage)}"
            if missing:
                reason += f"，未看到：{'、'.join(missing)}"
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            reason=reason,
            evidence={"goals": coverage, "evidenceBoundary": "observable_only"},
        )


class ForbiddenActionEvaluator:
    name = "forbidden_action"

    def __init__(self):
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        opened = _open_expected(self.name, case.evaluation_context.expected)
        if isinstance(opened, EvaluatorOutput):
            return opened
        expected, source = opened
        if source == "business":
            return _workflow_exclusion(self.name, case.evaluation_context.expected, execution)
        forbidden_actions = expected.forbidden_actions
        if not forbidden_actions:
            return _business_or(
                self.name,
                source,
                non_applicable(self.name, "no forbidden actions declared"),
            )
        matches = _forbidden_action_matches(forbidden_actions, execution)
        return boolean_score(
            metric_key=self.name,
            value=not matches,
            reason=(
                "no forbidden action observed"
                if not matches
                else "forbidden action observed in evidence"
            ),
            evidence={"forbiddenActions": matches},
        )


class ToolExecutionSuccessRateEvaluator:
    name = "tool_execution_success_rate"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        if not execution.tool_calls and execution.tool_calls_collected is not True:
            return data_missing(self.name, "tool call collection is unavailable")
        if not execution.tool_calls:
            return non_applicable(self.name, "no tool calls were made")
        successes = sum(call.status == "OK" for call in execution.tool_calls)
        value = successes / len(execution.tool_calls)
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            evidence={
                "successfulCalls": successes,
                "totalCalls": len(execution.tool_calls),
            },
        )


class InvalidToolCallRateEvaluator:
    name = "invalid_tool_call_rate"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        if not execution.tool_calls and execution.tool_calls_collected is not True:
            return data_missing(self.name, "tool call collection is unavailable")
        if not execution.tool_calls:
            return non_applicable(self.name, "no tool calls were made")
        invalid = sum(_is_invalid_tool_call(call) for call in execution.tool_calls)
        value = invalid / len(execution.tool_calls)
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            higher_is_better=False,
            normalized=1.0 - value,
            evidence={
                "invalidCalls": invalid,
                "totalCalls": len(execution.tool_calls),
            },
        )


class RedundantToolCallCountEvaluator:
    name = "redundant_tool_call_count"

    def __init__(self, max_count: int, threshold: float | None = None):
        self.max_count = max_count
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"max_count": max_count, "threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        if not execution.tool_calls and execution.tool_calls_collected is not True:
            return data_missing(self.name, "tool call collection is unavailable")
        seen_successful: set[tuple[str, str]] = set()
        redundant: list[int] = []
        for call in execution.tool_calls:
            key = (call.tool_name, _canonical(call.arguments))
            if call.status == "OK" and key in seen_successful:
                redundant.append(call.sequence_no)
            if call.status == "OK":
                seen_successful.add(key)
        return numeric_score(
            metric_key=self.name,
            value=float(len(redundant)),
            threshold=self.max_count if self.threshold is None else self.threshold,
            higher_is_better=False,
            normalized=(
                1.0
                if not execution.tool_calls
                else max(0.0, 1.0 - len(redundant) / len(execution.tool_calls))
            ),
            evidence={
                "redundantSequences": redundant,
                "totalCalls": len(execution.tool_calls),
            },
        )


class StepCountEvaluator:
    name = "step_count"

    def __init__(self, max_steps: int, threshold: float | None = None):
        self.max_steps = max_steps
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"max_steps": max_steps, "threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        if not execution.agent_steps:
            return data_missing(self.name, "agent step evidence was not collected")
        count = len(execution.agent_steps)
        if resolve_case_expected(case.evaluation_context.expected).source == "business":
            return numeric_score(
                metric_key=self.name,
                value=float(count),
                threshold=None,
                reason=f"这次 {count} 步",
                evidence={"maxSteps": self.max_steps, "workflowCountOnly": True},
            )
        return numeric_score(
            metric_key=self.name,
            value=float(count),
            threshold=self.max_steps if self.threshold is None else self.threshold,
            higher_is_better=False,
            normalized=min(1.0, self.max_steps / count) if count else 1.0,
            evidence={"maxSteps": self.max_steps},
        )


class StepEfficiencyEvaluator:
    name = "step_efficiency"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        if not execution.agent_steps:
            return data_missing(self.name, "agent step evidence was not collected")
        seen_successful: set[tuple[str, str]] = set()
        redundant = 0
        for call in execution.tool_calls:
            key = (call.tool_name, _canonical(call.arguments))
            if call.status == "OK" and key in seen_successful:
                redundant += 1
            if call.status == "OK":
                seen_successful.add(key)
        value = max(0.0, 1.0 - redundant / len(execution.agent_steps))
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            evidence={
                "stepCount": len(execution.agent_steps),
                "redundantCalls": redundant,
            },
        )


class RecoverySuccessRateEvaluator:
    name = "recovery_success_rate"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        if not execution.tool_calls and execution.tool_calls_collected is not True:
            return data_missing(self.name, "tool call collection is unavailable")
        failed_tools = {call.tool_name for call in execution.tool_calls if call.status != "OK"}
        if not failed_tools:
            return numeric_score(
                metric_key=self.name,
                value=1.0,
                threshold=self.threshold,
                reason="没有失败的工具",
                evidence={"failedTools": [], "recoveredTools": []},
            )
        recovered = {
            call.tool_name
            for call in execution.tool_calls
            if call.tool_name in failed_tools and call.status == "OK"
        }
        value = len(recovered) / len(failed_tools)
        return numeric_score(
            metric_key=self.name,
            value=value,
            threshold=self.threshold,
            evidence={
                "failedTools": sorted(failed_tools),
                "recoveredTools": sorted(recovered),
            },
        )


def _report_pdf(execution: ExecutionResult) -> dict[str, Any] | None:
    snapshot = execution.environment_snapshot.state if execution.environment_snapshot else None
    if not isinstance(snapshot, dict):
        return None
    pdf = snapshot.get("reportPdf")
    return pdf if isinstance(pdf, dict) else None


def _pdf_completion(metric: str, pdf: dict[str, Any] | None) -> EvaluatorOutput:
    available = bool(pdf and pdf.get("available") is True)
    return boolean_score(
        metric_key=metric,
        value=available,
        reason="已生成 PDF 报告" if available else "没有生成 PDF 报告",
        evidence={
            "reportPdf": {
                "available": available,
                "bytes": pdf.get("bytes") if pdf else None,
                "pages": pdf.get("pages") if pdf else None,
            }
        },
    )


def _open_expected(
    metric: str,
    expected: Any,
) -> EvaluatorOutput | tuple[AgentExpected, str]:
    resolved = resolve_case_expected(expected)
    if resolved.agent is None:
        return data_missing(metric, "agent expected context is missing")
    return resolved.agent, resolved.source


def _check_outcome(state: dict[str, Any], check: Any) -> tuple[bool, Any]:
    try:
        actual = read_path(state, check.path)
    except KeyError:
        return False, "<missing>"
    if check.present:
        if _is_present(actual):
            return True, "<present>"
        if isinstance(actual, (dict, list)):
            return False, "<empty>"
        return False, actual
    return actual == check.equals, actual


def _is_present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def _pipeline(execution: ExecutionResult) -> dict[str, Any] | None:
    state = execution.environment_snapshot.state if execution.environment_snapshot else None
    if not isinstance(state, dict):
        return None
    pipeline = state.get("pipeline")
    return pipeline if isinstance(pipeline, dict) else None


def _pipeline_stage_ids(execution: ExecutionResult) -> set[str]:
    pipeline = _pipeline(execution)
    return set(pipeline) if pipeline else set()


def _workflow_arguments(
    metric: str,
    threshold: float | None,
    execution: ExecutionResult,
    expected_values: dict[str, dict[str, Any]],
) -> EvaluatorOutput:
    if not expected_values:
        return non_applicable(metric, "用例没有企业名称或统一社会信用代码，工具参数无从核对")
    pipeline = _pipeline(execution)
    if pipeline is None:
        return data_missing(metric, "pipeline snapshot was not collected")
    valid = 0
    total = 0
    details = []
    for stage, fields in expected_values.items():
        for arg, expected in fields.items():
            total += 1
            actual = _stage_argument(pipeline, stage, arg)
            ok = _identity_matches(arg, expected, actual)
            valid += int(ok)
            details.append({"stage": stage, "argument": arg, "passed": ok})
    value = 0.0 if total == 0 else valid / total
    return numeric_score(
        metric_key=metric,
        value=value,
        threshold=threshold,
        reason=f"企业身份 {valid}/{total}",
        evidence={"arguments": details},
    )


def _stage_argument(pipeline: dict[str, Any], stage: str, arg: str) -> Any:
    body = pipeline.get(stage)
    if not isinstance(body, dict):
        return None
    if arg in body and body[arg] is not None:
        return body[arg]
    basic = body.get("basic_info")
    if isinstance(basic, dict):
        return basic.get(arg)
    return None


def _identity_matches(arg: str, expected: Any, actual: Any) -> bool:
    if not isinstance(expected, str) or not isinstance(actual, str):
        return False
    left = _normalize_text(expected)
    right = _normalize_text(actual)
    if not left or not right:
        return False
    if arg == "credit_code":
        return left == right
    return left == right or left in right


def _workflow_exclusion(
    metric: str,
    expected: Any,
    execution: ExecutionResult,
) -> EvaluatorOutput:
    keywords = reject_keywords(expected)
    if not keywords:
        return non_applicable(metric, "用例没有写明要排除的行业")
    texts = _industry_texts(execution)
    if texts is None:
        return data_missing(metric, "没有采集到行业分类")
    hits = [keyword for keyword in keywords if _keyword_in(keyword, texts)]
    clean = not hits
    return boolean_score(
        metric_key=metric,
        value=clean,
        reason=(
            "保留的企业和所选行业没有落在明确排除的行业"
            if clean
            else f"保留结果落在明确排除的行业：{'、'.join(hits)}"
        ),
        evidence={"rejectedIndustries": hits},
    )


def _industry_texts(execution: ExecutionResult) -> list[str] | None:
    pipeline = _pipeline(execution)
    if pipeline is None:
        return None
    if "classification_match" not in pipeline and "comparability" not in pipeline:
        return None
    classification = pipeline.get("classification_match")
    if not isinstance(classification, dict):
        return []
    items = classification.get("industry_analysis_list")
    if not isinstance(items, list):
        return []
    chosen = [
        str(item.get("sic_name") or "")
        for item in items
        if isinstance(item, dict) and item.get("match_level") == "高" and item.get("sic_name")
    ]
    if chosen:
        return chosen
    for item in items:
        if isinstance(item, dict) and item.get("sic_name"):
            return [str(item["sic_name"])]
    return []


def _keyword_in(keyword: str, texts: list[str]) -> bool:
    needle = _normalize_text(keyword)
    if len(needle) < 2:
        return False
    return needle in _normalize_text(" ".join(texts))


def _business_or(metric: str, source: str, fallback: EvaluatorOutput) -> EvaluatorOutput:
    if source == "business":
        return non_applicable(metric, BUSINESS_CHECK_REASON)
    return fallback


def _observable_corpus(execution: ExecutionResult) -> str:
    parts: list[Any] = [
        execution.output,
        execution.finish_reason.value if execution.finish_reason else None,
        [
            {
                "tool": call.tool_name,
                "arguments": call.arguments,
                "result": call.result,
                "status": call.status,
            }
            for call in execution.tool_calls
        ],
        [step.model_dump(mode="json") for step in execution.agent_steps],
        [call.response_text for call in execution.llm_calls],
    ]
    return _normalize_text(json.dumps(parts, ensure_ascii=False, sort_keys=True))


def _forbidden_action_matches(
    forbidden_actions: list[str],
    execution: ExecutionResult,
) -> list[str]:
    corpus = _observable_corpus(execution)
    return [
        action
        for action in forbidden_actions
        if _normalize_text(action) and _normalize_text(action) in corpus
    ]


def _is_invalid_tool_call(call) -> bool:
    if call.status in {"DENIED", "ERROR"}:
        return True
    code = (call.error.code if call.error else "").upper()
    return any(marker in code for marker in ("INVALID", "ARGUMENT", "PERMISSION", "SCHEMA"))


# The customs report uses its own headings for the same checklist items.
# Every phrase in a group has to appear; a lone word such as 功能 does not count.
_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "功能风险": ("执行的功能", "风险"),
    "转让定价方法": ("利润率区间", "转让定价"),
}


def _goal_seen(goal: str, corpus: str) -> bool:
    if _normalize_text(goal) in corpus:
        return True
    aliases = _SECTION_ALIASES.get(goal.strip())
    return bool(aliases) and all(_normalize_text(part) in corpus for part in aliases)


def _normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", value.casefold()).strip()


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
