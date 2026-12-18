from __future__ import annotations

import json
import re
from typing import Any

from evalhub.domain.models import (
    CaseType,
    ErrorClass,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    JudgeConfigVersion,
    JudgeRequest,
    JudgeResponse,
    RagExpected,
    TestCase,
    Usage,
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
        output = execution.output or {}
        prompt = self._prompt(case, output)
        report = output.get("report")
        if not isinstance(report, str) or len(prompt) <= _PROMPT_CHAR_BUDGET:
            response = await self._ask(prompt, runtime)
            if response.status != "PARSED" or response.parsed is None:
                return self._failed(response)
            result = numeric_score(
                metric_key=self.name,
                value=float(response.parsed["score"]),
                threshold=None,
                reason=str(response.parsed["reason"]),
                evidence={"judge": response.parsed},
            )
            return result.model_copy(update={"usage": response.usage})
        overhead = len(prompt) - len(json.dumps(report, ensure_ascii=False)) + _PART_LABEL
        sections = report_sections(report, max(_PROMPT_CHAR_BUDGET - overhead, _MIN_SECTION))
        scored = []
        usages: list[Usage] = []
        for index, (title, text) in enumerate(sections, start=1):
            part = {**output, "report": text, "reportPart": f"{index}/{len(sections)} {title}"}
            response = await self._ask(self._prompt(case, part), runtime)
            if response.status != "PARSED" or response.parsed is None:
                return self._failed(response)
            usages.append(response.usage)
            scored.append(
                {
                    "section": title,
                    "chars": len(text),
                    "score": float(response.parsed["score"]),
                    "reason": str(response.parsed["reason"]),
                }
            )
        total = sum(item["chars"] for item in scored)
        result = numeric_score(
            metric_key=self.name,
            value=sum(item["score"] * item["chars"] for item in scored) / total,
            threshold=None,
            reason="\n".join(f"[{item['section']}] {item['reason']}" for item in scored),
            evidence={"judge": {"segmented": True, "sections": scored}},
        )
        costs = [item.cost for item in usages]
        usage = Usage(
            input_tokens=sum(item.input_tokens for item in usages),
            output_tokens=sum(item.output_tokens for item in usages),
            cost=None if None in costs else sum(cost for cost in costs if cost is not None),
            latency_ms=sum(item.latency_ms for item in usages),
        )
        return result.model_copy(update={"usage": usage})

    def _prompt(self, case: TestCase, output: dict[str, Any]) -> str:
        return self.judge_config.prompt_template.format(
            input=json.dumps(
                _without_binary(case.target_input.model_dump(mode="json")), ensure_ascii=False
            ),
            expected=json.dumps(
                case.evaluation_context.expected.model_dump(mode="json")
                if hasattr(case.evaluation_context.expected, "model_dump")
                else case.evaluation_context.expected,
                ensure_ascii=False,
            ),
            output=json.dumps(output, ensure_ascii=False),
        )

    async def _ask(self, prompt: str, runtime: EvaluationRuntime) -> JudgeResponse:
        if runtime.judge_provider is None:
            raise RuntimeError("judge provider is not configured")
        return await runtime.judge_provider.invoke(
            JudgeRequest(
                prompt=prompt,
                response_schema=self.response_schema,
                model=self.judge_config.model,
                generation_params=self.judge_config.generation_params,
            ),
            runtime,
        )

    def _failed(self, response: JudgeResponse) -> EvaluatorOutput:
        return _judge_error(
            self.name,
            response.error.code if response.error else f"JUDGE_{response.status}",
            response.error.message if response.error else f"judge status is {response.status}",
        )


# Characters, not tokens: a conservative bound that keeps Chinese reports inside a 32k context.
_PROMPT_CHAR_BUDGET = 60_000
_MIN_SECTION = 4_000
_PART_LABEL = 100


def report_sections(report: str, limit: int) -> list[tuple[str, str]]:
    """Split a long report on its chapters, packing small chapters together up to `limit`."""
    chapters = [part for part in re.split(r"(?m)^(?=## )", report) if part.strip()]
    pieces: list[tuple[str, str]] = []
    for chapter in chapters:
        title = chapter.strip().splitlines()[0].lstrip("# ").strip()[:60]
        if len(chapter) <= limit:
            pieces.append((title, chapter))
            continue
        for start in range(0, len(chapter), limit):
            pieces.append((f"{title}（{start // limit + 1}）", chapter[start : start + limit]))
    sections: list[tuple[str, str]] = []
    for title, text in pieces:
        if sections and len(sections[-1][1]) + len(text) <= limit:
            sections[-1] = (f"{sections[-1][0]}；{title}", sections[-1][1] + text)
        else:
            sections.append((title, text))
    return sections


def _without_binary(value: Any) -> Any:
    """Judges cannot read base64 attachments; describe them instead of spending the context."""
    if isinstance(value, dict):
        return {
            key: (
                f"<附件内容已省略，{len(item)} 个 base64 字符>"
                if key == "contentBase64" and isinstance(item, str)
                else _without_binary(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_without_binary(item) for item in value]
    return value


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
            contexts = [item.content for item in context_items if item.content is not None]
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
