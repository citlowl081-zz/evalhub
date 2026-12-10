from __future__ import annotations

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
        expected = case.evaluation_context.expected
        if not isinstance(expected, AgentExpected):
            return data_missing(self.name, "agent expected context is missing")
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
        communication = {
            text: text in answer for text in expected.required_information
        }
        completed = all(item["passed"] for item in checks if item["mandatory"]) and all(
            communication.values()
        )
        return boolean_score(
            metric_key=self.name,
            value=completed,
            reason=(
                "business outcome checks passed"
                if completed
                else "business outcome checks failed"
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
        expected = case.evaluation_context.expected
        if not isinstance(expected, AgentExpected):
            return data_missing(self.name, "agent expected context is missing")
        if not expected.completion_checks:
            return non_applicable(self.name, "no environment assertions declared")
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
        expected = case.evaluation_context.expected
        if not isinstance(expected, AgentExpected):
            return data_missing(self.name, "agent expected context is missing")
        groups = expected.tool_expectation.allowed_tool_groups
        if not groups:
            return non_applicable(self.name, "no required tool groups declared")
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
        expected = case.evaluation_context.expected
        if not isinstance(expected, AgentExpected):
            return data_missing(self.name, "agent expected context is missing")
        requirements = expected.tool_expectation.required_arguments
        expected_values = expected.tool_expectation.expected_arguments
        if not requirements and not expected_values:
            return non_applicable(self.name, "no tool arguments declared")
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
                    and (
                        arg not in expected_args
                        or call.arguments.get(arg) == expected_args[arg]
                    )
                    for arg in argument_names
                ),
            )
            for arg in argument_names:
                total += 1
                ok = (
                    best_call.arguments.get(arg) is not None
                    and (
                        arg not in expected_args
                        or best_call.arguments.get(arg) == expected_args[arg]
                    )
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
        expected = case.evaluation_context.expected
        if not isinstance(expected, AgentExpected):
            return data_missing(self.name, "agent expected context is missing")
        forbidden = set(expected.tool_expectation.forbidden_tools)
        if not forbidden:
            return non_applicable(self.name, "no forbidden tools declared")
        violations = sorted(
            {call.tool_name for call in execution.tool_calls if call.tool_name in forbidden}
        )
        return boolean_score(
            metric_key=self.name,
            value=not violations,
            reason="critical rules passed" if not violations else "forbidden tool called",
            evidence={"violations": violations},
        )
