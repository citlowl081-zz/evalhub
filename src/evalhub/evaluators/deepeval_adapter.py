from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from importlib.metadata import version
from typing import Any

from jsonschema import ValidationError

from evalhub.domain.models import (
    AgentExpected,
    CaseType,
    ErrorClass,
    ErrorInfo,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    JudgeRequest,
    JudgeResponse,
    MetricStatus,
    Score,
    ScoreValue,
    TestCase,
    Usage,
)
from evalhub.evaluators.base import (
    data_missing,
    evaluator_error,
    non_applicable,
    numeric_score,
)
from evalhub.evaluators.case_expectation import WORKFLOW_DEEPEVAL_REASON, resolve_case_expected
from evalhub.protocols.core import EvaluationRuntime


class DeepEvalEvaluatorAdapter:
    def __init__(
        self,
        *,
        evaluator_version_id: str,
        metric_key: str,
        threshold: float | None = None,
        judge_model: str | None = None,
        criteria: str | None = None,
        evaluation_steps: list[str] | None = None,
        metric_factory: Callable[[Any, Any, TestCase, ExecutionResult], Any] | None = None,
    ) -> None:
        self.name = metric_key
        self.threshold = threshold
        self.judge_model = judge_model or "evalhub-judge"
        self.criteria = criteria
        self.evaluation_steps = evaluation_steps
        self.metric_factory = metric_factory
        self.version = EvaluatorVersion(
            id=evaluator_version_id,
            name=metric_key,
            applies_to={CaseType.AGENT},
            required_fields={
                "execution.output.answer",
                "execution.agentSteps",
                "case.evaluationContext.expected",
            },
            config={
                "implementation": "deepeval",
                "implementationVersion": "evalhub-deepeval-v1",
                "thirdPartyPackage": "deepeval",
                "thirdPartyVersion": "4.3.7",
                "threshold": threshold,
                "scoreRange": [0.0, 1.0],
                "aggregation": "mean_by_metric_key",
            },
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.AGENT

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        started = time.monotonic()
        try:
            modules = _import_deepeval()
        except ImportError as exc:
            return evaluator_error(
                self.name,
                "DEEPEVAL_DEPENDENCY_MISSING",
                f"install the deepeval dependency group: {type(exc).__name__}",
            )
        dependency_check = self._applicability(case, execution)
        if dependency_check is not None:
            return dependency_check
        bridge: DeepEvalJudgeBridge | None = None
        try:
            test_case = _build_llm_test_case(
                modules["LLMTestCase"],
                modules["ToolCall"],
                case,
                execution,
            )
            if self.metric_factory is not None:
                metric = self.metric_factory(modules, runtime, case, execution)
            else:
                bridge = (
                    None
                    if self.name == "deepeval_tool_correctness"
                    else _build_judge_bridge(modules, runtime, self.judge_model)
                )
                metric = self._build_metric(modules, runtime, bridge, case)
            score = await metric.a_measure(test_case, _show_indicator=False)
            if score is None:
                return data_missing(self.name, "DeepEval metric returned no score")
            numeric = float(score)
            if not 0.0 <= numeric <= 1.0:
                return evaluator_error(
                    self.name,
                    "DEEPEVAL_SCORE_OUT_OF_RANGE",
                    f"DeepEval returned score {numeric}",
                )
            usage = (
                bridge.usage.model_copy(
                    update={
                        "latency_ms": max(
                            bridge.usage.latency_ms,
                            int((time.monotonic() - started) * 1000),
                        )
                    }
                )
                if bridge is not None
                else Usage(latency_ms=int((time.monotonic() - started) * 1000))
            )
            output = numeric_score(
                metric_key=self.name,
                value=numeric,
                threshold=self.threshold,
                reason=getattr(metric, "reason", None),
                evidence={
                    "implementation": "deepeval",
                    "implementationVersion": "evalhub-deepeval-v1",
                    "thirdPartyPackage": "deepeval",
                    "thirdPartyVersion": version("deepeval"),
                    "metricName": getattr(metric, "__name__", self.name),
                    "requiredFields": sorted(self.version.required_fields),
                    "scoreRange": [0.0, 1.0],
                    "judgeDependency": self.name not in {"deepeval_tool_correctness"},
                    "aggregation": "mean_by_metric_key",
                    "notApplicableWhen": "required evidence is absent",
                },
            )
            return output.model_copy(update={"usage": usage})
        except DeepEvalJudgeError as exc:
            return _judge_error(self.name, exc)
        except ImportError as exc:
            return evaluator_error(
                self.name,
                "DEEPEVAL_DEPENDENCY_MISSING",
                type(exc).__name__,
            )
        except ValidationError as exc:
            return evaluator_error(
                self.name,
                "DEEPEVAL_METRIC_INPUT_ERROR",
                f"{type(exc).__name__}: {exc}",
            )
        except ValueError as exc:
            if _looks_like_judge_error(exc):
                return _judge_error(self.name, exc)
            return evaluator_error(
                self.name,
                "DEEPEVAL_METRIC_INPUT_ERROR",
                f"{type(exc).__name__}: {exc}",
            )
        except (KeyError, TypeError) as exc:
            return evaluator_error(
                self.name,
                "DEEPEVAL_METRIC_INPUT_ERROR",
                f"{type(exc).__name__}: {exc}",
            )
        except Exception as exc:  # noqa: BLE001
            if _looks_like_judge_error(exc):
                return _judge_error(self.name, exc)
            return evaluator_error(
                self.name,
                "DEEPEVAL_METRIC_ERROR",
                type(exc).__name__,
            )

    def _applicability(
        self,
        case: TestCase,
        execution: ExecutionResult,
    ) -> EvaluatorOutput | None:
        resolved = resolve_case_expected(case.evaluation_context.expected)
        if resolved.source == "business":
            return non_applicable(self.name, WORKFLOW_DEEPEVAL_REASON)
        expected = resolved.agent
        if expected is None:
            return data_missing(self.name, "agent expected context is missing")
        if self.name == "deepeval_tool_correctness":
            if not expected.tool_expectation.allowed_tool_groups:
                return non_applicable(self.name, "no expected tool paths declared")
        elif self.name in {
            "deepeval_task_completion",
            "deepeval_step_efficiency",
        }:
            if execution.trace is None and not execution.agent_steps:
                return data_missing(self.name, "agent trace evidence is unavailable")
        elif self.name == "deepeval_argument_correctness":
            if not execution.tool_calls:
                return data_missing(
                    self.name,
                    "no tool calls were collected for argument evaluation",
                )
        elif self.name == "deepeval_g_eval":
            criteria = self.criteria or case.evaluation_context.rubric.get("criteria")
            evaluation_steps = self.evaluation_steps or case.evaluation_context.rubric.get(
                "evaluationSteps"
            )
            if not criteria and not evaluation_steps:
                return data_missing(self.name, "G-Eval criteria are not configured")
        else:
            return evaluator_error(
                self.name,
                "DEEPEVAL_METRIC_UNSUPPORTED",
                "unknown DeepEval metric adapter",
            )
        return None

    def _build_metric(
        self,
        modules: dict[str, Any],
        runtime: EvaluationRuntime,
        bridge: DeepEvalJudgeBridge | None,
        case: TestCase,
    ) -> Any:
        model = (
            bridge.model(modules)
            if bridge is not None and runtime.judge_provider is not None
            else _unused_model(modules)
        )
        threshold = 0.5 if self.threshold is None else self.threshold
        if self.name == "deepeval_tool_correctness":
            return modules["ToolCorrectnessMetric"](
                threshold=threshold,
                model=model,
                async_mode=True,
                include_reason=True,
            )
        if runtime.judge_provider is None:
            raise DeepEvalJudgeError(
                "JUDGE_PROVIDER_MISSING",
                "DeepEval judge-backed metric requires JudgeProvider",
            )
        if self.name == "deepeval_task_completion":
            return modules["TaskCompletionMetric"](
                threshold=threshold,
                model=model,
                async_mode=True,
                include_reason=True,
            )
        if self.name == "deepeval_argument_correctness":
            return modules["ArgumentCorrectnessMetric"](
                threshold=threshold,
                model=model,
                async_mode=True,
                include_reason=True,
            )
        if self.name == "deepeval_step_efficiency":
            return modules["StepEfficiencyMetric"](
                threshold=threshold,
                model=model,
                async_mode=True,
                include_reason=True,
            )
        if self.name == "deepeval_g_eval":
            criteria = self.criteria or case.evaluation_context.rubric.get("criteria")
            evaluation_steps = self.evaluation_steps or case.evaluation_context.rubric.get(
                "evaluationSteps"
            )
            return modules["GEval"](
                name=self.name,
                criteria=criteria,
                evaluation_steps=evaluation_steps,
                model=model,
                threshold=threshold,
                async_mode=True,
            )
        raise DeepEvalJudgeError(
            "JUDGE_PROVIDER_MISSING",
            "DeepEval judge-backed metric requires JudgeProvider",
        )


def _import_deepeval() -> dict[str, Any]:
    import deepeval
    from deepeval.metrics import (
        ArgumentCorrectnessMetric,
        GEval,
        StepEfficiencyMetric,
        TaskCompletionMetric,
        ToolCorrectnessMetric,
    )
    from deepeval.models import DeepEvalBaseLLM
    from deepeval.test_case import LLMTestCase, ToolCall

    return {
        "deepeval": deepeval,
        "ArgumentCorrectnessMetric": ArgumentCorrectnessMetric,
        "GEval": GEval,
        "StepEfficiencyMetric": StepEfficiencyMetric,
        "TaskCompletionMetric": TaskCompletionMetric,
        "ToolCorrectnessMetric": ToolCorrectnessMetric,
        "DeepEvalBaseLLM": DeepEvalBaseLLM,
        "LLMTestCase": LLMTestCase,
        "ToolCall": ToolCall,
    }


def _build_llm_test_case(
    test_case_type: type,
    tool_call_type: type,
    case: TestCase,
    execution: ExecutionResult,
) -> Any:
    expected = case.evaluation_context.expected
    assert isinstance(expected, AgentExpected)
    actual_calls = [
        tool_call_type(
            name=call.tool_name,
            input_parameters=call.arguments,
            output=call.result,
        )
        for call in execution.tool_calls
    ]
    expected_calls = _expected_tool_path(expected, execution, tool_call_type)
    answer = (execution.output or {}).get("answer")
    trace = _trace_payload(execution)
    test_case = test_case_type(
        input=_input_text(case),
        actual_output=None if answer is None else str(answer),
        tools_called=actual_calls,
        expected_tools=expected_calls,
        metadata={
            "caseKey": case.case_key,
            "finishReason": (
                execution.finish_reason.value if execution.finish_reason is not None else None
            ),
        },
        input_token_count=execution.usage.input_tokens,
        output_token_count=execution.usage.output_tokens,
        completion_time=max(0.0, execution.usage.latency_ms / 1000),
    )
    if trace is not None:
        test_case._trace_dict = trace
    return test_case


def _expected_tool_path(
    expected: AgentExpected,
    execution: ExecutionResult,
    tool_call_type: type,
) -> list[Any]:
    groups = expected.tool_expectation.allowed_tool_groups
    called_names = {call.tool_name for call in execution.tool_calls}
    expected_calls = []
    for group in groups:
        name = next((tool for tool in group if tool in called_names), group[0])
        arguments = expected.tool_expectation.expected_arguments.get(name, {})
        required = expected.tool_expectation.required_arguments.get(name, [])
        expected_calls.append(
            tool_call_type(
                name=name,
                input_parameters={key: arguments.get(key, "<required>") for key in required}
                or None,
            )
        )
    return expected_calls


def _input_text(case: TestCase) -> str:
    if case.target_input.messages:
        return "\n".join(
            message.content for message in case.target_input.messages if message.role == "user"
        )
    return case.target_input.query or ""


def _trace_payload(execution: ExecutionResult) -> dict[str, Any] | None:
    if execution.trace is not None:
        payload = execution.trace.model_dump(mode="json")
        if payload.get("spans"):
            return payload
        if not execution.agent_steps and not execution.tool_calls and not execution.llm_calls:
            return payload
        return {
            **payload,
            "steps": [
                step.model_dump(mode="json") for step in execution.agent_steps
            ],
            "toolCalls": [
                call.model_dump(mode="json") for call in execution.tool_calls
            ],
            "llmCalls": [
                call.model_dump(mode="json") for call in execution.llm_calls
            ],
        }
    if not execution.agent_steps and not execution.tool_calls and not execution.llm_calls:
        return None
    return {
        "traceId": execution.id,
        "steps": [step.model_dump(mode="json") for step in execution.agent_steps],
        "toolCalls": [call.model_dump(mode="json") for call in execution.tool_calls],
        "llmCalls": [call.model_dump(mode="json") for call in execution.llm_calls],
    }


class DeepEvalJudgeError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _build_judge_bridge(
    modules: dict[str, Any],
    runtime: EvaluationRuntime,
    model_name: str,
) -> DeepEvalJudgeBridge:
    if runtime.judge_provider is None:
        raise DeepEvalJudgeError(
            "JUDGE_PROVIDER_MISSING",
            "DeepEval metric requires JudgeProvider",
        )
    return DeepEvalJudgeBridge(
        base_class=modules["DeepEvalBaseLLM"],
        provider=runtime.judge_provider,
        model_name=model_name,
    )


def _unused_model(modules: dict[str, Any]) -> Any:
    base_class = modules["DeepEvalBaseLLM"]

    class UnusedModel(base_class):
        def load_model(self):
            return self

        def generate(self, *args, **kwargs):
            del args, kwargs
            raise RuntimeError("no model call is required for this metric")

        async def a_generate(self, *args, **kwargs):
            del args, kwargs
            raise RuntimeError("no model call is required for this metric")

        def get_model_name(self):
            return "unused"

    return UnusedModel(model="unused")


class DeepEvalJudgeBridge:
    def __init__(
        self,
        *,
        base_class: type,
        provider: Any,
        model_name: str,
    ) -> None:
        self.provider = provider
        self.model_name = model_name
        self.usage = Usage()
        self._base_class = base_class

    def model(self, modules: dict[str, Any]) -> Any:
        bridge = self

        class BoundJudgeModel(modules["DeepEvalBaseLLM"]):
            def load_model(self):
                return self

            def generate(self, prompt: str, schema=None):
                try:
                    asyncio.get_running_loop()
                except RuntimeError:
                    return asyncio.run(self.a_generate(prompt, schema=schema))
                raise RuntimeError("use a_generate inside an active event loop")

            async def a_generate(self, prompt: str, schema=None):
                return await self._generate(prompt, schema=schema)

            async def _generate(self, prompt: str, schema=None):
                response_schema = (
                    schema.model_json_schema()
                    if schema is not None and hasattr(schema, "model_json_schema")
                    else {"type": "object"}
                )
                response = await bridge._invoke(
                    prompt,
                    response_schema,
                )
                if response.status != "PARSED" or response.parsed is None:
                    error = response.error
                    raise DeepEvalJudgeError(
                        error.code if error else f"JUDGE_{response.status}",
                        error.message if error else "judge response was not parsed",
                    )
                if schema is not None and hasattr(schema, "model_validate"):
                    return schema.model_validate(response.parsed)
                return response.raw_text or response.parsed

            def get_model_name(self):
                return bridge.model_name

        return BoundJudgeModel(model=bridge.model_name)

    async def _invoke(
        self,
        prompt: str,
        response_schema: dict[str, Any],
    ) -> JudgeResponse:
        response = await self.provider.invoke(
            JudgeRequest(
                prompt=prompt,
                response_schema=response_schema,
                model=self.model_name,
                generation_params={"temperature": 0},
            ),
            EvaluationRuntime(timeout_seconds=60),
        )
        self.usage = Usage(
            input_tokens=self.usage.input_tokens + response.usage.input_tokens,
            output_tokens=self.usage.output_tokens + response.usage.output_tokens,
            cost=(
                (self.usage.cost or 0.0) + (response.usage.cost or 0.0)
                if self.usage.cost is not None or response.usage.cost is not None
                else None
            ),
            latency_ms=self.usage.latency_ms + response.usage.latency_ms,
        )
        return response


def _judge_error(metric_key: str, exc: Exception) -> EvaluatorOutput:
    code = getattr(exc, "code", "JUDGE_ERROR")
    return EvaluatorOutput(
        status=MetricStatus.JUDGE_ERROR,
        score=Score(
            metric_key=metric_key,
            metric_name=metric_key,
            value=ScoreValue(value_type="JSON", json_value={}),
            status=MetricStatus.JUDGE_ERROR,
            reason=str(exc),
        ),
        error=ErrorInfo(
            error_class=ErrorClass.JUDGE,
            code=str(code),
            message=str(exc),
        ),
    )


def _looks_like_judge_error(exc: Exception) -> bool:
    text = f"{type(exc).__name__}:{exc}".casefold()
    return any(
        marker in text for marker in ("judge", "openai", "api key", "invalid json", "structured")
    )
