from __future__ import annotations

from typing import Any

from evalhub.domain.models import (
    ErrorClass,
    ErrorInfo,
    EvaluatorOutput,
    MetricStatus,
    MetricValueType,
    Score,
    ScoreValue,
)


def numeric_score(
    *,
    metric_key: str,
    value: float,
    threshold: float | None,
    higher_is_better: bool = True,
    normalized: float | None = None,
    reason: str | None = None,
    evidence: dict[str, Any] | None = None,
) -> EvaluatorOutput:
    if threshold is None:
        status = MetricStatus.PASSED
    else:
        passed = value >= threshold if higher_is_better else value <= threshold
        status = MetricStatus.PASSED if passed else MetricStatus.FAILED
    if normalized is None and 0.0 <= value <= 1.0:
        normalized = value
    return EvaluatorOutput(
        status=status,
        score=Score(
            metric_key=metric_key,
            metric_name=metric_key,
            value=ScoreValue(value_type=MetricValueType.NUMERIC, numeric=value),
            status=status,
            threshold=threshold,
            reason=reason,
            evidence=evidence or {},
            normalized=normalized,
        ),
    )


def boolean_score(
    *,
    metric_key: str,
    value: bool,
    reason: str | None = None,
    evidence: dict[str, Any] | None = None,
) -> EvaluatorOutput:
    status = MetricStatus.PASSED if value else MetricStatus.FAILED
    return EvaluatorOutput(
        status=status,
        score=Score(
            metric_key=metric_key,
            metric_name=metric_key,
            value=ScoreValue(value_type=MetricValueType.BOOLEAN, boolean=value),
            status=status,
            reason=reason,
            evidence=evidence or {},
            normalized=1.0 if value else 0.0,
        ),
    )


def non_applicable(metric_key: str, reason: str) -> EvaluatorOutput:
    return _special(metric_key, MetricStatus.NOT_APPLICABLE, reason)


def data_missing(metric_key: str, reason: str) -> EvaluatorOutput:
    return _special(metric_key, MetricStatus.DATA_MISSING, reason)


def evaluator_error(
    metric_key: str,
    code: str,
    message: str,
    *,
    error_class: ErrorClass = ErrorClass.EVALUATOR,
) -> EvaluatorOutput:
    return EvaluatorOutput(
        status=(
            MetricStatus.JUDGE_ERROR
            if error_class == ErrorClass.JUDGE
            else MetricStatus.EVALUATOR_ERROR
        ),
        score=Score(
            metric_key=metric_key,
            metric_name=metric_key,
            value=ScoreValue(value_type=MetricValueType.JSON, json_value={}),
            status=(
                MetricStatus.JUDGE_ERROR
                if error_class == ErrorClass.JUDGE
                else MetricStatus.EVALUATOR_ERROR
            ),
            reason=message,
        ),
        error=ErrorInfo(error_class=error_class, code=code, message=message),
    )


def _special(metric_key: str, status: MetricStatus, reason: str) -> EvaluatorOutput:
    return EvaluatorOutput(
        status=status,
        score=Score(
            metric_key=metric_key,
            metric_name=metric_key,
            value=ScoreValue(value_type=MetricValueType.JSON, json_value={}),
            status=status,
            reason=reason,
        ),
    )
def read_path(data: Any, path: str) -> Any:
    current = data
    for part in path.split("."):
        if isinstance(current, dict):
            if part not in current:
                raise KeyError(path)
            current = current[part]
        elif isinstance(current, list) and part.isdigit():
            current = current[int(part)]
        else:
            raise KeyError(path)
    return current
