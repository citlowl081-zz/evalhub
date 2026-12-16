from __future__ import annotations

import json
import re
from typing import Any

from jsonschema import Draft202012Validator, ValidationError

from evalhub.domain.models import (
    CaseType,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    ExecutionStatus,
    TestCase,
)
from evalhub.evaluators.base import boolean_score, data_missing, non_applicable, numeric_score
from evalhub.evaluators.case_expectation import resolve_case_expected
from evalhub.protocols.core import EvaluationRuntime


class ExactMatchEvaluator:
    name = "exact_match"

    def __init__(self, threshold: float | None = None):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return True

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        expected = _expected_answer(case)
        if expected is None:
            return non_applicable(self.name, "no expected answer")
        actual = (execution.output or {}).get("answer")
        if actual is None:
            return data_missing(self.name, "target output.answer was not collected")
        value = _normalize(str(actual)) == _normalize(expected)
        return boolean_score(metric_key=self.name, value=value, evidence={"actual": actual})


class JSONSchemaEvaluator:
    name = "json_schema"

    def __init__(self, schema: dict[str, Any], threshold: float | None = None):
        self.schema = schema
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            config={"schema": schema, "threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return True

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        if resolve_case_expected(case.evaluation_context.expected).source == "business":
            return non_applicable(self.name, "海关报告是正文，不按 JSON 对象打分")
        raw = (execution.output or {}).get("answer")
        if raw is None:
            return data_missing(self.name, "target output.answer was not collected")
        try:
            payload = json.loads(raw) if isinstance(raw, str) else raw
            Draft202012Validator(self.schema).validate(payload)
        except (json.JSONDecodeError, ValidationError) as exc:
            return boolean_score(
                metric_key=self.name,
                value=False,
                reason=f"output failed JSON Schema validation: {exc}",
            )
        return boolean_score(metric_key=self.name, value=True)


class LatencyEvaluator:
    name = "latency"

    def __init__(self, budget_ms: int, threshold: float | None = None):
        self.budget_ms = budget_ms
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            config={"budget_ms": budget_ms, "threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return True

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        latency = execution.usage.latency_ms
        if latency is None:
            return data_missing(self.name, "latency was not collected")
        return numeric_score(
            metric_key=self.name,
            value=float(latency),
            threshold=self.budget_ms if self.threshold is None else self.threshold,
            higher_is_better=False,
            normalized=min(1.0, self.budget_ms / latency) if latency else 1.0,
            evidence={"budgetMs": self.budget_ms, "latencyMs": latency},
        )


class TokenUsageEvaluator:
    name = "token_usage"

    def __init__(self, max_tokens: int, threshold: float | None = None):
        self.max_tokens = max_tokens
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            config={"max_tokens": max_tokens, "threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return True

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        usage = execution.observed_usage
        if usage.input_tokens is None or usage.output_tokens is None:
            return data_missing(self.name, "token usage was not collected")
        total = usage.input_tokens + usage.output_tokens
        return numeric_score(
            metric_key=self.name,
            value=float(total),
            threshold=self.max_tokens if self.threshold is None else self.threshold,
            higher_is_better=False,
            normalized=min(1.0, self.max_tokens / total) if total else 1.0,
            evidence={"maxTokens": self.max_tokens},
        )


class ToolCallCountEvaluator:
    name = "tool_call_count"

    def __init__(self, max_calls: int, threshold: float | None = None):
        self.max_calls = max_calls
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.AGENT},
            config={"max_calls": max_calls, "threshold": threshold},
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
        count = execution.tool_call_count
        if count is None:
            return data_missing(self.name, "tool calls were not collected")
        return numeric_score(
            metric_key=self.name,
            value=float(count),
            threshold=self.max_calls if self.threshold is None else self.threshold,
            higher_is_better=False,
            normalized=min(1.0, self.max_calls / count) if count else 1.0,
            evidence={"maxCalls": self.max_calls},
        )


class ExecutionSuccessEvaluator:
    name = "execution_success"

    def __init__(self):
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            config={},
        )

    def applies_to(self, case: TestCase) -> bool:
        return True

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del case, runtime
        success = execution.status in {ExecutionStatus.SUCCEEDED, ExecutionStatus.PARTIAL}
        return boolean_score(
            metric_key=self.name,
            value=success,
            reason=f"execution status is {execution.status}",
        )


def _expected_answer(case: TestCase) -> str | None:
    expected = case.evaluation_context.expected
    answer = getattr(expected, "answer", None)
    if isinstance(expected, dict):
        answer = expected.get("answer")
    return None if answer is None else str(answer)


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()
