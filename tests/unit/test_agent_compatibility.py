from __future__ import annotations

from evalhub.config import Settings
from evalhub.domain.models import (
    AgentExpected,
    BenchmarkVersion,
    Capability,
    CaseType,
    DatasetVersion,
    EvaluationContext,
    EvaluatorVersion,
    TargetInput,
    TargetVersion,
    TestCase,
)
from evalhub.repositories.memory import InMemoryRepository
from evalhub.services.evalhub import EvalHubService


def _fixture() -> tuple[EvalHubService, str, str, str]:
    repository = InMemoryRepository()
    case = TestCase(
        case_key="agent",
        case_type=CaseType.AGENT,
        target_input=TargetInput(query="cancel"),
        evaluation_context=EvaluationContext(expected=AgentExpected()),
    )
    dataset = DatasetVersion(version=1, cases=[case])
    evaluator = EvaluatorVersion(
        name="tool_selection",
        applies_to={CaseType.AGENT},
        required_fields={
            "execution.toolCalls",
            "case.evaluationContext.expected.toolExpectation",
        },
        config={"threshold": 0.5},
    )
    benchmark = BenchmarkVersion(
        version=1,
        dataset_version_id=dataset.id,
        evaluator_version_ids=[evaluator.id],
    )
    target = TargetVersion(
        version=1,
        adapter_name="external-agent",
        capabilities=set(),
        adapter_config={"provides_environment_snapshot": True},
    )
    repository.save_dataset(dataset)
    repository.save_benchmark(benchmark)
    repository.save_evaluator(evaluator)
    repository.save_target(target)
    service = EvalHubService(repository, settings=Settings())
    return service, benchmark.id, target.id, evaluator.id


def test_agent_compatibility_rejects_fabricated_tool_evidence_for_black_box() -> None:
    service, benchmark_id, target_id, evaluator_id = _fixture()

    result = service.agent_compatibility(
        benchmark_version_id=benchmark_id,
        target_version_id=target_id,
        evaluator_version_ids=[evaluator_id],
    )

    assert result["availableMetrics"] == []
    assert result["incompatibleMetrics"][0]["evaluatorVersionId"] == evaluator_id
    assert "execution.toolCalls" in result["incompatibleMetrics"][0]["requiredFields"][0]


def test_agent_compatibility_accepts_explicit_white_box_capability() -> None:
    service, benchmark_id, target_id, evaluator_id = _fixture()
    target = service.repository.get_target(target_id)
    service.repository.save_target(
        target.model_copy(update={"capabilities": {Capability.TOOLS, Capability.TRACE}})
    )

    result = service.agent_compatibility(
        benchmark_version_id=benchmark_id,
        target_version_id=target.id,
        evaluator_version_ids=[evaluator_id],
    )

    assert result["incompatibleMetrics"] == []
    assert result["availableMetrics"][0]["name"] == "tool_selection"


def test_customs_gateway_exposes_the_environment_snapshot_it_collects() -> None:
    service, benchmark_id, target_id, _evaluator_id = _fixture()
    evaluator = EvaluatorVersion(
        name="task_completion",
        applies_to={CaseType.AGENT},
        required_fields={"execution.environmentSnapshot.state"},
    )
    service.repository.save_evaluator(evaluator)
    target = service.repository.get_target(target_id)
    service.repository.save_target(
        target.model_copy(
            update={
                "adapter_name": "customs-gateway",
                "adapter_config": {"agent_execution_mode": "SANDBOX"},
                "capabilities": {Capability.TOOLS, Capability.TRACE},
            }
        )
    )

    result = service.agent_compatibility(
        benchmark_version_id=benchmark_id,
        target_version_id=target.id,
        evaluator_version_ids=[evaluator.id],
    )

    assert result["incompatibleMetrics"] == []
    assert result["availableMetrics"][0]["name"] == "task_completion"


def test_agent_http_target_requires_explicit_isolated_execution_mode() -> None:
    service, benchmark_id, target_id, evaluator_id = _fixture()
    target = service.repository.get_target(target_id)
    service.repository.save_target(
        TargetVersion(
            id=target.id,
            target_id=target.target_id,
            version=1,
            adapter_name="configurable-http",
            adapter_config={
                "endpoint": "https://agent.example/run",
                "provides_environment_snapshot": True,
            },
            capabilities={Capability.TOOLS, Capability.TRACE},
        )
    )

    result = service.agent_compatibility(
        benchmark_version_id=benchmark_id,
        target_version_id=target.id,
        evaluator_version_ids=[evaluator_id],
    )

    assert any(
        "MOCK/TEST/SANDBOX" in reason
        for reason in result["incompatibleMetrics"][0]["reasons"]
    )
