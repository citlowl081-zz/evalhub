from __future__ import annotations

import asyncio
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from evalhub.adapters.http import EndpointPolicy, effective_allowed_hosts
from evalhub.domain.models import (
    CaseType,
    ErrorClass,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    JudgeRequest,
    ModelProviderVersion,
    RagExpected,
    TestCase,
    Usage,
)
from evalhub.evaluators.base import data_missing, evaluator_error, numeric_score
from evalhub.protocols.core import (
    EvaluationRuntime,
    JudgeProvider,
    SecretResolver,
)

RAGAS_VERSION = "0.4.4"


@dataclass(slots=True)
class RagasRuntime:
    llm: Any
    embeddings: Any | None = None
    embedding_dimensions: int | None = None


class RagasJudgeError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def build_ragas_runtime(
    *,
    judge_provider: JudgeProvider,
    judge_model: str,
    judge_timeout_seconds: float,
    embedding_provider: ModelProviderVersion | None,
    secret_resolver: SecretResolver,
    global_allowed_hosts: frozenset[str],
    allow_private_networks: bool,
) -> RagasRuntime:
    try:
        from openai import AsyncOpenAI
        from ragas.embeddings.base import embedding_factory
    except ImportError as exc:
        raise ImportError("optional ragas dependencies are not installed") from exc
    if embedding_provider is not None:
        embedding_policy = EndpointPolicy(
            allowed_hosts=effective_allowed_hosts(
                embedding_provider.allowed_hosts,
                global_allowed_hosts,
            ),
            allow_private_networks=allow_private_networks,
        )
        embedding_policy.validate(
            embedding_provider.base_url,
            embedding_provider.extra_params,
        )
    llm = _build_platform_judge_llm(
        judge_provider=judge_provider,
        model=judge_model,
        timeout_seconds=judge_timeout_seconds,
    )
    embeddings = None
    dimensions = None
    if embedding_provider is not None:
        embedding_client = AsyncOpenAI(
            api_key=secret_resolver.resolve(embedding_provider.secret_ref),
            base_url=embedding_provider.base_url,
            timeout=embedding_provider.timeout_seconds,
        )
        embeddings = embedding_factory(
            "openai",
            model=embedding_provider.model_id,
            client=embedding_client,
            interface="modern",
        )
        dimensions = embedding_provider.embedding_dimensions
    return RagasRuntime(
        llm=llm,
        embeddings=embeddings,
        embedding_dimensions=dimensions,
    )


def _build_platform_judge_llm(
    *,
    judge_provider: JudgeProvider,
    model: str,
    timeout_seconds: float,
) -> Any:
    from ragas.llms.base import InstructorBaseRagasLLM

    class PlatformJudgeRagasLLM(InstructorBaseRagasLLM):
        def __init__(self) -> None:
            self.usage = Usage()

        def generate(self, prompt: str, response_model):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run(self.agenerate(prompt, response_model))
            raise RuntimeError("use agenerate inside an active event loop")

        async def agenerate(self, prompt: str, response_model):
            response = await judge_provider.invoke(
                JudgeRequest(
                    prompt=prompt,
                    response_schema=response_model.model_json_schema(),
                    model=model,
                    generation_params={"temperature": 0},
                ),
                EvaluationRuntime(timeout_seconds=timeout_seconds),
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
            if response.status != "PARSED" or response.parsed is None:
                error = response.error
                raise RagasJudgeError(
                    error.code if error else f"RAGAS_JUDGE_{response.status}",
                    error.message if error else "Ragas judge response was not parsed",
                )
            try:
                return response_model.model_validate(response.parsed)
            except Exception as exc:  # noqa: BLE001
                raise RagasJudgeError(
                    "RAGAS_JUDGE_SCHEMA_ERROR",
                    f"Ragas judge response failed schema validation: {exc}",
                ) from exc

    return PlatformJudgeRagasLLM()


class RagasEvaluatorAdapter:
    def __init__(
        self,
        *,
        version: EvaluatorVersion,
        runtime: RagasRuntime | None,
        threshold: float | None = None,
        metric_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.version = version
        self.name = version.name
        self.runtime = runtime
        self.threshold = threshold
        self.metric_factory = metric_factory

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.RAG

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        if self.runtime is None:
            return _ragas_error(
                self.name,
                "RAGAS_NOT_CONFIGURED",
                "Ragas model providers are not configured",
            )
        expected = case.evaluation_context.expected
        if not isinstance(expected, RagExpected):
            return data_missing(self.name, "RAG expected context is missing")
        query = case.target_input.query or "\n".join(
            message.content for message in case.target_input.messages
        )
        response = _answer(execution)
        contexts = _generation_contexts(execution)
        reference = expected.answer or " ".join(expected.answer_claims)
        try:
            metric = self._metric()
            if self.name in {
                "ragas_context_precision",
                "ragas_context_recall",
            }:
                if not reference:
                    return data_missing(
                        self.name,
                        "reference answer or claims are required",
                    )
                if not contexts:
                    return data_missing(
                        self.name,
                        "actual generation contexts were not collected",
                    )
                if self.name == "ragas_context_precision":
                    result = await metric.ascore(
                        user_input=query,
                        reference=reference,
                        retrieved_contexts=contexts,
                    )
                else:
                    result = await metric.ascore(
                        user_input=query,
                        retrieved_contexts=contexts,
                        reference=reference,
                    )
            elif self.name == "ragas_faithfulness":
                if not response or not contexts:
                    return data_missing(
                        self.name,
                        "answer and actual generation contexts are required",
                    )
                result = await metric.ascore(
                    user_input=query,
                    response=response,
                    retrieved_contexts=contexts,
                )
            elif self.name == "ragas_answer_correctness":
                if not response or not reference:
                    return data_missing(
                        self.name,
                        "answer and reference are required",
                    )
                result = await metric.ascore(
                    user_input=query,
                    response=response,
                    reference=reference,
                )
            elif self.name == "ragas_answer_relevancy":
                if not response:
                    return data_missing(self.name, "answer is required")
                result = await metric.ascore(
                    user_input=query,
                    response=response,
                )
            else:
                return _ragas_error(
                    self.name,
                    "RAGAS_METRIC_UNKNOWN",
                    f"unsupported Ragas metric {self.name}",
                )
        except ImportError:
            return _ragas_error(
                self.name,
                "RAGAS_NOT_INSTALLED",
                "optional ragas dependency is not installed",
            )
        except RagasJudgeError as exc:
            return _ragas_error(
                self.name,
                exc.code,
                str(exc),
                error_class=ErrorClass.JUDGE,
            )
        except Exception as exc:  # noqa: BLE001
            if _exception_contains_judge_error(exc):
                judge_exc = _first_judge_error(exc)
                return _ragas_error(
                    self.name,
                    judge_exc.code,
                    str(judge_exc),
                    error_class=ErrorClass.JUDGE,
                )
            return _ragas_error(
                self.name,
                "RAGAS_EXECUTION_ERROR",
                type(exc).__name__,
            )

        value = getattr(result, "value", None)
        if value is None and isinstance(result, dict):
            value = result.get("value")
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return _ragas_error(
                self.name,
                "RAGAS_INVALID_RESULT",
                "Ragas result is missing a numeric value",
            )
        if not math.isfinite(numeric):
            return data_missing(
                self.name,
                "Ragas returned NaN or infinite score",
            )
        if not 0.0 <= numeric <= 1.0:
            return _ragas_error(
                self.name,
                "RAGAS_OUT_OF_RANGE",
                "Ragas score must be in [0, 1]",
            )
        reason = getattr(result, "reason", None)
        output = numeric_score(
            metric_key=self.name,
            value=numeric,
            threshold=self.threshold,
            reason=str(reason) if reason else "Ragas metric score",
            evidence={
                "implementation": "ragas",
                "ragasVersion": RAGAS_VERSION,
                "metric": self.name,
                "usageAvailable": False,
            },
        )
        return output.model_copy(
            update={"usage": getattr(self.runtime.llm, "usage", Usage())}
        )

    def _metric(self):
        if self.metric_factory is not None:
            return self.metric_factory()
        if self.runtime is None:
            raise ImportError
        if self.name == "ragas_context_precision":
            from ragas.metrics.collections import ContextPrecisionWithReference

            return ContextPrecisionWithReference(llm=self.runtime.llm)
        if self.name == "ragas_context_recall":
            from ragas.metrics.collections import ContextRecall

            return ContextRecall(llm=self.runtime.llm)
        if self.name == "ragas_faithfulness":
            from ragas.metrics.collections import Faithfulness

            return Faithfulness(llm=self.runtime.llm)
        if self.name == "ragas_answer_correctness":
            from ragas.metrics.collections import AnswerCorrectness

            weights = [0.75, 0.25] if self.runtime.embeddings else [1.0, 0.0]
            return AnswerCorrectness(
                llm=self.runtime.llm,
                embeddings=self.runtime.embeddings,
                weights=weights,
            )
        if self.name == "ragas_answer_relevancy":
            from ragas.metrics.collections import AnswerRelevancy

            if self.runtime.embeddings is None:
                raise ValueError("Answer Relevancy requires embeddings")
            return AnswerRelevancy(
                llm=self.runtime.llm,
                embeddings=self.runtime.embeddings,
            )
        raise ValueError(f"unsupported Ragas metric {self.name}")


def _exception_contains_judge_error(exc: BaseException) -> bool:
    return _first_judge_error(exc) is not None


def _first_judge_error(exc: BaseException) -> RagasJudgeError | None:
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, RagasJudgeError):
            return current
        current = current.__cause__ or current.__context__
    return None


def _answer(execution: ExecutionResult) -> str:
    if not execution.output:
        return ""
    value = execution.output.get("answer")
    return value if isinstance(value, str) else ""


def _generation_contexts(execution: ExecutionResult) -> list[str]:
    retrieval = execution.retrieval
    if retrieval is None:
        return []
    return list(retrieval.actual_generation_contexts)


def _ragas_error(
    metric_key: str,
    code: str,
    message: str,
    *,
    error_class: ErrorClass = ErrorClass.EVALUATOR,
) -> EvaluatorOutput:
    return evaluator_error(
        metric_key,
        code,
        message,
        error_class=error_class,
    )
