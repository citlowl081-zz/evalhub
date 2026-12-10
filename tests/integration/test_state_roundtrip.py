from __future__ import annotations

import pytest

from evalhub.demos.rag import build_rag_demo
from evalhub.repositories.memory import InMemoryRepository


@pytest.mark.asyncio
async def test_repository_state_round_trip_preserves_execution_and_scores() -> None:
    repository = InMemoryRepository()
    runner, run = build_rag_demo(repository)
    await runner.run(run.id)

    restored = InMemoryRepository.load_state(repository.dump_state())

    original_trials = repository.list_trials(run.id)
    restored_trials = restored.list_trials(run.id)
    assert restored.get_run(run.id) == repository.get_run(run.id)
    assert restored.get_summary(run.id) == repository.get_summary(run.id)
    assert restored_trials == original_trials
    for trial in original_trials:
        assert restored.get_execution(trial.execution_result_id) == repository.get_execution(
            trial.execution_result_id
        )
        assert restored.list_results(trial.evaluation_batch_id) == repository.list_results(
            trial.evaluation_batch_id
        )
