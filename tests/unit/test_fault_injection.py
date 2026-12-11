from __future__ import annotations

import pytest

from evalhub.domain.models import FaultInjection
from evalhub.environments.mock import StatefulMockEnvironment


async def _environment(*faults: FaultInjection) -> StatefulMockEnvironment:
    def cancel(state, arguments):
        state["cancelled"] = int(state.get("cancelled", 0)) + 1
        return {
            "result": {"cancelled": True},
            "status": "OK",
            "side_effect": "WRITE",
        }

    environment = StatefulMockEnvironment(
        {"cancel": cancel},
        idempotent_tools={"cancel"},
    )
    await environment.initialize(
        {
            "initialState": {"cancelled": 0},
            "faultInjection": [fault.model_dump(mode="json") for fault in faults],
        }
    )
    return environment


@pytest.mark.asyncio
async def test_transient_fault_only_affects_configured_agent_call() -> None:
    environment = await _environment(
        FaultInjection(tool_name="cancel", fault_type="TIMEOUT", times=1)
    )

    first = await environment.execute_tool("cancel", {"order_id": "1"})
    second = await environment.execute_tool("cancel", {"order_id": "1"})

    assert first.status == "TIMEOUT"
    assert second.status == "OK"
    assert (await environment.snapshot())["cancelled"] == 1


@pytest.mark.asyncio
async def test_lost_write_response_preserves_side_effect_and_idempotency() -> None:
    environment = await _environment(
        FaultInjection(
            tool_name="cancel",
            fault_type="WRITE_SUCCEEDED_RESPONSE_LOST",
            times=1,
        )
    )

    lost = await environment.execute_tool(
        "cancel",
        {"order_id": "1"},
    )
    replay = await environment.execute_tool(
        "cancel",
        {"order_id": "1"},
    )

    assert lost.status == "TIMEOUT"
    assert replay.status == "OK"
    assert replay.result == {"cancelled": True}
    assert (await environment.snapshot())["cancelled"] == 1
