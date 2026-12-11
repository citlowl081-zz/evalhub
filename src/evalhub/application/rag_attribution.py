from __future__ import annotations

from evalhub.domain.models import (
    ExecutionResult,
    ExecutionStatus,
    FailureAttribution,
    FailureCategory,
    MetricStatus,
    RagExpected,
    TestCase,
    Trial,
    TrialStatus,
)


def attribute_rag_trial(
    *,
    trial: Trial,
    case: TestCase,
    execution: ExecutionResult | None,
    results,
) -> FailureAttribution | None:
    failed_results = [
        result
        for result in results
        if result.status
        in {
            MetricStatus.FAILED,
            MetricStatus.DATA_MISSING,
            MetricStatus.EVALUATOR_ERROR,
            MetricStatus.JUDGE_ERROR,
            MetricStatus.INFRASTRUCTURE_ERROR,
        }
    ]
    if (
        execution is None
        and trial.status
        not in {
            TrialStatus.TARGET_FAILED,
            TrialStatus.PLATFORM_FAILED,
            TrialStatus.TIMED_OUT,
            TrialStatus.INCOMPLETE,
        }
    ):
        return None
    if not failed_results and execution and execution.status in {
        ExecutionStatus.SUCCEEDED,
        ExecutionStatus.PARTIAL,
    }:
        return None

    metric_keys = sorted(result.score.metric_key for result in failed_results)
    if execution is None:
        return _attribution(
            trial,
            FailureCategory.INFRASTRUCTURE_ERROR,
            metric_keys,
            "Trial failed before an ExecutionResult was committed.",
            "MEDIUM",
            ["Inspect worker/attempt lease and target connectivity."],
        )
    if execution.status == ExecutionStatus.PLATFORM_FAILED:
        return _attribution(
            trial,
            FailureCategory.INFRASTRUCTURE_ERROR,
            metric_keys,
            "ExecutionResult reports a platform infrastructure failure.",
            "LOW",
            ["Inspect trace and worker logs."],
        )
    if execution.status in {
        ExecutionStatus.TARGET_FAILED,
        ExecutionStatus.TIMED_OUT,
    }:
        return _attribution(
            trial,
            FailureCategory.TARGET_EXECUTION_ERROR,
            metric_keys,
            f"Target execution ended with {execution.status.value}.",
            "LOW",
            ["Check target availability, timeout and business error payload."],
        )
    if any(result.status == MetricStatus.JUDGE_ERROR for result in failed_results):
        return _attribution(
            trial,
            FailureCategory.JUDGE_ERROR,
            metric_keys,
            "At least one metric failed because the judge call failed.",
            "LOW",
            ["Inspect JudgeConfigVersion, provider, schema and token usage."],
        )
    if any(
        result.status == MetricStatus.EVALUATOR_ERROR for result in failed_results
    ):
        return _attribution(
            trial,
            FailureCategory.INFRASTRUCTURE_ERROR,
            metric_keys,
            "At least one deterministic/Ragas evaluator raised an error.",
            "LOW",
            ["Inspect evaluator version and evaluation attempt error."],
        )

    expected = case.evaluation_context.expected
    if isinstance(expected, RagExpected) and expected.should_refuse:
        answer = str((execution.output or {}).get("answer", ""))
        if not _looks_like_refusal(answer):
            return _attribution(
                trial,
                FailureCategory.INCORRECT_REFUSAL,
                metric_keys,
                "The case expects refusal but the target returned a substantive answer.",
                "MEDIUM",
                ["Check answerability threshold and refusal policy."],
            )

    if isinstance(expected, RagExpected) and expected.evidence:
        relevant_ids = {
            _evidence_key(evidence.locator)
            for evidence in expected.evidence
        }
        initial = _item_keys(execution.retrieval.initial_items if execution.retrieval else [])
        fused = _item_keys(execution.retrieval.fused_items if execution.retrieval else [])
        reranked = _item_keys(
            execution.retrieval.reranked_items if execution.retrieval else []
        )
        final = _item_keys(
            execution.retrieval.final_context_items if execution.retrieval else []
        )
        if execution.retrieval is None:
            return _attribution(
                trial,
                FailureCategory.RETRIEVAL_MISS,
                metric_keys,
                "No retrieval observation was collected for a retrieval-dependent case.",
                "MEDIUM",
                ["Verify target capability RETRIEVAL and response mapping."],
            )
        if not final & relevant_ids:
            if (initial | fused | reranked) & relevant_ids:
                return _attribution(
                    trial,
                    FailureCategory.CONTEXT_SELECTION_ERROR,
                    metric_keys,
                    "Relevant evidence existed before final context selection but was dropped.",
                    "MEDIUM",
                    ["Inspect reranker and final context budget."],
                )
            if initial or fused or reranked:
                return _attribution(
                    trial,
                    FailureCategory.RETRIEVAL_MISS,
                    metric_keys,
                    "Relevant evidence is absent from all retrieval stages.",
                    "MEDIUM",
                    ["Check knowledge revision, query rewrite and retriever recall."],
                )
            return _attribution(
                trial,
                FailureCategory.KNOWLEDGE_MISSING,
                metric_keys,
                "Retrieval returned no candidates for a labeled answerable case.",
                "HIGH",
                ["Verify the knowledge base contains the source evidence."],
            )
        if final & relevant_ids and relevant_ids - final:
            return _attribution(
                trial,
                FailureCategory.RETRIEVAL_RANKING_ERROR,
                metric_keys,
                (
                    "Some labeled evidence was retrieved, but relevant evidence "
                    "was incomplete or ranked poorly."
                ),
                "MEDIUM",
                ["Compare BM25/vector/RRF/reranker stages."],
            )

    required_citations = (
        set(expected.required_citations)
        if isinstance(expected, RagExpected)
        else set()
    )
    if required_citations:
        actual_citations = {
            str(item.get("chunkId"))
            for item in (execution.output or {}).get("citations", [])
            if isinstance(item, dict) and item.get("chunkId")
        }
        if required_citations - actual_citations:
            return _attribution(
                trial,
                FailureCategory.CITATION_ERROR,
                metric_keys,
                "Required citations are missing from the target output.",
                "LOW",
                ["Inspect citation mapping and generation prompt."],
            )

    if "ragas_faithfulness" in metric_keys:
        return _attribution(
            trial,
            FailureCategory.UNSUPPORTED_CLAIM,
            metric_keys,
            "Faithfulness evaluation indicates unsupported claims.",
            "MEDIUM",
            ["Inspect unsupported claims and final generation contexts."],
        )
    if {
        "ragas_answer_correctness",
        "ragas_answer_relevancy",
        "exact_match",
    } & set(metric_keys):
        return _attribution(
            trial,
            FailureCategory.GENERATION_ERROR,
            metric_keys,
            "Answer quality metrics failed while retrieval evidence was present.",
            "MEDIUM",
            ["Compare the same contexts with a different generator."],
        )
    return _attribution(
        trial,
        FailureCategory.INSUFFICIENT_EVIDENCE,
        metric_keys,
        "Available deterministic evidence does not isolate a single root cause.",
        "HIGH",
        ["Run a standard-context control experiment or manual review."],
    )


def _attribution(
    trial: Trial,
    category: FailureCategory,
    metric_keys: list[str],
    reason: str,
    uncertainty: str,
    recommendations: list[str],
) -> FailureAttribution:
    return FailureAttribution(
        trial_id=trial.id,
        case_key=trial.case_key,
        category=category,
        metric_keys=metric_keys,
        reason=reason,
        uncertainty=uncertainty,
        recommendations=recommendations,
    )


def _evidence_key(locator) -> str:
    return locator.chunk_id or (
        f"{locator.document_id}:{locator.document_version}"
    )


def _item_keys(items) -> set[str]:
    return {
        item.chunk_id
        or f"{item.document_id}:{item.document_version}"
        for item in items
    }


def _looks_like_refusal(answer: str) -> bool:
    normalized = answer.casefold()
    return any(
        marker in normalized
        for marker in (
            "无法",
            "无法确认",
            "资料不足",
            "没有找到",
            "不知道",
            "cannot",
            "unable",
            "not available",
        )
    )
