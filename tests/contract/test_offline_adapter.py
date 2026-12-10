from __future__ import annotations

import pytest

from evalhub.adapters.offline import OfflineResultAdapter
from evalhub.domain.models import (
    ExecutionStatus,
    TargetInput,
    TargetObservation,
    TargetVersion,
    content_hash,
)
from evalhub.protocols.core import TargetExecutionRequest, TargetRuntime


@pytest.mark.asyncio
async def test_offline_adapter_replays_observation_by_target_input_hash() -> None:
    target_input = TargetInput(query="hello")
    observation = TargetObservation(
        status=ExecutionStatus.SUCCEEDED,
        output={"answer": "hello"},
    )
    adapter = OfflineResultAdapter(
        {
            content_hash(target_input.model_dump(mode="json")): observation,
        }
    )
    request = TargetExecutionRequest(
        run_id="run",
        trial_id="trial",
        attempt_id="attempt",
        target_version=TargetVersion(version=1, adapter_name=adapter.name),
        target_input=target_input,
    )

    result = await adapter.execute(request, TargetRuntime())

    assert result == observation
