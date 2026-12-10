from __future__ import annotations

from evalhub.domain.models import (
    ComparabilityResult,
    EvaluationBatch,
    RunSpec,
)


def compare_runs(left: RunSpec, right: RunSpec) -> ComparabilityResult:
    left_factors = left.manifest
    right_factors = right.manifest
    required = left.experiment.required_equal | right.experiment.required_equal
    allowed = left.experiment.allowed_changes | right.experiment.allowed_changes
    common = left_factors.keys() & right_factors.keys()
    asymmetric = (left_factors.keys() | right_factors.keys()) - common
    missing = sorted((required - common) | (asymmetric - allowed))
    changed = {
        factor
        for factor in common
        if left_factors[factor] != right_factors[factor]
    }
    undeclared = sorted(changed - allowed)
    declared_changes = sorted(
        factor
        for factor in left_factors.keys() | right_factors.keys()
        if left_factors.get(factor) != right_factors.get(factor) and factor in allowed
    )
    comparable = not missing and not undeclared
    return ComparabilityResult(
        comparable=comparable,
        allowed_changes=declared_changes,
        undeclared_changes=undeclared,
        missing_factors=missing,
        reason=(
            "runs share required controls and differ only in declared variables"
            if comparable
            else "runs contain missing controls or undeclared changes"
        ),
    )


def compare_batches(left: EvaluationBatch, right: EvaluationBatch) -> ComparabilityResult:
    if left.execution_result_id != right.execution_result_id:
        return ComparabilityResult(
            comparable=False,
            reason="rescoring batches reference different ExecutionResult rows",
        )
    changes = []
    if left.evaluator_version_ids != right.evaluator_version_ids:
        changes.append("evaluator_version_ids")
    if left.judge_config_version_ids != right.judge_config_version_ids:
        changes.append("judge_config_version_ids")
    return ComparabilityResult(
        comparable=True,
        allowed_changes=changes,
        reason="batches use the same ExecutionResult and only change scoring configuration",
    )
