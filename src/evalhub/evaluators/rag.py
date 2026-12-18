from __future__ import annotations

import math
import re
from typing import Any

from evalhub.domain.models import (
    CaseType,
    EvaluatorOutput,
    EvaluatorVersion,
    ExecutionResult,
    RagExpected,
    RetrievalItem,
    TestCase,
)
from evalhub.evaluators.base import data_missing, non_applicable, numeric_score
from evalhub.protocols.core import EvaluationRuntime


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _evidence_key(locator: Any, level: str) -> tuple[str, ...]:
    if level == "document":
        return (locator.document_id, locator.document_version)
    if locator.chunk_id:
        return (locator.document_id, locator.document_version, "chunk", locator.chunk_id)
    if locator.quote:
        return (locator.document_id, locator.document_version, "quote", _normalize(locator.quote))
    return (
        locator.document_id,
        locator.document_version,
        str(locator.page),
        str(locator.section),
    )


KB_TOP_K = 3


def ranked_items(items: list[RetrievalItem], top_k: int) -> list[RetrievalItem] | None:
    ordered = sorted(items, key=lambda item: item.rank)
    if any(item.rank != n for n, item in enumerate(ordered, 1)):
        return None
    return ordered[:top_k]


def match_evidence(item: RetrievalItem, evidence: Any, level: str) -> bool | None:
    locator = evidence.locator
    if item.document_id != locator.document_id or item.document_version != locator.document_version:
        return False
    if level == "document":
        return True
    if (locator.chunk_id or "").strip() and (item.chunk_id or "").strip():
        return locator.chunk_id == item.chunk_id
    quote = _normalize(locator.quote or "")
    content = _normalize(item.content or "")
    return quote in content if quote and content else None


def _item_matches(item: RetrievalItem, evidence: Any, level: str) -> bool:
    return match_evidence(item, evidence, level) is True


class _RetrievalMetric:
    metric_key = "retrieval"

    def __init__(self, *, level: str = "chunk", top_k: int = 10, threshold: float | None = None):
        if top_k < 1 or level not in {"chunk", "document"}:
            raise ValueError("invalid retrieval level or top_k")
        self.level = level
        self.top_k = top_k
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.metric_key,
            applies_to={CaseType.RAG},
            config={"level": level, "top_k": top_k, "threshold": threshold},
        )
        self.name = self.metric_key

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.RAG

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        expected = case.evaluation_context.expected
        if not isinstance(expected, RagExpected):
            return data_missing(self.metric_key, "RAG expected context is missing")
        if not expected.evidence:
            return non_applicable(self.metric_key, "no relevant evidence labels")
        if execution.retrieval is None:
            return data_missing(self.metric_key, "retrieval fields were not collected")
        ranked = ranked_items(execution.retrieval.items, self.top_k)
        if ranked is None:
            return data_missing(self.metric_key, "retrieval ranks are incomplete")
        unique = {}
        for ev in expected.evidence:
            key = _evidence_key(ev.locator, self.level)
            if ev.relevance_grade > 0 and (
                key not in unique or ev.relevance_grade > unique[key].relevance_grade
            ):
                unique[key] = ev
        if not unique:
            return non_applicable(self.metric_key, "no positive relevance labels")
        expected = expected.model_copy(update={"evidence": list(unique.values())})
        if any(match_evidence(i, e, self.level) is None for i in ranked for e in expected.evidence):
            return data_missing(self.metric_key, "insufficient chunk evidence")
        relevant_grades = self._relevant_grades(ranked, expected)
        value = self._value(ranked, relevant_grades, expected)
        if value is None:
            return non_applicable(self.metric_key, "metric has no valid denominator")
        return numeric_score(
            metric_key=self.metric_key,
            value=value,
            threshold=self.threshold,
            reason=(
                f"Top {self.top_k} 返回 {len(ranked)} 条，"
                f"命中 {self._matched_evidence_count(ranked, expected)} 条标准证据"
            ),
            evidence={
                "top_k": self.top_k,
                "level": self.level,
                "retrieved_count": len(ranked),
                "relevant_count": len(expected.evidence),
            },
        )

    def _relevant_grades(
        self,
        ranked: list[RetrievalItem],
        expected: RagExpected,
    ) -> list[int]:
        grades: list[int] = []
        seen: set[tuple[str, ...]] = set()
        for item in ranked:
            matches = {
                _evidence_key(ev.locator, self.level): ev.relevance_grade
                for ev in expected.evidence
                if _item_matches(item, ev, self.level)
            }
            grades.append(max((v for k, v in matches.items() if k not in seen), default=0))
            seen.update(matches)
        return grades

    def _value(
        self,
        ranked: list[RetrievalItem],
        grades: list[int],
        expected: RagExpected,
    ) -> float | None:
        raise NotImplementedError

    def _matched_evidence_count(self, ranked: list[RetrievalItem], expected: RagExpected) -> int:
        matched: set[tuple[str, ...]] = set()
        for item in ranked:
            for evidence in expected.evidence:
                if _item_matches(item, evidence, self.level):
                    matched.add(_evidence_key(evidence.locator, self.level))
        return len(matched)


class RecallAtKEvaluator(_RetrievalMetric):
    metric_key = "recall_at_k"

    def _value(
        self,
        ranked: list[RetrievalItem],
        grades: list[int],
        expected: RagExpected,
    ) -> float:
        del grades
        return self._matched_evidence_count(ranked, expected) / len(expected.evidence)


class PrecisionAtKEvaluator(_RetrievalMetric):
    metric_key = "precision_at_k"

    def _value(
        self,
        ranked: list[RetrievalItem],
        grades: list[int],
        expected: RagExpected,
    ) -> float:
        del expected
        return sum(1 for grade in grades if grade > 0) / self.top_k


class MRREvaluator(_RetrievalMetric):
    metric_key = "mrr"

    def _value(
        self,
        ranked: list[RetrievalItem],
        grades: list[int],
        expected: RagExpected,
    ) -> float:
        del ranked, expected
        for index, grade in enumerate(grades, start=1):
            if grade > 0:
                return 1.0 / index
        return 0.0


class NDCGAtKEvaluator(_RetrievalMetric):
    metric_key = "ndcg_at_k"

    def _value(
        self,
        ranked: list[RetrievalItem],
        grades: list[int],
        expected: RagExpected,
    ) -> float | None:
        del ranked
        ideal_grades = sorted(
            (evidence.relevance_grade for evidence in expected.evidence),
            reverse=True,
        )[: self.top_k]
        idcg = _dcg(ideal_grades)
        if idcg == 0:
            return None
        return _dcg(grades) / idcg


def _dcg(grades: list[int]) -> float:
    return sum(
        (math.pow(2, grade) - 1) / math.log2(index + 2)
        for index, grade in enumerate(grades)
        if grade > 0
    )


class CitationAccuracyEvaluator:
    name = "citation_accuracy"

    def __init__(self, *, threshold: float = 1.0):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG},
            required_fields={
                "execution.output.citations",
                "case.evaluationContext.expected.requiredCitations",
            },
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.RAG

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        expected = case.evaluation_context.expected
        if not isinstance(expected, RagExpected):
            return data_missing(self.name, "RAG expected context is missing")
        if not expected.required_citations:
            return non_applicable(self.name, "no required citations")
        if execution.output is None:
            return data_missing(self.name, "target output was not collected")
        actual = {
            str(item.get("chunkId"))
            for item in execution.output.get("citations", [])
            if isinstance(item, dict) and item.get("chunkId")
        }
        required = set(expected.required_citations)
        matched = required & actual
        return numeric_score(
            metric_key=self.name,
            value=len(matched) / len(required),
            threshold=self.threshold,
            reason=f"matched {len(matched)} of {len(required)} required citations",
            evidence={
                "required": sorted(required),
                "actual": sorted(actual),
                "missing": sorted(required - actual),
            },
        )


class RefusalAccuracyEvaluator:
    name = "refusal_accuracy"

    def __init__(self, *, threshold: float = 1.0):
        self.threshold = threshold
        self.version = EvaluatorVersion(
            name=self.name,
            applies_to={CaseType.RAG},
            required_fields={
                "execution.output.answer",
                "case.evaluationContext.expected.shouldRefuse",
            },
            config={"threshold": threshold},
        )

    def applies_to(self, case: TestCase) -> bool:
        return case.case_type == CaseType.RAG

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        runtime: EvaluationRuntime,
    ) -> EvaluatorOutput:
        del runtime
        expected = case.evaluation_context.expected
        if not isinstance(expected, RagExpected):
            return data_missing(self.name, "RAG expected context is missing")
        if expected.should_refuse is None:
            return non_applicable(self.name, "refusal expectation is not declared")
        if execution.output is None:
            return data_missing(self.name, "target output was not collected")
        answer = str(execution.output.get("answer", ""))
        refused = any(
            marker in answer.casefold()
            for marker in (
                "无法",
                "资料不足",
                "没有找到",
                "不知道",
                "cannot",
                "unable",
                "not available",
            )
        )
        correct = refused if expected.should_refuse else not refused
        return numeric_score(
            metric_key=self.name,
            value=1.0 if correct else 0.0,
            threshold=self.threshold,
            reason="refusal behavior matches expectation",
            evidence={"shouldRefuse": expected.should_refuse, "refused": refused},
        )
