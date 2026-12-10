from __future__ import annotations

import pytest

from evalhub.demos.agent import build_agent_demo
from evalhub.demos.rag import build_rag_demo
from evalhub.repositories.memory import InMemoryRepository


@pytest.mark.asyncio
async def test_rag_demo_is_real_deterministic_retrieval() -> None:
    repository = InMemoryRepository()
    runner, run = build_rag_demo(repository)

    await runner.run(run.id)
    summary = repository.get_summary(run.id)
    trial = repository.list_trials(run.id)[0]
    execution = repository.get_execution(trial.execution_result_id)

    assert summary.task_success_count == 4
    assert execution.retrieval is not None
    assert execution.retrieval.items
    assert execution.retrieval.items[0].rank == 1
    assert execution.retrieval.items[0].content


@pytest.mark.asyncio
async def test_agent_demo_covers_false_success_paths_and_environment_isolation() -> None:
    repository = InMemoryRepository()
    runner, run = build_agent_demo(repository)

    await runner.run(run.id)
    summary = repository.get_summary(run.id)
    trials = {trial.case_key: trial for trial in repository.list_trials(run.id)}
    false_success = repository.get_execution(trials["false-success"].execution_result_id)
    normal = repository.get_execution(trials["normal-completion"].execution_result_id)

    assert summary.total_trials == 6
    assert summary.task_success_count == 3
    assert summary.task_failure_count == 3
    assert false_success.output["answer"].startswith("refund created")
    assert false_success.environment_snapshot.state["orders"]["1"]["status"] == "active"
    assert normal.environment_snapshot.state["orders"]["1"]["status"] == "cancelled"
