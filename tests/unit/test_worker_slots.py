from __future__ import annotations

from contextlib import contextmanager

from evalhub.domain.models import (
    EvaluationRun,
    ExperimentSpec,
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
    RunSpec,
    TargetVersion,
)
from evalhub.worker.tasks import _execution_slots


class SlotRepository:
    def __init__(self) -> None:
        self.keys: list[tuple[str, int]] = []
        target = TargetVersion(
            version=1,
            adapter_name="openai-compatible-agent",
            adapter_config={"target_provider_version_id": "provider-1"},
            capabilities={"TOOLS"},
        )
        provider = ModelProviderVersion(
            id="provider-1",
            version=1,
            name="agent-target",
            purpose=ModelProviderPurpose.TARGET,
            base_url="https://model.example/v1",
            model_id="agent-model",
            secret_ref="env://AGENT_KEY",
            allowed_hosts={"model.example"},
            max_concurrency=2,
            capabilities={ModelProviderCapability.CHAT},
        )
        run = EvaluationRun(
            spec=RunSpec(
                name="slots",
                dataset_version_id="dataset-1",
                benchmark_version_id="benchmark-1",
                target_version_id=target.id,
                evaluator_version_ids=["eval-1"],
                experiment=ExperimentSpec(name="slots"),
                max_concurrency=3,
            )
        )
        self.run = run
        self.target = target
        self.provider = provider

    def get_run(self, run_id: str) -> EvaluationRun:
        assert run_id == self.run.id
        return self.run

    def get_target(self, target_version_id: str) -> TargetVersion:
        assert target_version_id == self.target.id
        return self.target

    def get_model_provider_version(self, provider_id: str):
        assert provider_id == self.provider.id
        return self.provider

    @contextmanager
    def resource_slot(self, *, key: str, limit: int):
        self.keys.append((key, limit))
        yield True


def test_execution_slots_include_target_provider_and_trial() -> None:
    repository = SlotRepository()

    with _execution_slots(
        repository,
        repository.run.id,
        trial_id="trial-1",
        acquire_target=True,
    ) as acquired:
        assert acquired is True

    assert repository.keys == [
        ("trial:trial-1", 1),
        (f"run:{repository.run.id}", 3),
        ("target-provider:provider-1", 2),
    ]


def test_rescore_slots_skip_target_provider_but_keep_trial() -> None:
    repository = SlotRepository()

    with _execution_slots(
        repository,
        repository.run.id,
        trial_id="trial-1",
        acquire_target=False,
    ) as acquired:
        assert acquired is True

    assert repository.keys == [
        ("trial:trial-1", 1),
        (f"run:{repository.run.id}", 3),
    ]
