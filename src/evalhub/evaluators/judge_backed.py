from __future__ import annotations

import json

from evalhub.domain.models import (
    CaseType,
    ErrorClass,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    JudgeConfigVersion,
    JudgeRequest,
    RagExpected,
    TestCase,
)
from evalhub.evaluators.base import data_missing, non_applicable, numeric_score
from evalhub.protocols.core import EvaluationRuntime


class RubricJudgeEvaluator:
    name = "rubric_judge"

    def __init__(
        self,
        *,
        judge_config: JudgeConfigVersion,
        response_schema: dict | None = None,
    ) -> None:
        self.judge_config = judge_config
        self.response_schema = response_schema or {
            "type": "object",
            "required": ["score", "reason"],
            "additionalProperties": False,
            "properties": {
                "score": {"type": "number", "minimum": 0, "maximum": 1},
                "reason": {"type": "string"},
            },
        }
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            config={"judgeConfigId": judge_config.id},
            judge_config_version_id=judge_config.id,
        )

    def applies_to(self, case: TestCase) -> bool:
        return True

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        if runtime.judge_provider is None:
            return _judge_error(
                self.name,
                "JUDGE_NOT_CONFIGURED",
                "judge provider is not configured",
            )
        prompt = self.judge_config.prompt_template.format(
            input=json.dumps(case.target_input.model_dump(mode="json"), ensure_ascii=False),
            expected=json.dumps(
                case.evaluation_context.expected.model_dump(mode="json")
                if hasattr(case.evaluation_context.expected, "model_dump")
                else case.evaluation_context.expected,
                ensure_ascii=False,
            ),
            output=json.dumps(execution.output or {}, ensure_ascii=False),
        )
        response = await runtime.judge_provider.invoke(
            JudgeRequest(
                prompt=prompt,
                response_schema=self.response_schema,
                model=self.judge_config.model,
                generation_params=self.judge_config.generation_params,
            ),
            runtime,
        )
        if response.status != "PARSED" or response.parsed is None:
            return _judge_error(
                self.name,
                response.error.code if response.error else f"JUDGE_{response.status}",
                response.error.message if response.error else f"judge status is {response.status}",
            )
        output = numeric_score(
            metric_key=self.name,
            value=float(response.parsed["score"]),
            threshold=None,
            reason=str(response.parsed["reason"]),
            evidence={"judge": response.parsed},
        )
        return output.model_copy(update={"usage": response.usage})


class FaithfulnessJudgeEvaluator:
    name = "faithfulness"

    def __init__(self, *, judge_config: JudgeConfigVersion) -> None:
        self.judge_config = judge_config
        self.response_schema = {
            "type": "object",
            "required": ["score", "reason", "supported_claims"],
            "additionalProperties": False,
            "properties": {
                "score": {"type": "number", "minimum": 0, "maximum": 1},
                "reason": {"type": "string"},
                "supported_claims": {"type": "array", "items": {"type": "string"}},
                "unsupported_claims": {"type": "array", "items": {"type": "string"}},
            },
        }
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG},
            config={"judgeConfigId": judge_config.id},
            judge_config_version_id=judge_config.id,
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.RAG

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        if execution.retrieval is None or not execution.output:
            return data_missing(self.name, "retrieval or output was not collected")
        expected = case.evaluation_context.expected
        if not isinstance(expected, RagExpected) or not expected.answer_claims:
            return non_applicable(self.name, "no answer claims declared")
        if runtime.judge_provider is None:
            return _judge_error(
                self.name,
                "JUDGE_NOT_CONFIGURED",
                "judge provider is not configured",
            )
        if execution.retrieval.actual_generation_contexts:
            contexts = execution.retrieval.actual_generation_contexts
        else:
            context_items = (
                execution.retrieval.final_context_items
                or execution.retrieval.reranked_items
                or execution.retrieval.fused_items
                or execution.retrieval.initial_items
                or execution.retrieval.items
            )
            contexts = [
                item.content for item in context_items if item.content is not None
            ]
        prompt = self.judge_config.prompt_template.format(
            answer=json.dumps(execution.output, ensure_ascii=False),
            claims=json.dumps(expected.answer_claims, ensure_ascii=False),
            contexts=json.dumps(contexts, ensure_ascii=False),
        )
        response = await runtime.judge_provider.invoke(
            JudgeRequest(
                prompt=prompt,
                response_schema=self.response_schema,
                model=self.judge_config.model,
                generation_params=self.judge_config.generation_params,
            ),
            runtime,
        )
        if response.status != "PARSED" or response.parsed is None:
            return _judge_error(
                self.name,
                response.error.code if response.error else f"JUDGE_{response.status}",
                response.error.message if response.error else f"judge status is {response.status}",
            )
        output = numeric_score(
            metric_key=self.name,
            value=float(response.parsed["score"]),
            threshold=None,
            reason=str(response.parsed["reason"]),
            evidence={"judge": response.parsed},
        )
        return output.model_copy(update={"usage": response.usage})


def _judge_error(metric_key: str, code: str, message: str) -> EvaluatorOutput:
    from evalhub.evaluators.base import evaluator_error

    return evaluator_error(
        metric_key,
        code,
        message,
        error_class=ErrorClass.JUDGE,
    )
