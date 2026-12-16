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
from evalhub.evaluators.case_expectation import BUSINESS_CHECK_REASON, resolve_case_expected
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
        if source == "business" and not expected.completion_checks:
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
            try:
                actual = read_path(execution.environment_snapshot.state, check.path)
                ok = actual == check.equals
            except KeyError:
                actual = "<missing>"
                ok = False
            passed += int(ok)
            details.append(
                {"path": check.path, "expected": check.equals, "actual": actual, "passed": ok}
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
        called = {call.tool_name for call in execution.tool_calls}
        matched_required = sum(bool(called.intersection(group)) for group in groups)
        allowed = {tool for group in groups for tool in group}
        unexpected = sorted(called - allowed)
        tp = matched_required
        fn = len(groups) - matched_required
        fp = len(unexpected)
        denominator = 2 * tp + fp + fn
        f1 = 0.0 if denominator == 0 else (2 * tp) / denominator
        return numeric_score(
            metric_key=self.name,
            value=f1,
            threshold=self.threshold,
            evidence={
                "requiredGroups": groups,
                "calledTools": sorted(called),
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
        del case, runtime
        if not execution.agent_steps:
            return data_missing(self.name, "agent step evidence was not collected")
        count = len(execution.agent_steps)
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
