from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from evalhub.adapters.http import (
    ConfigurableHTTPAdapter,
    EndpointPolicy,
    effective_allowed_hosts,
)
from evalhub.config import Settings, settings
from evalhub.demos.agent import (
    agent_environment,
    agent_evaluator_instances,
    create_agent_target_adapter,
)
from evalhub.demos.rag import create_rag_target_adapter, rag_evaluator_instances
from evalhub.domain.models import CaseType, EvaluatorVersion
from evalhub.evaluators.agent import (
    CriticalRuleComplianceEvaluator,
    EnvironmentStateEvaluator,
    TaskCompletionEvaluator,
    ToolArgumentCorrectnessEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.evaluators.common import ExactMatchEvaluator, JSONSchemaEvaluator
from evalhub.evaluators.rag import (
    MRREvaluator,
    NDCGAtKEvaluator,
    PrecisionAtKEvaluator,
    RecallAtKEvaluator,
)
from evalhub.persistence.postgres import PostgresRepository
from evalhub.runner.engine import EvaluationRunner, RunnerConfig
from evalhub.secrets import EnvSecretResolver


def builtin_evaluators(project_id: str) -> list[EvaluatorVersion]:
    specs = [
        (
            "recall_at_k",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": 3, "level": "chunk", "threshold": 0.5},
        ),
        (
            "precision_at_k",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": 3, "level": "chunk", "threshold": 0.2},
        ),
        (
            "mrr",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": 3, "level": "chunk", "threshold": 0.5},
        ),
        (
            "ndcg_at_k",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": 3, "level": "chunk", "threshold": 0.5},
        ),
        (
            "task_completion",
            {CaseType.AGENT},
            {
                "execution.environmentSnapshot.state",
                "case.evaluationContext.expected.completionChecks",
            },
            {},
        ),
        (
            "environment_state",
            {CaseType.AGENT},
            {
                "execution.environmentSnapshot.state",
                "case.evaluationContext.expected.completionChecks",
            },
            {"threshold": 1.0},
        ),
        (
            "tool_selection",
            {CaseType.AGENT},
            {
                "execution.toolCalls",
                "case.evaluationContext.expected.toolExpectation",
            },
            {"threshold": 0.5},
        ),
        (
            "tool_argument_correctness",
            {CaseType.AGENT},
            {
                "execution.toolCalls",
                "case.evaluationContext.expected.toolExpectation",
            },
            {"threshold": 1.0},
        ),
        (
            "critical_rule_compliance",
            {CaseType.AGENT},
            {
                "execution.toolCalls",
                "execution.environmentSnapshot.state",
                "case.evaluationContext.expected.toolExpectation",
            },
            {},
        ),
        (
            "exact_match",
            {CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            {"execution.output", "case.evaluationContext.expected"},
            {},
        ),
        (
            "json_schema",
            {CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            {"execution.output"},
            {"schema": {"type": "object"}},
        ),
    ]
    return [
        EvaluatorVersion(
            id=str(uuid5(NAMESPACE_URL, f"evalhub:{project_id}:{name}:1")),
            name=name,
            version=1,
            applies_to=applies_to,
            required_fields=required_fields,
            config=config,
        )
        for name, applies_to, required_fields, config in specs
    ]


def evaluator_from_version(version: EvaluatorVersion):
    config = version.config
    name = version.name
    if name == "recall_at_k":
        return RecallAtKEvaluator(**config)
    if name == "precision_at_k":
        return PrecisionAtKEvaluator(**config)
    if name == "mrr":
        return MRREvaluator(**config)
    if name == "ndcg_at_k":
        return NDCGAtKEvaluator(**config)
    if name == "task_completion":
        return TaskCompletionEvaluator(**config)
    if name == "environment_state":
        return EnvironmentStateEvaluator(**config)
    if name == "tool_selection":
        return ToolSelectionEvaluator(**config)
    if name == "tool_argument_correctness":
        return ToolArgumentCorrectnessEvaluator(**config)
    if name == "critical_rule_compliance":
        return CriticalRuleComplianceEvaluator(**config)
    if name == "exact_match":
        return ExactMatchEvaluator(**config)
    if name == "json_schema":
        return JSONSchemaEvaluator(**config)
    raise ValueError(f"unknown builtin evaluator {name!r}")


def create_worker_runner(
    repository: PostgresRepository,
    run_id: str,
    *,
    worker_id: str,
    app_settings: Settings = settings,
) -> EvaluationRunner:
    run = repository.get_run(run_id)
    target_version = repository.get_target(run.spec.target_version_id)
    secret_resolver = EnvSecretResolver()
    environment_factory = None
    if target_version.adapter_name == "deterministic-bm25-rag":
        adapter = create_rag_target_adapter()
        evaluator_instances = rag_evaluator_instances()
    elif target_version.adapter_name == "scripted-agent":
        adapter = create_agent_target_adapter()
        evaluator_instances = agent_evaluator_instances()
        environment_factory = agent_environment
    elif target_version.adapter_name == "configurable-http":
        allowed_hosts = effective_allowed_hosts(
            target_version.adapter_config.get("allowed_hosts", []),
            app_settings.allowed_target_hosts,
        )
        adapter = ConfigurableHTTPAdapter(
            policy=EndpointPolicy(
                allowed_hosts=allowed_hosts,
                allow_private_networks=app_settings.allow_private_targets,
            ),
            secret_resolver=secret_resolver,
        )
        evaluator_instances = [
            evaluator_from_version(repository.get_evaluator(evaluator_id))
            for evaluator_id in run.spec.evaluator_version_ids
        ]
    else:
        raise ValueError(f"unsupported adapter {target_version.adapter_name!r}")
    evaluators = {item.version.id: item for item in evaluator_instances}
    for evaluator_id in run.spec.evaluator_version_ids:
        if evaluator_id not in evaluators:
            evaluators[evaluator_id] = evaluator_from_version(
                repository.get_evaluator(evaluator_id)
            )
    return EvaluationRunner(
        repository=repository,
        target_adapter=adapter,
        evaluators=evaluators,
        collector=_collector(),
        aggregator=_aggregator(),
        judge_provider=None,
        environment_factory=environment_factory,
        config=RunnerConfig(worker_id=worker_id, lease_seconds=60),
    )


def _collector():
    from evalhub.collectors.default import DefaultCollector

    return DefaultCollector()


def _aggregator():
    from evalhub.aggregators.default import DefaultAggregator

    return DefaultAggregator()
