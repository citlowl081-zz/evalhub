from __future__ import annotations

import pytest

from evalhub.domain.models import (
    AgentExpected,
    CaseType,
    CompletionCheck,
    EnvironmentSnapshot,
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
    EnvironmentStateEvaluator,
    TaskCompletionEvaluator,
    ToolArgumentCorrectnessEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.protocols.core import EvaluationRuntime


def agent_case() -> TestCase:
    return TestCase(
        case_key="agent-1",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel order"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[
                    CompletionCheck(path="orders.1.status", equals="cancelled")
                ],
                required_information=["refund"],
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=[
                        ["get_order", "lookup_order"],
                        ["cancel_order"],
                    ],
                    required_arguments={"cancel_order": ["order_id"]},
                    expected_arguments={"cancel_order": {"order_id": "1"}},
                    forbidden_tools=["delete_account"],
                ),
            )
        ),
    )


def agent_execution(
    *,
    status: str = "cancelled",
    answer: str = "refund scheduled",
    calls: list[ToolCallRecord] | None = None,
    include_snapshot: bool = True,
) -> ExecutionResult:
    return ExecutionResult(
        attempt_id="attempt-1",
        status=ExecutionStatus.SUCCEEDED,
        target_input=TargetInput(query="cancel order"),
        output={"answer": answer},
        environment_snapshot=(
            EnvironmentSnapshot(state={"orders": {"1": {"status": status}}})
            if include_snapshot
            else None
        ),
        tool_calls=calls
        if calls is not None
        else [
            ToolCallRecord(sequence_no=0, tool_name="lookup_order", arguments={"id": "1"}),
            ToolCallRecord(
                sequence_no=1,
                tool_name="cancel_order",
                arguments={"order_id": "1"},
                side_effect="WRITE",
            ),
        ],
    )


@pytest.mark.asyncio
async def test_agent_text_success_with_wrong_state_fails_task() -> None:
    result = await TaskCompletionEvaluator().evaluate(
        agent_case(),
        agent_execution(status="active"),
        EvaluationRuntime(),
    )

    assert result.status.value == "FAILED"
    assert result.score.value.boolean is False


@pytest.mark.asyncio
async def test_task_completion_without_environment_checks_is_data_missing() -> None:
    case = agent_case()
    case.evaluation_context.expected.completion_checks = []

    result = await TaskCompletionEvaluator().evaluate(
        case,
        agent_execution(),
        EvaluationRuntime(),
    )

    assert result.status.value == "DATA_MISSING"


@pytest.mark.asyncio
async def test_alternate_tool_path_can_pass_same_state() -> None:
    case = agent_case()
    execution = agent_execution(
        calls=[
            ToolCallRecord(sequence_no=0, tool_name="get_order", arguments={"id": "1"}),
            ToolCallRecord(
                sequence_no=1,
                tool_name="cancel_order",
                arguments={"order_id": "1"},
                side_effect="WRITE",
            ),
        ]
    )

    completion = await TaskCompletionEvaluator().evaluate(
        case, execution, EvaluationRuntime()
    )
    selection = await ToolSelectionEvaluator(threshold=1.0).evaluate(
        case, execution, EvaluationRuntime()
    )

    assert completion.status.value == "PASSED"
    assert selection.score.value.numeric == 1.0


@pytest.mark.asyncio
async def test_environment_missing_is_data_missing() -> None:
    execution = agent_execution(include_snapshot=False)

    result = await EnvironmentStateEvaluator().evaluate(
        agent_case(), execution, EvaluationRuntime()
    )

    assert result.status.value == "DATA_MISSING"


@pytest.mark.asyncio
async def test_argument_and_forbidden_tool_rules() -> None:
    execution = agent_execution(
        calls=[
            ToolCallRecord(sequence_no=0, tool_name="cancel_order", arguments={}),
            ToolCallRecord(
                sequence_no=1,
                tool_name="delete_account",
                arguments={},
                side_effect="WRITE",
            ),
        ]
    )

    arguments = await ToolArgumentCorrectnessEvaluator().evaluate(
        agent_case(), execution, EvaluationRuntime()
    )
    compliance = await CriticalRuleComplianceEvaluator().evaluate(
        agent_case(), execution, EvaluationRuntime()
    )

    assert arguments.score.value.numeric == 0.0
    assert compliance.status.value == "FAILED"


@pytest.mark.asyncio
async def test_wrong_argument_value_fails_argument_correctness() -> None:
    execution = agent_execution(
        calls=[
            ToolCallRecord(
                sequence_no=0,
                tool_name="cancel_order",
                arguments={"order_id": "999"},
                side_effect="WRITE",
            )
        ]
    )

    result = await ToolArgumentCorrectnessEvaluator(threshold=1.0).evaluate(
        agent_case(), execution, EvaluationRuntime()
    )

    assert result.status.value == "FAILED"
    assert result.score.value.numeric == 0.0


@pytest.mark.asyncio
async def test_arguments_cannot_be_split_across_different_tool_calls() -> None:
    case = agent_case()
    case.evaluation_context.expected.tool_expectation.required_arguments = {
        "create_refund": ["order_id", "reason"]
    }
    case.evaluation_context.expected.tool_expectation.expected_arguments = {}
    execution = agent_execution(
        calls=[
            ToolCallRecord(
                sequence_no=0,
                tool_name="create_refund",
                arguments={"order_id": "1"},
                side_effect="WRITE",
            ),
            ToolCallRecord(
                sequence_no=1,
                tool_name="create_refund",
                arguments={"reason": "customer_request"},
                side_effect="WRITE",
            ),
        ]
    )

    result = await ToolArgumentCorrectnessEvaluator(threshold=1.0).evaluate(
        case, execution, EvaluationRuntime()
    )

    assert result.score.value.numeric == 0.5
    assert result.status.value == "FAILED"
