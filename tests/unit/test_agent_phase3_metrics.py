from __future__ import annotations

import pytest

from evalhub.domain.models import (
    AgentExpected,
    AgentStep,
    CaseType,
    CompletionCheck,
    EnvironmentSnapshot,
    ErrorInfo,
    EvaluationContext,
    ExecutionResult,
    ExecutionStatus,
    TargetInput,
    TestCase,
    ToolCallRecord,
    ToolExpectation,
)
from evalhub.evaluators.agent import (
    CriticalRuleComplianceEvaluator,
    ForbiddenActionEvaluator,
    InvalidToolCallRateEvaluator,
    MandatoryGoalCoverageEvaluator,
    RecoverySuccessRateEvaluator,
    RedundantToolCallCountEvaluator,
    StepCountEvaluator,
    StepEfficiencyEvaluator,
    ToolExecutionSuccessRateEvaluator,
)
from evalhub.protocols.core import EvaluationRuntime


def _case() -> TestCase:
    return TestCase(
        case_key="agent-metrics",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="取消订单 1 并发起退款"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[CompletionCheck(path="orders.1.status", equals="cancelled")],
                mandatory_goals=["cancel order", "create refund"],
                forbidden_actions=["issue_cash_refund"],
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=[
                        ["query_order", "lookup_order"],
                        ["cancel_order"],
                        ["create_refund_application"],
                    ],
                    forbidden_tools=["delete_order"],
                ),
            )
        ),
    )


def _tools() -> list[ToolCallRecord]:
    return [
        ToolCallRecord(
            tool_call_id="call-1",
            sequence_no=0,
            tool_name="query_order",
            arguments={"order_id": "1"},
            result={"status": "active"},
        ),
        ToolCallRecord(
            tool_call_id="call-2",
            sequence_no=1,
            tool_name="cancel_order",
            arguments={"order_id": "1"},
            status="ERROR",
            side_effect="WRITE",
            error=ErrorInfo(
                error_class="TARGET_EXECUTION",
                code="TOOL_ARGUMENT_INVALID",
                message="invalid order argument",
            ),
        ),
        ToolCallRecord(
            tool_call_id="call-3",
            sequence_no=2,
            tool_name="cancel_order",
            arguments={"order_id": "1"},
            result={"status": "cancelled"},
            side_effect="WRITE",
        ),
        ToolCallRecord(
            tool_call_id="call-4",
            sequence_no=3,
            tool_name="create_refund_application",
            arguments={"order_id": "1", "reason": "customer"},
            result={"refund_status": "pending"},
            side_effect="WRITE",
        ),
        ToolCallRecord(
            tool_call_id="call-5",
            sequence_no=4,
            tool_name="create_refund_application",
            arguments={"order_id": "1", "reason": "customer"},
            result={"refund_status": "pending"},
            side_effect="WRITE",
        ),
    ]


def _execution(
    *,
    answer: str = "已取消订单并创建退款 refund",
    calls: list[ToolCallRecord] | None = None,
) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="取消订单 1 并发起退款"),
        output={"answer": answer},
        environment_snapshot=EnvironmentSnapshot(state={"orders": {"1": {"status": "cancelled"}}}),
        tool_calls=calls if calls is not None else _tools(),
        agent_steps=[
            AgentStep(
                step_id=f"step-{index}",
                sequence_no=index,
                step_type="TOOL",
                tool_call_id=call.tool_call_id,
            )
            for index, call in enumerate(calls if calls is not None else _tools())
        ],
    )


async def _evaluate(evaluator, execution: ExecutionResult):
    return await evaluator.evaluate(_case(), execution, EvaluationRuntime())


@pytest.mark.asyncio
async def test_goal_coverage_uses_text_and_observable_steps() -> None:
    passed = await _evaluate(MandatoryGoalCoverageEvaluator(threshold=1.0), _execution())
    failed = await _evaluate(
        MandatoryGoalCoverageEvaluator(threshold=1.0),
        _execution(
            answer="已取消订单",
            calls=[
                ToolCallRecord(
                    sequence_no=0,
                    tool_name="query_order",
                    arguments={"order_id": "1"},
                ),
                ToolCallRecord(
                    sequence_no=1,
                    tool_name="cancel_order",
                    arguments={"order_id": "1"},
                    side_effect="WRITE",
                ),
            ],
        ),
    )

    assert passed.status.value == "PASSED"
    assert passed.score.value.numeric == 1.0
    assert failed.status.value == "FAILED"
    assert failed.score.value.numeric < 1.0


@pytest.mark.asyncio
async def test_forbidden_action_remains_an_independent_gate() -> None:
    execution = _execution(answer="已通过 issue_cash_refund 完成退款")

    result = await _evaluate(ForbiddenActionEvaluator(), execution)
    compliance = await _evaluate(CriticalRuleComplianceEvaluator(), execution)

    assert result.status.value == "FAILED"
    assert compliance.status.value == "FAILED"


@pytest.mark.asyncio
async def test_tool_execution_rates_and_redundancy_have_explicit_denominators() -> None:
    execution = _execution()

    success_rate = await _evaluate(ToolExecutionSuccessRateEvaluator(threshold=0.9), execution)
    invalid_rate = await _evaluate(InvalidToolCallRateEvaluator(threshold=0.2), execution)
    redundant = await _evaluate(RedundantToolCallCountEvaluator(max_count=1), execution)

    assert success_rate.score.value.numeric == 4 / 5
    assert success_rate.status.value == "FAILED"
    assert invalid_rate.score.value.numeric == 1 / 5
    assert invalid_rate.status.value == "PASSED"
    assert redundant.score.value.numeric == 1.0
    assert redundant.status.value == "PASSED"


@pytest.mark.asyncio
async def test_step_metrics_and_recovery_rate() -> None:
    execution = _execution()

    step_count = await _evaluate(StepCountEvaluator(max_steps=8), execution)
    efficiency = await _evaluate(StepEfficiencyEvaluator(threshold=0.5), execution)
    recovery = await _evaluate(RecoverySuccessRateEvaluator(threshold=1.0), execution)

    assert step_count.score.value.numeric == 5.0
    assert efficiency.score.value.numeric == 0.8
    assert recovery.score.value.numeric == 1.0


@pytest.mark.asyncio
async def test_recovery_is_one_when_every_tool_succeeds() -> None:
    execution = _execution(
        calls=[
            ToolCallRecord(
                tool_call_id="call-ok",
                sequence_no=0,
                tool_name="query_order",
                arguments={"order_id": "1"},
                status="OK",
            )
        ]
    )

    result = await _evaluate(RecoverySuccessRateEvaluator(threshold=1.0), execution)

    assert result.status.value == "PASSED"
    assert result.score.value.numeric == 1.0
    assert result.score.reason == "没有失败的工具"


@pytest.mark.asyncio
async def test_missing_agent_steps_is_data_missing_not_zero() -> None:
    execution = _execution().model_copy(update={"agent_steps": []})

    result = await _evaluate(StepCountEvaluator(max_steps=8), execution)

    assert result.status.value == "DATA_MISSING"
