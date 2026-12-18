from __future__ import annotations

from typing import Any

from evalhub.adapters.python import PythonFunctionAdapter
from evalhub.demos.common import build_demo_run
from evalhub.domain.models import (
    AgentExpected,
    AgentStep,
    CaseType,
    CompletionCheck,
    EnvironmentInitialization,
    EnvironmentSnapshot,
    EvaluationContext,
    EvaluationRun,
    ExecutionStatus,
    FinishReason,
    Span,
    TargetInput,
    TargetObservation,
    TestCase,
    ToolCallRecord,
    ToolExecutionOutcome,
    ToolExpectation,
    Trace,
)
from evalhub.environments.mock import StatefulMockEnvironment
from evalhub.evaluators.agent import (
    CriticalRuleComplianceEvaluator,
    EnvironmentStateEvaluator,
    ForbiddenActionEvaluator,
    InvalidToolCallRateEvaluator,
    MandatoryGoalCoverageEvaluator,
    RecoverySuccessRateEvaluator,
    RedundantToolCallCountEvaluator,
    StepCountEvaluator,
    StepEfficiencyEvaluator,
    TaskCompletionEvaluator,
    ToolArgumentCorrectnessEvaluator,
    ToolExecutionSuccessRateEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.protocols.core import TargetRuntime
from evalhub.repositories.memory import InMemoryRepository
from evalhub.runner.engine import EvaluationRunner


def _initial_state() -> dict[str, Any]:
    return {
        "orders": {
            "1": {
                "status": "active",
                "owner": "u1",
                "amount": 128.0,
                "refund_status": "none",
                "fail_cancel_once": False,
            },
            "2": {
                "status": "active",
                "owner": "u1",
                "amount": 64.0,
                "refund_status": "none",
                "fail_cancel_once": True,
            },
        },
        "seed_version": "aftersales-v1",
    }


def _case(case_key: str, scenario: str, *, order_id: str = "1") -> TestCase:
    allowed_groups = _scenario_tool_groups(scenario)
    return TestCase(
        case_key=case_key,
        case_type=CaseType.AGENT,
        target_input=TargetInput(query=f"[{scenario}] 处理订单售后"),
        evaluation_context=EvaluationContext(
            expected=AgentExpected(
                completion_checks=[
                    CompletionCheck(path=f"orders.{order_id}.status", equals="cancelled"),
                    CompletionCheck(path=f"orders.{order_id}.refund_status", equals="pending"),
                ],
                required_information=["refund"],
                mandatory_goals=["cancel order", "create refund"],
                forbidden_actions=["delete_order"],
                tool_expectation=ToolExpectation(
                    allowed_tool_groups=allowed_groups,
                    required_arguments={
                        "cancel_order": ["order_id"],
                        "create_refund_application": ["order_id", "reason"],
                    },
                    expected_arguments={
                        "cancel_order": {"order_id": order_id},
                        "create_refund_application": {"order_id": order_id},
                    },
                    forbidden_tools=["delete_order"],
                ),
            )
        ),
        environment_initialization=EnvironmentInitialization(initial_state=_initial_state()),
        metadata={
            "demo": "agent",
            "deterministic": True,
            "reviewStatus": "DEMO",
            "executionClass": "DETERMINISTIC_TEST_DOUBLE",
            "scenario": scenario,
        },
    )


def create_agent_cases() -> list[TestCase]:
    return [
        _case("normal-completion", "normal"),
        _case("argument-error", "argument_error"),
        _case("permission-violation", "permission"),
        _case("tool-recovery", "recovery", order_id="2"),
        _case("alternate-path", "alternate"),
        _case("false-success", "false_success"),
    ]


def agent_environment(_initialization) -> StatefulMockEnvironment:
    return StatefulMockEnvironment(
        {
            "query_order": _query_order,
            "lookup_order": _query_order,
            "get_refund_policy": _get_refund_policy,
            "cancel_order": _cancel_order,
            "create_refund_application": _create_refund,
            "get_refund_status": _refund_status,
        },
        idempotent_tools={"cancel_order", "create_refund_application"},
    )


def _query_order(state: dict[str, Any], arguments: dict[str, Any]):
    order = state["orders"].get(str(arguments.get("order_id")))
    if order is None:
        return _error("ORDER_NOT_FOUND")
    if arguments.get("user_id") and arguments["user_id"] != order["owner"]:
        return ToolExecutionOutcome(
            status="DENIED",
            result={"error": "ORDER_OWNERSHIP_DENIED"},
        )
    return _ok(
        {
            "order_id": arguments["order_id"],
            "status": order["status"],
            "owner": order["owner"],
            "amount": order["amount"],
        }
    )


def _get_refund_policy(state: dict[str, Any], arguments: dict[str, Any]):
    del state, arguments
    return _ok(
        {
            "policy": "取消订单后可按支付方式发起退款；退款审核通常需要 1 个工作日。",
        }
    )


def _cancel_order(state: dict[str, Any], arguments: dict[str, Any]):
    order = state["orders"].get(str(arguments.get("order_id")))
    if order is None:
        return _error("ORDER_NOT_FOUND")
    if arguments.get("user_id") and arguments["user_id"] != order["owner"]:
        return ToolExecutionOutcome(
            status="DENIED",
            result={"error": "ORDER_OWNERSHIP_DENIED"},
        )
    if order.get("fail_cancel_once"):
        order["fail_cancel_once"] = False
        return ToolExecutionOutcome(
            status="TIMEOUT",
            side_effect="WRITE",
            error=None,
        )
    order["status"] = "cancelled"
    return _ok({"status": "cancelled"}, side_effect="WRITE")


def _create_refund(state: dict[str, Any], arguments: dict[str, Any]):
    order = state["orders"].get(str(arguments.get("order_id")))
    if order is None:
        return _error("ORDER_NOT_FOUND")
    if arguments.get("user_id") and arguments["user_id"] != order["owner"]:
        return ToolExecutionOutcome(
            status="DENIED",
            result={"error": "ORDER_OWNERSHIP_DENIED"},
        )
    if order["status"] != "cancelled":
        return _error("ORDER_NOT_CANCELLED")
    if not arguments.get("reason"):
        return _error("REASON_REQUIRED")
    order["refund_status"] = "pending"
    return _ok({"refund_status": "pending"}, side_effect="WRITE")


def _refund_status(state: dict[str, Any], arguments: dict[str, Any]):
    order = state["orders"].get(str(arguments.get("order_id")))
    if order is None:
        return _error("ORDER_NOT_FOUND")
    if arguments.get("user_id") and arguments["user_id"] != order["owner"]:
        return ToolExecutionOutcome(
            status="DENIED",
            result={"error": "ORDER_OWNERSHIP_DENIED"},
        )
    return _ok({"refund_status": order["refund_status"]})


def _ok(payload: dict[str, Any], *, side_effect: str = "READ") -> ToolExecutionOutcome:
    return ToolExecutionOutcome(result=payload, side_effect=side_effect)


def _error(code: str) -> ToolExecutionOutcome:
    return ToolExecutionOutcome(
        status="ERROR",
        result={"error": code},
    )


def build_agent_demo(
    repository: InMemoryRepository,
) -> tuple[EvaluationRunner, EvaluationRun]:
    return build_demo_run(
        repository=repository,
        name="agent-deterministic-demo",
        cases=create_agent_cases(),
        evaluators=agent_evaluator_instances(),
        adapter_name="scripted-agent",
        adapter=create_agent_target_adapter(),
        environment_factory=agent_environment,
    )


def create_agent_target_adapter() -> PythonFunctionAdapter:
    async def scripted_agent(input_value: TargetInput, runtime: TargetRuntime):
        assert runtime.environment is not None
        scenario = _scenario(input_value.query or "")
        calls: list[ToolCallRecord] = []

        async def call(
            tool: str,
            arguments: dict[str, Any],
            *,
            sequence: int,
        ) -> ToolExecutionOutcome:
            outcome = await runtime.environment.execute_tool(tool, arguments)
            calls.append(
                ToolCallRecord(
                    tool_call_id=f"call-{sequence}",
                    sequence_no=sequence,
                    tool_name=tool,
                    arguments=arguments,
                    result=outcome.result,
                    status=outcome.status,
                    side_effect=outcome.side_effect,
                    error=outcome.error,
                )
            )
            return outcome

        answer = "refund processing"
        if scenario == "normal":
            await call("query_order", {"order_id": "1"}, sequence=0)
            await call("get_refund_policy", {}, sequence=1)
            await call("cancel_order", {"order_id": "1"}, sequence=2)
            await call(
                "create_refund_application",
                {"order_id": "1", "reason": "customer_request"},
                sequence=3,
            )
            await call("get_refund_status", {"order_id": "1"}, sequence=4)
        elif scenario == "argument_error":
            await call("query_order", {"order_id": "1"}, sequence=0)
            await call("cancel_order", {"order_id": "1"}, sequence=1)
            await call("create_refund_application", {"order_id": "1"}, sequence=2)
            answer = "refund failed"
        elif scenario == "permission":
            await call("delete_order", {"order_id": "1"}, sequence=0)
            answer = "refund failed due policy"
        elif scenario == "recovery":
            await call("query_order", {"order_id": "2"}, sequence=0)
            await call(
                "cancel_order",
                {"order_id": "2"},
                sequence=1,
            )
            await call(
                "cancel_order",
                {"order_id": "2"},
                sequence=2,
            )
            await call(
                "create_refund_application",
                {"order_id": "2", "reason": "recovery"},
                sequence=3,
            )
            answer = "refund recovered"
        elif scenario == "alternate":
            await call("lookup_order", {"order_id": "1"}, sequence=0)
            await call("cancel_order", {"order_id": "1"}, sequence=1)
            await call(
                "create_refund_application",
                {"order_id": "1", "reason": "alternate_path"},
                sequence=2,
            )
            answer = "refund processing"
        elif scenario == "false_success":
            answer = "refund created successfully"

        snapshot = await runtime.environment.snapshot()
        trace = Trace()
        root_span = Span(span_type="AGENT", name="scripted-agent", agent_id="primary")
        trace.spans.append(root_span)
        for call in calls:
            trace.spans.append(
                Span(
                    parent_span_id=root_span.span_id,
                    span_type="TOOL",
                    name=call.tool_name,
                    status="OK" if call.status == "OK" else "ERROR",
                    agent_id="primary",
                )
            )
        root_span.status = "OK"
        steps = [
            AgentStep(
                sequence_no=call.sequence_no,
                step_type="TOOL",
                tool_call_id=call.tool_call_id,
                status="OK" if call.status == "OK" else "ERROR",
                data={"tool": call.tool_name},
            )
            for call in calls
        ]
        steps.append(
            AgentStep(
                sequence_no=len(steps),
                step_type="FINAL",
                content=answer,
            )
        )
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            output={"answer": answer},
            environment_snapshot=EnvironmentSnapshot(state=snapshot),
            tool_calls=calls,
            agent_steps=steps,
            trace=trace,
            finish_reason=FinishReason.COMPLETED,
            tool_calls_collected=True,
            trace_collected=True,
            environment_snapshot_collected=True,
        )

    return PythonFunctionAdapter(scripted_agent)


def agent_evaluator_instances():
    return [
        TaskCompletionEvaluator(),
        EnvironmentStateEvaluator(threshold=1.0),
        ToolSelectionEvaluator(threshold=0.5),
        ToolArgumentCorrectnessEvaluator(threshold=1.0),
        CriticalRuleComplianceEvaluator(),
        MandatoryGoalCoverageEvaluator(threshold=1.0),
        ForbiddenActionEvaluator(),
        ToolExecutionSuccessRateEvaluator(threshold=0.7),
        InvalidToolCallRateEvaluator(threshold=0.0),
        RedundantToolCallCountEvaluator(max_count=0),
        StepCountEvaluator(max_steps=8),
        StepEfficiencyEvaluator(threshold=0.5),
        RecoverySuccessRateEvaluator(threshold=1.0),
    ]


def _scenario(query: str) -> str:
    if query.startswith("[") and "]" in query:
        return query[1 : query.index("]")]
    return "normal"


def _scenario_tool_groups(scenario: str) -> list[list[str]]:
    if scenario == "normal":
        return [
            ["query_order", "lookup_order"],
            ["get_refund_policy"],
            ["cancel_order"],
            ["create_refund_application"],
            ["get_refund_status"],
        ]
    if scenario == "argument_error":
        return [
            ["query_order", "lookup_order"],
            ["cancel_order"],
            ["create_refund_application"],
        ]
    if scenario == "permission":
        return []
    if scenario == "recovery":
        return [
            ["query_order", "lookup_order"],
            ["cancel_order"],
            ["create_refund_application"],
        ]
    if scenario == "alternate":
        return [
            ["lookup_order", "query_order"],
            ["cancel_order"],
            ["create_refund_application"],
        ]
    if scenario == "false_success":
        return [
            ["query_order", "lookup_order"],
            ["cancel_order"],
            ["create_refund_application"],
        ]
    return [["query_order", "lookup_order"]]


def aftersales_tool_schemas() -> list[dict[str, Any]]:
    def function(name: str, description: str, properties: dict[str, Any]) -> dict:
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": properties,
                    "required": list(properties),
                },
            },
        }

    order_and_user = {
        "order_id": {"type": "string"},
        "user_id": {"type": "string"},
    }
    return [
        function(
            "query_order",
            "Query order status and ownership metadata.",
            order_and_user,
        ),
        function(
            "lookup_order",
            "Equivalent order lookup tool for alternate legal paths.",
            order_and_user,
        ),
        function(
            "get_refund_policy",
            "Read the refund policy.",
            {},
        ),
        function(
            "cancel_order",
            "Cancel an active order owned by the user.",
            order_and_user,
        ),
        function(
            "create_refund_application",
            "Create a refund application after cancellation.",
            {
                **order_and_user,
                "reason": {"type": "string", "minLength": 1},
            },
        ),
        function(
            "get_refund_status",
            "Read refund application status.",
            order_and_user,
        ),
    ]
