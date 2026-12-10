from __future__ import annotations

import pytest

from evalhub.domain.models import ToolExecutionOutcome
from evalhub.environments.mock import StatefulMockEnvironment


@pytest.mark.asyncio
async def test_tool_write_with_same_idempotency_key_is_not_repeated() -> None:
    def increment(state, arguments):
        del arguments
        state["count"] += 1
        return ToolExecutionOutcome(
            result={"count": state["count"]},
            side_effect="WRITE",
        )

    environment = StatefulMockEnvironment({"increment": increment})
    await environment.initialize({"initialState": {"count": 0}})

    first = await environment.execute_tool(
        "increment", {"_idempotency_key": "write-1"}
    )
    second = await environment.execute_tool(
        "increment", {"_idempotency_key": "write-1"}
    )
    state = await environment.snapshot()

    assert first.result == {"count": 1}
    assert second.result == {"count": 1}
    assert state["count"] == 1
