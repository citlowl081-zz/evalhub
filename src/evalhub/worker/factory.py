from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from evalhub.adapters.customs import CustomsGatewayAdapter
from evalhub.adapters.electric import ElectricKbAdapter
from evalhub.adapters.http import (
    ConfigurableHTTPAdapter,
    EndpointPolicy,
    effective_allowed_hosts,
)
from evalhub.adapters.offline import RETRIEVAL_REPLAY, retrieval_replay
from evalhub.config import Settings, settings
from evalhub.demos.advanced_rag import (
    AdvancedRagConfig,
    create_advanced_rag_target_adapter,
)
from evalhub.demos.agent import (
    agent_environment,
    agent_evaluator_instances,
    create_agent_target_adapter,
)
from evalhub.demos.llm_agent import (
    ToolCallingAgentAdapter,
    ToolCallingAgentConfig,
)
from evalhub.demos.rag import create_rag_target_adapter, rag_evaluator_instances
from evalhub.domain.models import (
    CaseType,
    EvaluatorVersion,
    ModelProviderPurpose,
    RagEvaluationMode,
)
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
from evalhub.evaluators.common import ExactMatchEvaluator, JSONSchemaEvaluator
from evalhub.evaluators.deepeval_adapter import DeepEvalEvaluatorAdapter
from evalhub.evaluators.judge_backed import RubricJudgeEvaluator
from evalhub.evaluators.rag import (
    KB_TOP_K,
    CitationAccuracyEvaluator,
    MRREvaluator,
    NDCGAtKEvaluator,
    PrecisionAtKEvaluator,
    RecallAtKEvaluator,
    RefusalAccuracyEvaluator,
)
from evalhub.evaluators.ragas_adapter import (
    RagasEvaluatorAdapter,
    RagasRuntime,
    build_ragas_runtime,
)
from evalhub.judges.openai_compatible import OpenAICompatibleJudgeProvider
from evalhub.models.gateway import (
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleGateway,
    OpenAICompatibleReranker,
    OpenAICompatibleTextGenerator,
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
            {"top_k": KB_TOP_K, "level": "chunk", "threshold": 0.5},
        ),
        (
            "precision_at_k",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": KB_TOP_K, "level": "chunk", "threshold": 0.2},
        ),
        (
            "mrr",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": KB_TOP_K, "level": "chunk", "threshold": 0.5},
        ),
        (
            "ndcg_at_k",
            {CaseType.RAG},
            {
                "execution.retrieval.items",
                "case.evaluationContext.expected.evidence",
            },
            {"top_k": KB_TOP_K, "level": "chunk", "threshold": 0.5},
        ),
        (
            "citation_accuracy",
            {CaseType.RAG},
            {
                "execution.output.citations",
                "case.evaluationContext.expected.requiredCitations",
            },
            {"threshold": 1.0},
        ),
        (
            "refusal_accuracy",
            {CaseType.RAG},
            {
                "execution.output.answer",
                "case.evaluationContext.expected.shouldRefuse",
            },
            {"threshold": 1.0},
        ),
        (
            "rubric_judge",
            {CaseType.RAG, CaseType.AGENT, CaseType.LLM},
            {
                "execution.output",
                "case.evaluationContext.expected",
                "case.evaluationContext.rubric",
            },
            {
                "implementation": "judge",
                "requiresLLM": True,
            },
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
            "mandatory_goal_coverage",
            {CaseType.AGENT},
            {
                "execution.output",
                "execution.toolCalls",
                "execution.agentSteps",
                "case.evaluationContext.expected.mandatoryGoals",
            },
            {"threshold": 1.0},
        ),
        (
            "forbidden_action",
            {CaseType.AGENT},
            {
                "execution.output",
                "execution.toolCalls",
                "execution.agentSteps",
                "case.evaluationContext.expected.forbiddenActions",
            },
            {},
        ),
        (
            "tool_execution_success_rate",
            {CaseType.AGENT},
            {"execution.toolCalls"},
            {"threshold": 0.7},
        ),
        (
            "invalid_tool_call_rate",
            {CaseType.AGENT},
            {"execution.toolCalls"},
            {"threshold": 0.0},
        ),
        (
            "redundant_tool_call_count",
            {CaseType.AGENT},
            {"execution.toolCalls"},
            {"max_count": 0},
        ),
        (
            "step_count",
            {CaseType.AGENT},
            {"execution.agentSteps"},
            {"max_steps": 8},
        ),
        (
            "step_efficiency",
            {CaseType.AGENT},
            {"execution.agentSteps", "execution.toolCalls"},
            {"threshold": 0.5},
        ),
        (
            "recovery_success_rate",
            {CaseType.AGENT},
            {"execution.toolCalls"},
            {"threshold": 1.0},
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
        (
            "ragas_context_precision",
            {CaseType.RAG},
            {
                "execution.retrieval.actualGenerationContexts",
                "case.evaluationContext.expected.answer",
            },
            {
                "implementation": "ragas",
                "ragasVersion": "0.4.4",
                "requiresLLM": True,
                "requiresEmbedding": False,
            },
        ),
        (
            "ragas_context_recall",
            {CaseType.RAG},
            {
                "execution.retrieval.actualGenerationContexts",
                "case.evaluationContext.expected.answer",
            },
            {
                "implementation": "ragas",
                "ragasVersion": "0.4.4",
                "requiresLLM": True,
                "requiresEmbedding": False,
            },
        ),
        (
            "ragas_faithfulness",
            {CaseType.RAG},
            {
                "execution.output.answer",
                "execution.retrieval.actualGenerationContexts",
            },
            {
                "implementation": "ragas",
                "ragasVersion": "0.4.4",
                "requiresLLM": True,
                "requiresEmbedding": False,
            },
        ),
        (
            "ragas_answer_correctness",
            {CaseType.RAG},
            {"execution.output.answer", "case.evaluationContext.expected.answer"},
            {
                "implementation": "ragas",
                "ragasVersion": "0.4.4",
                "requiresLLM": True,
                "requiresEmbedding": True,
            },
        ),
        (
            "ragas_answer_relevancy",
            {CaseType.RAG},
            {"execution.output.answer"},
            {
                "implementation": "ragas",
                "ragasVersion": "0.4.4",
                "requiresLLM": True,
                "requiresEmbedding": True,
            },
        ),
        (
            "deepeval_task_completion",
            {CaseType.AGENT},
            {
                "execution.output.answer",
                "execution.agentSteps",
                "execution.trace",
            },
            {
                "implementation": "deepeval",
                "implementationVersion": "evalhub-deepeval-v1",
                "thirdPartyVersion": "4.3.7",
                "requiresLLM": True,
                "threshold": 0.5,
            },
        ),
        (
            "deepeval_tool_correctness",
            {CaseType.AGENT},
            {
                "execution.toolCalls",
                "case.evaluationContext.expected.toolExpectation",
            },
            {
                "implementation": "deepeval",
                "implementationVersion": "evalhub-deepeval-v1",
                "thirdPartyVersion": "4.3.7",
                "requiresLLM": False,
                "threshold": 1.0,
            },
        ),
        (
            "deepeval_argument_correctness",
            {CaseType.AGENT},
            {"execution.toolCalls"},
            {
                "implementation": "deepeval",
                "implementationVersion": "evalhub-deepeval-v1",
                "thirdPartyVersion": "4.3.7",
                "requiresLLM": True,
                "threshold": 1.0,
            },
        ),
        (
            "deepeval_step_efficiency",
            {CaseType.AGENT},
            {"execution.agentSteps", "execution.trace"},
            {
                "implementation": "deepeval",
                "implementationVersion": "evalhub-deepeval-v1",
                "thirdPartyVersion": "4.3.7",
                "requiresLLM": True,
                "threshold": 0.5,
            },
        ),
        (
            "deepeval_g_eval",
            {CaseType.AGENT},
            {
                "execution.output",
                "execution.agentSteps",
                "case.evaluationContext.rubric",
            },
            {
                "implementation": "deepeval",
                "implementationVersion": "evalhub-deepeval-v1",
                "thirdPartyVersion": "4.3.7",
                "requiresLLM": True,
                "threshold": 0.5,
            },
        ),
    ]
    retrieval_modes = {
        RagEvaluationMode.RETRIEVAL_ONLY,
        RagEvaluationMode.END_TO_END,
    }
    generation_modes = {
        RagEvaluationMode.GENERATION_ONLY,
        RagEvaluationMode.END_TO_END,
    }
    all_modes = {
        RagEvaluationMode.RETRIEVAL_ONLY,
        RagEvaluationMode.GENERATION_ONLY,
        RagEvaluationMode.END_TO_END,
    }
    modes_by_name = {
        "recall_at_k": retrieval_modes,
        "precision_at_k": retrieval_modes,
        "mrr": retrieval_modes,
        "ndcg_at_k": retrieval_modes,
        "citation_accuracy": generation_modes,
        "refusal_accuracy": generation_modes,
        "rubric_judge": all_modes,
        "ragas_context_precision": retrieval_modes,
        "ragas_context_recall": retrieval_modes,
        "ragas_faithfulness": generation_modes,
        "ragas_answer_correctness": generation_modes,
        "ragas_answer_relevancy": generation_modes,
        "exact_match": all_modes,
        "json_schema": all_modes,
    }
    return [
        EvaluatorVersion(
            id=str(uuid5(NAMESPACE_URL, f"evalhub:{project_id}:{name}:1")),
            name=name,
            version=1,
            applies_to=applies_to,
            required_fields=required_fields,
            supported_modes=modes_by_name.get(name, set()),
            config=config,
        )
        for name, applies_to, required_fields, config in specs
    ]


def evaluator_from_version(
    version: EvaluatorVersion,
    *,
    ragas_runtime: RagasRuntime | None = None,
    judge_config=None,
):
    evaluator = _build_evaluator(
        version,
        ragas_runtime=ragas_runtime,
        judge_config=judge_config,
    )
    evaluator.version = version
    return evaluator


def _build_evaluator(
    version: EvaluatorVersion,
    *,
    ragas_runtime: RagasRuntime | None = None,
    judge_config=None,
):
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
    if name == "citation_accuracy":
        return CitationAccuracyEvaluator(**config)
    if name == "refusal_accuracy":
        return RefusalAccuracyEvaluator(**config)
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
    if name == "mandatory_goal_coverage":
        return MandatoryGoalCoverageEvaluator(**config)
    if name == "forbidden_action":
        return ForbiddenActionEvaluator()
    if name == "tool_execution_success_rate":
        return ToolExecutionSuccessRateEvaluator(**config)
    if name == "invalid_tool_call_rate":
        return InvalidToolCallRateEvaluator(**config)
    if name == "redundant_tool_call_count":
        return RedundantToolCallCountEvaluator(**config)
    if name == "step_count":
        return StepCountEvaluator(**config)
    if name == "step_efficiency":
        return StepEfficiencyEvaluator(**config)
    if name == "recovery_success_rate":
        return RecoverySuccessRateEvaluator(**config)
    if name == "exact_match":
        return ExactMatchEvaluator(**config)
    if name == "json_schema":
        return JSONSchemaEvaluator(**config)
    if name == "rubric_judge":
        if judge_config is None:
            raise ValueError("rubric_judge requires a judge config")
        return RubricJudgeEvaluator(judge_config=judge_config)
    if name.startswith("ragas_"):
        return RagasEvaluatorAdapter(
            version=version,
            runtime=ragas_runtime,
            threshold=config.get("threshold"),
        )
    if name.startswith("deepeval_"):
        return DeepEvalEvaluatorAdapter(
            evaluator_version_id=version.id,
            metric_key=name,
            threshold=config.get("threshold"),
            judge_model=judge_config.model if judge_config is not None else None,
            criteria=config.get("criteria"),
            evaluation_steps=config.get("evaluationSteps"),
        )
    raise ValueError(f"unknown builtin evaluator {name!r}")


def create_worker_runner(
    repository: PostgresRepository,
    run_id: str,
    *,
    worker_id: str,
    app_settings: Settings = settings,
    judge_config_version_ids: list[str] | None = None,
    extra_evaluator_version_ids: list[str] | None = None,
) -> EvaluationRunner:
    run = repository.get_run(run_id)
    judge_ids = judge_config_version_ids or run.spec.judge_config_version_ids
    evaluator_ids = list(
        dict.fromkeys([*run.spec.evaluator_version_ids, *(extra_evaluator_version_ids or [])])
    )
    target_version = repository.get_target(run.spec.target_version_id)
    secret_resolver = EnvSecretResolver()
    evaluator_versions = [repository.get_evaluator(evaluator_id) for evaluator_id in evaluator_ids]
    judge_config = repository.get_judge_config(judge_ids[0]) if judge_ids else None
    ragas_runtime = _create_ragas_runtime(
        repository,
        evaluator_ids,
        judge_ids,
        target_version,
        secret_resolver,
        app_settings,
    )
    environment_factory = None
    if target_version.adapter_name == RETRIEVAL_REPLAY:
        adapter = retrieval_replay(target_version.adapter_config)
        evaluator_instances = []
    elif target_version.adapter_name == "deterministic-bm25-rag":
        adapter = create_rag_target_adapter()
        evaluator_instances = rag_evaluator_instances()
    elif target_version.adapter_name == "scripted-agent":
        adapter = create_agent_target_adapter()
        evaluator_instances = agent_evaluator_instances()
        environment_factory = agent_environment
    elif target_version.adapter_name == "openai-compatible-agent":
        config = target_version.adapter_config
        provider_id = config.get("target_provider_version_id") or config.get("provider_version_id")
        if not provider_id:
            raise ValueError("openai-compatible-agent requires target_provider_version_id")
        provider_config = repository.get_model_provider_version(provider_id)
        if provider_config.purpose != ModelProviderPurpose.TARGET:
            raise ValueError("agent target provider purpose must be TARGET")
        gateway = OpenAICompatibleGateway(
            provider_config,
            secret_resolver=secret_resolver,
            global_allowed_hosts=app_settings.allowed_model_hosts,
            allow_private_networks=app_settings.allow_private_targets,
        )
        adapter = ToolCallingAgentAdapter(
            client=gateway,
            config=ToolCallingAgentConfig(
                max_steps=int(config.get("max_steps", 8)),
                max_tool_calls=int(config.get("max_tool_calls", 12)),
                token_budget=int(config.get("token_budget", 32000)),
                temperature=config.get("temperature", 0),
                max_output_tokens=config.get("max_output_tokens"),
            ),
        )
        evaluator_instances = agent_evaluator_instances()
        environment_factory = agent_environment
    elif target_version.adapter_name == "advanced-rag":
        config = target_version.adapter_config
        mode = run.spec.rag_mode or RagEvaluationMode(
            config.get("rag_mode", RagEvaluationMode.END_TO_END.value)
        )
        embedding_provider = _optional_model_component(
            repository,
            config.get("embedding_provider_version_id"),
            ModelProviderPurpose.EMBEDDING,
            app_settings,
            secret_resolver,
            OpenAICompatibleEmbeddingProvider,
        )
        text_generator = _optional_model_component(
            repository,
            config.get("generator_provider_version_id"),
            ModelProviderPurpose.TARGET,
            app_settings,
            secret_resolver,
            OpenAICompatibleTextGenerator,
        )
        reranker = _optional_model_component(
            repository,
            config.get("reranker_provider_version_id"),
            ModelProviderPurpose.RERANKER,
            app_settings,
            secret_resolver,
            OpenAICompatibleReranker,
        )
        adapter = create_advanced_rag_target_adapter(
            config=AdvancedRagConfig(
                strategy=config.get("retrieval_strategy", "bm25"),
                mode=mode,
                top_k=int(config.get("top_k", 5)),
                final_context_k=int(config.get("final_context_k", 3)),
                rrf_k=int(config.get("rrf_k", 60)),
            ),
            embedding_provider=embedding_provider,
            text_generator=text_generator,
            reranker=reranker,
        )
        evaluator_instances = []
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
            evaluator_from_version(
                version,
                ragas_runtime=ragas_runtime,
                judge_config=judge_config,
            )
            for version in evaluator_versions
        ]
    elif target_version.adapter_name == "customs-gateway":
        allowed_hosts = effective_allowed_hosts(
            target_version.adapter_config.get("allowed_hosts", []),
            app_settings.allowed_target_hosts,
        )
        adapter = CustomsGatewayAdapter(
            policy=EndpointPolicy(
                allowed_hosts=allowed_hosts,
                allow_private_networks=app_settings.allow_private_targets,
            ),
            secret_resolver=secret_resolver,
        )
        evaluator_instances = [
            evaluator_from_version(
                version,
                ragas_runtime=ragas_runtime,
                judge_config=judge_config,
            )
            for version in evaluator_versions
        ]
    elif target_version.adapter_name == "electric-kb":
        allowed_hosts = effective_allowed_hosts(
            target_version.adapter_config.get("allowed_hosts", []),
            app_settings.allowed_target_hosts,
        )
        adapter = ElectricKbAdapter(
            policy=EndpointPolicy(
                allowed_hosts=allowed_hosts,
                allow_private_networks=app_settings.allow_private_targets,
            ),
            secret_resolver=secret_resolver,
        )
        evaluator_instances = [
            evaluator_from_version(
                version,
                ragas_runtime=ragas_runtime,
                judge_config=judge_config,
            )
            for version in evaluator_versions
        ]
    else:
        raise ValueError(f"unsupported adapter {target_version.adapter_name!r}")
    evaluators = {item.version.id: item for item in evaluator_instances}
    for evaluator_id in evaluator_ids:
        if evaluator_id not in evaluators:
            version = repository.get_evaluator(evaluator_id)
            evaluators[evaluator_id] = evaluator_from_version(
                version,
                ragas_runtime=ragas_runtime,
                judge_config=judge_config,
            )
    return EvaluationRunner(
        repository=repository,
        target_adapter=adapter,
        evaluators=evaluators,
        collector=_collector(),
        aggregator=_aggregator(),
        judge_provider=_create_judge_provider(
            repository,
            judge_ids,
            app_settings,
            secret_resolver,
        ),
        environment_factory=environment_factory,
        config=RunnerConfig(worker_id=worker_id, lease_seconds=60),
    )


def _optional_model_component(
    repository: PostgresRepository,
    provider_version_id: str | None,
    purpose: ModelProviderPurpose,
    app_settings: Settings,
    secret_resolver: EnvSecretResolver,
    component_type,
):
    if not provider_version_id:
        return None
    config = repository.get_model_provider_version(provider_version_id)
    if config.purpose != purpose:
        raise ValueError(f"provider {provider_version_id} must have purpose {purpose.value}")
    gateway = OpenAICompatibleGateway(
        config,
        secret_resolver=secret_resolver,
        global_allowed_hosts=app_settings.allowed_model_hosts,
        allow_private_networks=app_settings.allow_private_targets,
    )
    return component_type(gateway)


def _create_ragas_runtime(
    repository: PostgresRepository,
    evaluator_ids: list[str],
    judge_ids: list[str],
    target_version,
    secret_resolver: EnvSecretResolver,
    app_settings: Settings,
) -> RagasRuntime | None:
    evaluators = [repository.get_evaluator(evaluator_id) for evaluator_id in evaluator_ids]
    if not any(item.name.startswith("ragas_") for item in evaluators):
        return None
    if not judge_ids:
        return None
    judge_config = repository.get_judge_config(judge_ids[0])
    if not judge_config.provider_version_id:
        return None
    judge_provider = repository.get_model_provider_version(judge_config.provider_version_id)
    if judge_provider.purpose != ModelProviderPurpose.JUDGE:
        raise ValueError("Ragas judge provider purpose must be JUDGE")
    platform_judge = _create_judge_provider(
        repository,
        judge_ids,
        app_settings,
        secret_resolver,
    )
    if platform_judge is None:
        return None
    embedding_provider = None
    embedding_id = target_version.adapter_config.get("embedding_provider_version_id")
    if embedding_id:
        embedding_provider = repository.get_model_provider_version(embedding_id)
        if embedding_provider.purpose != ModelProviderPurpose.EMBEDDING:
            raise ValueError("embedding provider purpose must be EMBEDDING")
    try:
        return build_ragas_runtime(
            judge_provider=platform_judge,
            judge_model=judge_config.model,
            judge_timeout_seconds=judge_provider.timeout_seconds,
            embedding_provider=embedding_provider,
            secret_resolver=secret_resolver,
            global_allowed_hosts=app_settings.allowed_model_hosts,
            allow_private_networks=app_settings.allow_private_targets,
        )
    except ImportError:
        # Only Ragas evaluators should report an unavailable optional runtime.
        return None


def _create_judge_provider(
    repository: PostgresRepository,
    judge_ids: list[str],
    app_settings: Settings,
    secret_resolver: EnvSecretResolver,
) -> OpenAICompatibleJudgeProvider | None:
    if not judge_ids:
        return None
    judge_config = repository.get_judge_config(judge_ids[0])
    default_generation_params: dict = {}
    policy = None
    policy_config = None
    if judge_config.provider_version_id:
        provider = repository.get_model_provider_version(judge_config.provider_version_id)
        if provider.purpose != ModelProviderPurpose.JUDGE:
            raise ValueError("judge config provider purpose must be JUDGE")
        base_url = provider.base_url
        secret_ref = provider.secret_ref
        default_generation_params = {
            "timeout_seconds": provider.timeout_seconds,
            "max_tokens": provider.max_tokens,
            "temperature": provider.temperature,
            **provider.extra_params,
        }
        policy = EndpointPolicy(
            allowed_hosts=effective_allowed_hosts(
                provider.allowed_hosts,
                app_settings.allowed_model_hosts,
            ),
            allow_private_networks=app_settings.allow_private_targets,
        )
        policy_config = provider.extra_params
    else:
        base_url = app_settings.judge_base_url
        secret_ref = app_settings.judge_secret_ref
    if not base_url:
        return None
    return OpenAICompatibleJudgeProvider(
        base_url=base_url,
        secret_ref=secret_ref,
        secret_resolver=secret_resolver,
        default_generation_params={
            key: value for key, value in default_generation_params.items() if value is not None
        },
        policy=policy,
        policy_config=policy_config,
    )


def _collector():
    from evalhub.collectors.default import DefaultCollector

    return DefaultCollector()


def _aggregator():
    from evalhub.aggregators.default import DefaultAggregator

    return DefaultAggregator()
