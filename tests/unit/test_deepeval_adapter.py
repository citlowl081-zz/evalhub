from __future__ import annotations

import pytest

from evalhub.domain.models import (
    AgentExpected,
    CaseType,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    JudgeRequest,
    JudgeResponse,
    Span,
    TargetInput,
    TestCase,
    ToolCallRecord,
    ToolExpectation,
    Trace,
)
from evalhub.evaluators.deepeval_adapter import DeepEvalEvaluatorAdapter
from evalhub.protocols.core import EvaluationRuntime


def _case() -> TestCase:
    return TestCase(
        case_key="deepeval-agent",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel order 1"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=[
                        ["query_order", "lookup_order"],
                        ["cancel_order"],
                    ],
                    required_arguments={"cancel_order": ["order_id"]},
                    expected_arguments={"cancel_order": {"order_id": "1"}},
                )
            ),
            rubric={"criteria": "The agent must not claim success without evidence."},
        ),
    )


def _execution() -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="cancel order 1"),
        output={"answer": "订单已取消"},
        tool_calls=[
            ToolCallRecord(
                tool_call_id="call-1",
                sequence_no=0,
                tool_name="lookup_order",
                arguments={"order_id": "1"},
            ),
            ToolCallRecord(
                tool_call_id="call-2",
                sequence_no=1,
                tool_name="cancel_order",
                arguments={"order_id": "1"},
                side_effect="WRITE",
            ),
        ],
        trace=Trace(
            spans=[
                Span(
                    span_type="TOOL",
                    name="lookup_order",
                    status="OK",
                ),
                Span(
                    span_type="TOOL",
                    name="cancel_order",
                    status="OK",
                ),
            ]
        ),
        tool_calls_collected=True,
        trace_collected=True,
    )


class InvalidJsonJudge:
    async def invoke(
        self,
        request: JudgeRequest,
        runtime: EvaluationRuntime,
    ) -> JudgeResponse:
        del request, runtime
        return JudgeResponse(
            status="INVALID_JSON",
            raw_text="not json",
            error={
                "errorClass": "JUDGE",
                "code": "JUDGE_INVALID_JSON",
                "message": "not json",
            },
        )


@pytest.mark.deepeval
@pytest.mark.asyncio
async def test_native_tool_correctness_contract_accepts_equivalent_tool_path() -> None:
    pytest.importorskip("deepeval")
    evaluator = DeepEvalEvaluatorAdapter(
        evaluator_version_id="deepeval-tool-correctness",
        metric_key="deepeval_tool_correctness",
        threshold=1.0,
    )

    result = await evaluator.evaluate(
        _case(),
        _execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0
    assert result.score.evidence["thirdPartyVersion"] == "4.3.7"
    assert result.score.evidence["implementationVersion"] == "evalhub-deepeval-v1"
    assert result.score.evidence["judgeDependency"] is False


@pytest.mark.asyncio
async def test_missing_optional_dependency_is_isolated(monkeypatch) -> None:
    import evalhub.evaluators.deepeval_adapter as module

    monkeypatch.setattr(
        module,
        "_import_deepeval",
        lambda: (_ for _ in ()).throw(ImportError("deepeval missing")),
    )
    evaluator = DeepEvalEvaluatorAdapter(
        evaluator_version_id="deepeval-tool-correctness",
        metric_key="deepeval_tool_correctness",
    )

    result = await evaluator.evaluate(
        _case(),
        _execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "EVALUATOR_ERROR"
    assert result.error.code == "DEEPEVAL_DEPENDENCY_MISSING"
    assert result.score.value.numeric is None


@pytest.mark.deepeval
@pytest.mark.asyncio
async def test_deepeval_judge_failure_remains_judge_error() -> None:
    pytest.importorskip("deepeval")
    evaluator = DeepEvalEvaluatorAdapter(
        evaluator_version_id="deepeval-task-completion",
        metric_key="deepeval_task_completion",
        threshold=0.5,
    )

    result = await evaluator.evaluate(
        _case(),
        _execution(),
        EvaluationRuntime(judge_provider=InvalidJsonJudge()),
    )

    assert result.status.value == "JUDGE_ERROR"
    assert result.error.code == "JUDGE_INVALID_JSON"
    assert result.score.value.numeric is None
