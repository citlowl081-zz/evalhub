from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import httpx

from evalhub.adapters.customs import STAGE_GROUPS as CUSTOMS_STAGE_GROUPS
from evalhub.adapters.electric import (
    electric_kb_ids,
    login_access_token,
    login_failure_message,
)
from evalhub.adapters.http import EndpointPolicy, effective_allowed_hosts
from evalhub.adapters.offline import RETRIEVAL_REPLAY, retrieval_replay
from evalhub.application.agent_attribution import attribute_agent_trial
from evalhub.application.agent_observability import build_agent_trace_view
from evalhub.application.agent_stability import build_stability_from_records
from evalhub.application.comparison import compare_runs, comparison_factors
from evalhub.application.dataset_files import parse_dataset_bundle, parse_uploaded_dataset
from evalhub.application.metric_ratios import metric_ratio
from evalhub.application.pipeline_codes import assign_pipeline_codes
from evalhub.application.provenance import (
    execution_class_for_adapter,
    worker_can_execute,
)
from evalhub.application.rag_attribution import attribute_rag_trial
from evalhub.application.report_analysis import (
    ANALYSIS_RESPONSE_SCHEMA,
    analysis_brief,
    analysis_prompt,
    read_analysis,
)
from evalhub.application.run_comparison import build_run_comparison
from evalhub.application.run_diagnosis import (
    build_run_diagnosis,
    summarize_trace_coverage,
)
from evalhub.application.scoring_standards import (
    SCORE_RESPONSE_SCHEMA,
    one_standard,
    require_scoring_case_type,
)
from evalhub.application.target_naming import (
    canonical_run_title,
    canonical_target_name,
    target_type_label,
)
from evalhub.application.trace_analysis import case_trace_row, stage_order
from evalhub.application.trace_records import (
    group_trace_records,
    matches_trace_query,
    trace_record_detail,
    trace_record_summary,
)
from evalhub.config import Settings
from evalhub.demos.advanced_rag import create_advanced_cases
from evalhub.demos.agent import create_agent_cases
from evalhub.domain.models import (
    BenchmarkVersion,
    Capability,
    CaseType,
    DatasetVersion,
    EvaluationContext,
    EvaluationRun,
    ExperimentSpec,
    JudgeConfigVersion,
    JudgeRequest,
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
    OutboxEvent,
    OutboxEventStatus,
    Project,
    RagEvaluationMode,
    RunSpec,
    TargetInput,
    TargetVersion,
    TestCase,
    Trial,
    content_hash,
    derive_seed,
    new_id,
    utc_now,
)
from evalhub.evaluators.rag import KB_TOP_K
from evalhub.judges.openai_compatible import OpenAICompatibleJudgeProvider
from evalhub.models.gateway import OpenAICompatibleGateway
from evalhub.persistence.postgres import PostgresRepository
from evalhub.protocols.core import EvaluationRuntime
from evalhub.repositories.memory import RepositoryError
from evalhub.runner.engine import is_scorable
from evalhub.secrets import EnvSecretResolver, reject_inline_secrets
from evalhub.services.kb_review import preview, review_row
from evalhub.worker.factory import builtin_evaluators

_ADAPTER_STAGE_GROUPS: dict[str, dict[str, tuple[str, str]]] = {
    "customs-gateway": CUSTOMS_STAGE_GROUPS,
}


class EvalHubService:
    def __init__(
        self,
        repository: PostgresRepository,
        *,
        settings: Settings,
    ) -> None:
        self.repository = repository
        self.settings = settings

    @staticmethod
    def create_project(
        session_factory,
        *,
        name: str,
        category: str = "未分类",
    ) -> tuple[Project, str]:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        project = PostgresRepository(session_factory, "bootstrap").create_project(
            name=name,
            token_hash=token_hash,
            category=category,
        )
        repository = PostgresRepository(session_factory, project.id)
        for evaluator in builtin_evaluators(project.id):
            repository.save_evaluator(evaluator)
        return project, raw_token

    def open_workbench(self, *, username: str, password: str) -> str:
        user_ok = hmac.compare_digest(
            username.encode(),
            self.settings.login_username.encode(),
        )
        password_ok = hmac.compare_digest(
            password.encode(),
            self.settings.login_password.encode(),
        )
        if not (user_ok and password_ok):
            raise PermissionError("invalid username or password")
        raw_token = secrets.token_urlsafe(32)
        PostgresRepository.save_operator_session(
            self.repository.session_factory,
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            username=self.settings.login_username,
            expires_at=utc_now() + timedelta(hours=12),
        )
        return raw_token

    def list_workspace_projects(self) -> list[Project]:
        return PostgresRepository.list_projects(self.repository.session_factory)

    def ensures_builtin_evaluators(self) -> None:
        for evaluator in builtin_evaluators(self.repository.project_id):
            self.repository.save_evaluator(evaluator)

    def create_dataset(self, *, name: str, kind: str, description: str | None) -> str:
        return self.repository.create_dataset(name, kind, description)

    def create_dataset_version(
        self,
        *,
        dataset_id: str,
        cases: list[TestCase],
        publish: bool,
    ) -> DatasetVersion:
        version_no = self.repository.next_version_no("dataset", dataset_id)
        normalized_cases = [
            case.model_copy(
                update={
                    "id": str(
                        uuid5(
                            NAMESPACE_URL,
                            (
                                f"evalhub:{self.repository.project_id}:"
                                f"{dataset_id}:{version_no}:{case.case_key}"
                            ),
                        )
                    )
                }
            )
            for case in cases
        ]
        dataset = DatasetVersion(
            dataset_id=dataset_id,
            version=version_no,
            cases=normalized_cases,
        )
        self.repository.save_dataset(dataset, status="PUBLISHED" if publish else "DRAFT")
        return dataset

    def import_dataset(
        self,
        *,
        dataset_id: str,
        filename: str,
        content: bytes,
        case_type: CaseType,
        publish: bool,
    ) -> DatasetVersion:
        cases = parse_dataset_file(filename, content, case_type)
        return self.create_dataset_version(
            dataset_id=dataset_id,
            cases=cases,
            publish=publish,
        )

    def add_dataset_case(
        self,
        *,
        dataset_id: str,
        case_key: str,
        case_type: CaseType,
        query: str,
        fields: dict[str, str],
    ) -> dict[str, Any]:
        if not any(item["id"] == dataset_id for item in self.repository.list_datasets()):
            raise RepositoryError("dataset not found")
        versions = self.repository.list_versions("dataset", dataset_id)
        case = TestCase(
            case_key=case_key,
            case_type=case_type,
            target_input=TargetInput(query=query.strip(), options=dict(fields)),
            evaluation_context=EvaluationContext(expected={}),
            metadata={"sourceFormat": "manual"},
        )
        if not versions:
            dataset = self.create_dataset_version(
                dataset_id=dataset_id,
                cases=[case],
                publish=False,
            )
            return {
                "id": dataset.cases[0].id,
                "versionId": dataset.id,
                "caseKey": case.case_key,
                "caseCount": len(dataset.cases),
            }
        latest = versions[0]
        if latest.get("status") != "DRAFT":
            raise RepositoryError("已发布的版本不能直接添加数据，请先解冻")
        return self.repository.add_draft_case(str(latest["id"]), case)

    def import_dataset_entries(
        self,
        *,
        dataset_id: str,
        entries: list[tuple[str, bytes]],
        case_type: CaseType,
        publish: bool,
    ) -> DatasetVersion:
        cases = parse_dataset_bundle(entries, case_type)
        return self.create_dataset_version(
            dataset_id=dataset_id,
            cases=cases,
            publish=publish,
        )

    def create_target(self, *, name: str, target_type: str) -> str:
        return self.repository.create_target(
            canonical_target_name(name, target_type),
            target_type,
        )

    def list_targets(self) -> list[dict[str, Any]]:
        return [
            {
                **row,
                "displayName": canonical_target_name(
                    row.get("name"),
                    row.get("targetType"),
                ),
                "targetTypeLabel": target_type_label(row.get("targetType")),
            }
            for row in self.repository.list_targets()
        ]

    def create_target_version(
        self,
        *,
        target_id: str,
        adapter_name: str,
        adapter_config: dict[str, Any],
        capabilities: set[str],
        publish: bool,
    ) -> TargetVersion:
        reject_inline_secrets(adapter_config, path="adapterConfig")
        if (
            adapter_name == "configurable-http"
            and capabilities.intersection({"TOOLS", "TRACE"})
            and str(adapter_config.get("agent_execution_mode", "")).upper()
            not in {"MOCK", "TEST", "SANDBOX"}
        ):
            raise ValueError(
                "Agent HTTP targets require agent_execution_mode MOCK, TEST, or SANDBOX"
            )
        if adapter_name == RETRIEVAL_REPLAY:
            retrieval_replay(adapter_config)
        if adapter_name == "configurable-http":
            endpoint = adapter_config.get("endpoint")
            if not endpoint:
                raise ValueError("configurable-http requires endpoint")
            self._validate_target_url(endpoint, adapter_config)
        if adapter_name in {"customs-gateway", "electric-kb"}:
            gateway = str(adapter_config.get("gateway_url") or "").strip()
            if not gateway:
                raise ValueError(f"{adapter_name} requires gateway_url")
            if adapter_name == "electric-kb":
                electric_kb_ids(adapter_config.get("kb_ids"))
            for key in ("username_secret_ref", "password_secret_ref"):
                ref = str(adapter_config.get(key) or "")
                if not ref.startswith(("env://", "secret://")):
                    raise ValueError(f"{key} must be an env:// or secret:// reference")
            mode = str(adapter_config.get("agent_execution_mode", "")).upper()
            if mode not in {"MOCK", "TEST", "SANDBOX"}:
                raise ValueError(
                    "账号登录系统必须声明 agent_execution_mode 为 MOCK、TEST 或 SANDBOX"
                )
            self._validate_target_url(gateway, adapter_config)
        target = TargetVersion(
            target_id=target_id,
            version=self.repository.next_version_no("target", target_id),
            adapter_name=adapter_name,
            adapter_config=adapter_config,
            capabilities={item for item in capabilities if item in {"RETRIEVAL", "TOOLS", "TRACE"}},
        )
        self.repository.save_target(target, status="PUBLISHED" if publish else "DRAFT")
        return target

    async def preview_kb(self, version_id: str, query: str) -> dict[str, Any]:
        return await preview(self.repository.get_target(version_id), query, self.settings)

    def test_target_connection(self, target_version_id: str) -> dict[str, Any]:
        target = self.repository.get_target(target_version_id)
        if target.adapter_name == "customs-gateway":
            return self._probe_customs_login(target)
        if target.adapter_name == "electric-kb":
            return self._probe_electric_login(target)
        endpoint = target.adapter_config.get("endpoint")
        if not endpoint:
            return {
                "status": "NOT_APPLICABLE",
                "message": "adapter does not expose an HTTP endpoint",
            }
        allowed = effective_allowed_hosts(
            target.adapter_config.get("allowed_hosts", []),
            self.settings.allowed_target_hosts,
        )
        policy = EndpointPolicy(
            allowed_hosts=allowed,
            allow_private_networks=self.settings.allow_private_targets,
        )
        policy.validate(str(endpoint), target.adapter_config)
        try:
            with httpx.Client(timeout=10, follow_redirects=False) as client:
                response = client.get(str(endpoint))
        except httpx.HTTPError as exc:
            return {"status": "FAILED", "error": type(exc).__name__}
        return _http_probe(response)

    def _probe_customs_login(self, target: TargetVersion) -> dict[str, Any]:
        config = target.adapter_config
        gateway = str(config.get("gateway_url") or "").rstrip("/")
        if not gateway:
            return {
                "status": "NOT_APPLICABLE",
                "message": "adapter does not expose an HTTP endpoint",
            }
        try:
            username = EnvSecretResolver().resolve(str(config.get("username_secret_ref") or ""))
            password = EnvSecretResolver().resolve(str(config.get("password_secret_ref") or ""))
        except (KeyError, ValueError) as exc:
            detail = exc.args[0] if exc.args else str(exc)
            return {
                "status": "FAILED",
                "error": "CUSTOMS_SECRET_MISSING",
                "message": f"API 进程没有登录账号。{detail}",
            }
        endpoint = f"{gateway}/api/auth/login"
        allowed = effective_allowed_hosts(
            config.get("allowed_hosts", []),
            self.settings.allowed_target_hosts,
        )
        policy = EndpointPolicy(
            allowed_hosts=allowed,
            allow_private_networks=self.settings.allow_private_targets,
        )
        policy.validate(endpoint, config)
        try:
            with httpx.Client(timeout=10, follow_redirects=False) as client:
                response = client.post(
                    endpoint,
                    json={"username": username, "password": password},
                )
        except httpx.HTTPError as exc:
            return {"status": "FAILED", "error": type(exc).__name__}
        token = ""
        if response.status_code < 300:
            try:
                token = str(response.json().get("token") or "")
            except ValueError:
                token = ""
        latency_ms = _latency_ms(response)
        if response.status_code < 300 and token:
            return {
                "status": "PASSED",
                "httpStatus": response.status_code,
                "latencyMs": latency_ms,
                "message": "账号已登录",
            }
        message = "登录被拒绝" if response.status_code in {401, 403} else "登录没有返回令牌"
        return {
            "status": "FAILED",
            "httpStatus": response.status_code,
            "latencyMs": latency_ms,
            "message": message,
        }

    def _probe_electric_login(self, target: TargetVersion) -> dict[str, Any]:
        config = target.adapter_config
        gateway = str(config.get("gateway_url") or "").rstrip("/")
        if not gateway:
            return {
                "status": "NOT_APPLICABLE",
                "message": "adapter does not expose an HTTP endpoint",
            }
        try:
            username = EnvSecretResolver().resolve(str(config.get("username_secret_ref") or ""))
            password = EnvSecretResolver().resolve(str(config.get("password_secret_ref") or ""))
        except (KeyError, ValueError) as exc:
            detail = exc.args[0] if exc.args else str(exc)
            return {
                "status": "FAILED",
                "error": "ELECTRIC_SECRET_MISSING",
                "message": f"API 进程没有电气知识库账号。{detail}",
            }
        endpoint = f"{gateway}/application/knowledge/api/v1/auth/login"
        allowed = effective_allowed_hosts(
            config.get("allowed_hosts", []),
            self.settings.allowed_target_hosts,
        )
        policy = EndpointPolicy(
            allowed_hosts=allowed,
            allow_private_networks=self.settings.allow_private_targets,
        )
        policy.validate(endpoint, config)
        try:
            with httpx.Client(timeout=10, follow_redirects=False) as client:
                response = client.post(
                    endpoint,
                    json={"username": username, "password": password},
                )
        except httpx.HTTPError as exc:
            return {"status": "FAILED", "error": type(exc).__name__}
        payload: Any = {}
        if response.status_code < 300:
            try:
                payload = response.json()
            except ValueError:
                payload = {}
        access_token = login_access_token(payload)
        latency_ms = _latency_ms(response)
        if response.status_code < 300 and access_token:
            return {
                "status": "PASSED",
                "httpStatus": response.status_code,
                "latencyMs": latency_ms,
                "message": "账号已登录",
            }
        if response.status_code >= 300:
            try:
                payload = response.json()
            except ValueError:
                payload = {}
        return {
            "status": "FAILED",
            "httpStatus": response.status_code,
            "latencyMs": latency_ms,
            "message": login_failure_message(payload, response.status_code),
        }

    def _validate_target_url(self, url: str, adapter_config: dict[str, Any]) -> None:
        allowed = effective_allowed_hosts(
            adapter_config.get("allowed_hosts", []),
            self.settings.allowed_target_hosts,
        )
        EndpointPolicy(
            allowed_hosts=allowed,
            allow_private_networks=self.settings.allow_private_targets,
        ).validate(url, adapter_config)

    def create_benchmark(self, *, name: str, benchmark_type: str, description: str | None) -> str:
        return self.repository.create_benchmark(name, benchmark_type, description)

    def create_benchmark_version(
        self,
        *,
        benchmark_id: str,
        dataset_version_id: str,
        evaluator_names: list[str],
        trials_per_case: int,
        threshold_policy: dict[str, Any],
        rag_mode: RagEvaluationMode | None,
        publish: bool,
    ) -> BenchmarkVersion:
        self.ensures_builtin_evaluators()
        dataset = self.repository.get_dataset(dataset_version_id)
        parent = next(
            (row for row in self.repository.list_benchmarks() if row["id"] == benchmark_id), None
        )
        if not parent:
            raise ValueError("unknown benchmark")
        kind = parent["benchmarkType"]
        types = {case.case_type.value for case in dataset.cases}
        if kind in {"RAG", "AGENT"} and types != {kind}:
            raise ValueError(f"{kind} benchmark incompatible with dataset caseType {sorted(types)}")
        if len(evaluator_names) != len(set(evaluator_names)):
            raise ValueError("evaluatorNames must not contain duplicates")
        available = {row["name"]: row for row in self.repository.list_evaluator_versions()}
        missing = sorted(set(evaluator_names) - available.keys())
        if missing:
            raise ValueError(f"unknown evaluators: {missing}")
        for name in evaluator_names:
            if not types.intersection(available[name]["appliesTo"]):
                raise ValueError(f"{name} incompatible with dataset caseType {sorted(types)}")
            if name.startswith("ragas_") and rag_mode is None:
                raise ValueError("Ragas requires a RAG mode")
        if rag_mode:
            incompatible = [
                name
                for name in evaluator_names
                if available[name].get("supportedModes")
                and rag_mode.value not in available[name]["supportedModes"]
            ]
            if incompatible:
                raise ValueError(f"evaluators do not support {rag_mode.value}: {incompatible}")
        benchmark = BenchmarkVersion(
            benchmark_id=benchmark_id,
            version=self.repository.next_version_no("benchmark", benchmark_id),
            dataset_version_id=dataset_version_id,
            evaluator_version_ids=[available[name]["id"] for name in evaluator_names],
            trials_per_case=trials_per_case,
            metric_policy=threshold_policy,
            rag_mode=rag_mode,
        )
        self.repository.save_benchmark(
            benchmark,
            benchmark_type=kind,
            status="PUBLISHED" if publish else "DRAFT",
        )
        return benchmark

    def create_model_provider(
        self,
        *,
        name: str,
        purpose: str,
        case_type: str | None = None,
    ) -> str:
        provider_purpose = ModelProviderPurpose(purpose)
        if case_type is not None:
            case_type = require_scoring_case_type(case_type)
            if provider_purpose != ModelProviderPurpose.JUDGE:
                raise ValueError("只有评分模型区分 RAG、LLM 和 Agent")
        return self.repository.create_model_provider(
            name=name,
            purpose=provider_purpose,
            case_type=case_type,
        )

    def create_model_provider_version(
        self,
        *,
        provider_id: str,
        name: str,
        purpose: ModelProviderPurpose,
        provider_name: str,
        base_url: str,
        model_id: str,
        model_version: str | None,
        secret_ref: str,
        timeout_seconds: float,
        max_tokens: int | None,
        temperature: float | None,
        max_concurrency: int,
        max_retries: int,
        embedding_dimensions: int | None,
        allowed_hosts: set[str],
        capabilities: set[str],
        extra_params: dict[str, Any],
    ) -> ModelProviderVersion:
        reject_inline_secrets(extra_params, path="extraParams")
        reserved_params = {
            "model",
            "messages",
            "input",
            "dimensions",
            "response_format",
            "query",
            "documents",
            "top_n",
        }
        overridden = sorted(reserved_params.intersection(extra_params))
        if overridden:
            raise ValueError(f"extraParams cannot override reserved fields: {overridden}")
        constrained_hosts = effective_allowed_hosts(
            allowed_hosts,
            self.settings.allowed_model_hosts,
        )
        config = ModelProviderVersion(
            provider_id=provider_id,
            version=self.repository.next_version_no("model_provider", provider_id),
            name=name,
            provider_name=provider_name,
            purpose=purpose,
            base_url=base_url,
            model_id=model_id,
            model_version=model_version,
            secret_ref=secret_ref,
            timeout_seconds=timeout_seconds,
            max_tokens=max_tokens,
            temperature=temperature,
            max_concurrency=max_concurrency,
            max_retries=max_retries,
            embedding_dimensions=embedding_dimensions,
            allowed_hosts=constrained_hosts,
            capabilities={ModelProviderCapability(item) for item in capabilities},
            extra_params=extra_params,
        )
        required_capability = {
            ModelProviderPurpose.TARGET: ModelProviderCapability.CHAT,
            ModelProviderPurpose.JUDGE: ModelProviderCapability.CHAT,
            ModelProviderPurpose.EMBEDDING: ModelProviderCapability.EMBEDDING,
            ModelProviderPurpose.RERANKER: ModelProviderCapability.RERANK,
        }[purpose]
        if required_capability not in config.capabilities:
            raise ValueError(
                f"{purpose.value} provider requires {required_capability.value} capability"
            )
        self.repository.save_model_provider_version(config, provider_name=name)
        return config

    async def test_model_provider_connection(self, provider_version_id: str) -> dict[str, Any]:
        config = self.repository.get_model_provider_version(provider_version_id)
        gateway = OpenAICompatibleGateway(
            config,
            secret_resolver=EnvSecretResolver(),
            global_allowed_hosts=self.settings.allowed_model_hosts,
            allow_private_networks=self.settings.allow_private_targets,
        )
        return await gateway.test_connection()

    def create_judge_config(
        self,
        *,
        name: str,
        provider_version_id: str | None,
        model: str,
        prompt_template: str,
        generation_params: dict[str, Any],
        response_schema: dict[str, Any],
    ) -> JudgeConfigVersion:
        reject_inline_secrets(generation_params, path="generationParams")
        provider_name = "openai-compatible"
        if provider_version_id:
            provider = self.repository.get_model_provider_version(provider_version_id)
            if provider.purpose != ModelProviderPurpose.JUDGE:
                raise ValueError("judge config requires a JUDGE model provider")
            if model and model != provider.model_id:
                raise ValueError("judge config model must match the frozen provider model_id")
            model = provider.model_id
            provider_name = provider.provider_name
        config = JudgeConfigVersion(
            version=1,
            provider_version_id=provider_version_id,
            provider_name=provider_name,
            model=model,
            prompt_template=prompt_template,
            generation_params=generation_params,
            response_schema=response_schema,
        )
        self.repository.save_judge_config(config, name=name)
        return config

    async def test_judge_connection(self, config_id: str) -> dict[str, Any]:
        config = self.repository.get_judge_config(config_id)
        policy = None
        policy_config = None
        if config.provider_version_id:
            provider = self.repository.get_model_provider_version(config.provider_version_id)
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
                    self.settings.allowed_model_hosts,
                ),
                allow_private_networks=self.settings.allow_private_targets,
            )
            policy_config = provider.extra_params
        else:
            if not self.settings.judge_base_url:
                return {
                    "status": "NOT_CONFIGURED",
                    "message": "EVALHUB_JUDGE_BASE_URL is not configured",
                }
            base_url = self.settings.judge_base_url
            secret_ref = self.settings.judge_secret_ref
            default_generation_params = {}
        provider = OpenAICompatibleJudgeProvider(
            base_url=base_url,
            secret_ref=secret_ref,
            secret_resolver=EnvSecretResolver(),
            default_generation_params={
                key: value for key, value in default_generation_params.items() if value is not None
            },
            policy=policy,
            policy_config=policy_config,
        )
        try:
            response = await provider.invoke(
                JudgeRequest(
                    prompt=(
                        "Return exactly one JSON object matching the configured response schema."
                    ),
                    response_schema=config.response_schema,
                    model=config.model,
                    generation_params=config.generation_params,
                ),
                EvaluationRuntime(timeout_seconds=60),
            )
        except KeyError:
            return {
                "status": "FAILED",
                "code": "JUDGE_SECRET_MISSING",
                "message": "judge SecretRef could not be resolved",
            }
        if response.status == "PARSED":
            return {"status": "PASSED", "usage": response.usage.model_dump(mode="json")}
        return {
            "status": "FAILED",
            "code": response.error.code if response.error else response.status,
            "message": response.error.message if response.error else "judge test failed",
        }

    def _default_run_name(
        self,
        *,
        target: TargetVersion,
        benchmark: BenchmarkVersion,
        dataset: DatasetVersion,
    ) -> str:
        target_parent = next(
            (
                row
                for row in self.repository.list_targets()
                if str(row.get("id")) == target.target_id
            ),
            {},
        )
        benchmark_parent = next(
            (
                row
                for row in self.repository.list_benchmarks()
                if str(row.get("id")) == benchmark.benchmark_id
            ),
            {},
        )
        dataset_parent = next(
            (
                row
                for row in self.repository.list_datasets()
                if str(row.get("id")) == dataset.dataset_id
            ),
            {},
        )
        benchmark_name = str(benchmark_parent.get("name") or "")
        if benchmark_name.startswith("数据集 ") and "自动" in benchmark_name:
            benchmark_name = ""
        plan_name = benchmark_name or str(dataset_parent.get("name") or "综合评测")
        return canonical_run_title(
            pipeline_code="",
            target_display_name=canonical_target_name(
                target_parent.get("name"),
                target_parent.get("targetType"),
            ),
            target_version=target.version,
            plan_name=plan_name,
        )

    def create_run(
        self,
        *,
        name: str | None,
        experiment_name: str | None,
        experiment_allowed_changes: list[str] | None,
        benchmark_version_id: str,
        target_version_id: str,
        evaluator_version_ids: list[str] | None,
        judge_config_version_ids: list[str] | None,
        rag_mode: RagEvaluationMode | None,
        max_concurrency: int,
        timeout_seconds: float,
        max_attempts: int,
        evaluator_max_attempts: int,
        seed: int,
        workflow_id: str | None,
        idempotency_key: str,
    ) -> tuple[EvaluationRun, list[Trial]]:
        request_hash = content_hash(
            {
                "name": name,
                "experimentName": experiment_name,
                "experimentAllowedChanges": experiment_allowed_changes,
                "benchmarkVersionId": benchmark_version_id,
                "targetVersionId": target_version_id,
                "evaluatorVersionIds": evaluator_version_ids,
                "judgeConfigVersionIds": judge_config_version_ids,
                "ragMode": rag_mode.value if rag_mode else None,
                "maxConcurrency": max_concurrency,
                "timeoutSeconds": timeout_seconds,
                "maxAttempts": max_attempts,
                "evaluatorMaxAttempts": evaluator_max_attempts,
                "seed": seed,
                "workflowId": workflow_id,
            }
        )
        existing = self.repository.get_idempotency(idempotency_key, request_hash)
        if existing:
            return self.repository.get_run(existing["id"]), self.repository.list_trials(
                existing["id"]
            )
        judge_ids = judge_config_version_ids or []
        if len(judge_ids) > 1:
            raise ValueError("a Run currently supports at most one JudgeConfig")
        for judge_id in judge_ids:
            self.repository.get_judge_config(judge_id)
        benchmark = self.repository.get_benchmark(benchmark_version_id)
        target = self.repository.get_target(target_version_id)
        dataset = self.repository.get_dataset(benchmark.dataset_version_id)
        run_name = (name or "").strip() or self._default_run_name(
            target=target,
            benchmark=benchmark,
            dataset=dataset,
        )
        selected_mode = rag_mode or benchmark.rag_mode
        if selected_mode == RagEvaluationMode.RETRIEVAL_ONLY:
            retrieval_target = self.repository.get_target(target_version_id)
            if retrieval_target.adapter_name == "configurable-http":
                mapping = retrieval_target.adapter_config.get("response_mapping", {})
                path = mapping.get("retrieval")
                if isinstance(path, dict):
                    path = path.get("items")
                if not isinstance(path, str) or not path.strip():
                    raise ValueError("仅检索评测必须配置实际排名列表路径")
        allowed_changes = set(experiment_allowed_changes or ["target_version_id"])
        unsupported_changes = allowed_changes - {"target_version_id", "rag_mode"}
        if unsupported_changes:
            raise ValueError(
                f"unsupported experiment allowed changes: {sorted(unsupported_changes)}"
            )
        if selected_mode != benchmark.rag_mode and "rag_mode" not in allowed_changes:
            raise ValueError("changing Benchmark rag_mode requires rag_mode in allowed changes")
        if (
            evaluator_version_ids is not None
            and len(evaluator_version_ids) != len(set(evaluator_version_ids))
        ):
            raise ValueError("evaluatorVersionIds must not contain duplicates")
        llm_metric_ids = {
            evaluator_id
            for evaluator_id in (evaluator_version_ids or [])
            if self.repository.get_evaluator(evaluator_id).config.get("requiresLLM")
        }
        wants_project_judge = not judge_ids and (
            evaluator_version_ids is None or bool(llm_metric_ids)
        )
        attached = self._project_judge(dataset.id) if wants_project_judge else None
        attach_trace = (
            evaluator_version_ids is None
            and any(case.case_type == CaseType.AGENT for case in dataset.cases)
            and Capability.TOOLS in target.capabilities
        )
        trace_ids: list[str] = []
        if attach_trace:
            self.ensures_builtin_evaluators()
            trace_ids = [self._evaluator_id(name) for name in _AGENT_TRACE_METRICS]
        selected_evaluators, judge_ids = resolve_run_metrics(
            requested=evaluator_version_ids,
            benchmark_ids=list(benchmark.evaluator_version_ids),
            rubric_id=attached[0] if attached else None,
            project_judge_id=attached[1] if attached else None,
            supplied_judge_ids=judge_ids,
            llm_metric_ids=llm_metric_ids,
            trace_metric_ids=trace_ids,
            attach_trace=attach_trace,
        )
        compatibility = self.rag_compatibility(
            benchmark_version_id=benchmark_version_id,
            target_version_id=target_version_id,
            rag_mode=selected_mode,
            evaluator_version_ids=selected_evaluators,
            judge_config_version_ids=judge_ids,
        )
        if compatibility["incompatibleMetrics"]:
            raise ValueError(
                f"target/evaluator RAG compatibility failed: {compatibility['incompatibleMetrics']}"
            )
        if any(case.case_type == CaseType.AGENT for case in dataset.cases):
            agent_compatibility = self.agent_compatibility(
                benchmark_version_id=benchmark_version_id,
                target_version_id=target_version_id,
                evaluator_version_ids=selected_evaluators,
                judge_config_version_ids=judge_ids,
            )
            if agent_compatibility["incompatibleMetrics"]:
                raise ValueError(
                    "target/evaluator Agent compatibility failed: "
                    f"{agent_compatibility['incompatibleMetrics']}"
                )
        if (
            selected_mode
            in {
                RagEvaluationMode.RETRIEVAL_ONLY,
                RagEvaluationMode.END_TO_END,
            }
            and Capability.RETRIEVAL not in target.capabilities
        ):
            raise ValueError(f"{selected_mode.value} requires target capability RETRIEVAL")
        spec = RunSpec(
            name=run_name,
            dataset_version_id=dataset.id,
            benchmark_version_id=benchmark_version_id,
            target_version_id=target_version_id,
            evaluator_version_ids=selected_evaluators,
            judge_config_version_ids=judge_ids,
            rag_mode=selected_mode,
            experiment=ExperimentSpec(
                name=experiment_name or run_name,
                allowed_changes=allowed_changes,
            ),
            max_concurrency=max_concurrency,
            timeout_seconds=timeout_seconds,
            max_attempts=max_attempts,
            evaluator_max_attempts=evaluator_max_attempts,
            seed=seed,
            workflow_id=workflow_id,
        )
        run = EvaluationRun(id=spec.id, spec=spec)
        trials = [
            Trial(
                run_id=run.id,
                case_key=case.case_key,
                trial_index=trial_index,
                seed=derive_seed(seed, case.case_key, trial_index),
            )
            for case in dataset.cases
            for trial_index in range(benchmark.trials_per_case)
        ]
        self.repository.create_run(
            run,
            trials,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_json={"id": run.id},
        )
        return run, trials

    def start_run(
        self,
        *,
        name: str | None,
        benchmark_version_id: str | None,
        dataset_version_id: str | None,
        target_version_id: str,
        idempotency_key: str,
        **options: Any,
    ) -> tuple[EvaluationRun, list[Trial]]:
        """Create a run from a dataset or a Benchmark; the Benchmark is optional."""
        if (benchmark_version_id is None) == (dataset_version_id is None):
            raise ValueError("请选择一份数据集，或者在高级选项里选一个 Benchmark")
        if benchmark_version_id is not None:
            return self.create_run(
                name=name,
                benchmark_version_id=benchmark_version_id,
                target_version_id=target_version_id,
                idempotency_key=idempotency_key,
                **options,
            )
        request_hash = content_hash(
            {
                "name": name,
                "datasetVersionId": dataset_version_id,
                "targetVersionId": target_version_id,
                "options": {
                    key: value.value if isinstance(value, RagEvaluationMode) else value
                    for key, value in options.items()
                },
            }
        )
        existing = self.repository.get_idempotency(idempotency_key, request_hash)
        if existing:
            return self.repository.get_run(existing["id"]), self.repository.list_trials(
                existing["id"]
            )
        cases = self.repository.get_dataset(dataset_version_id).cases
        if not cases:
            raise ValueError("这份数据集没有用例")
        retrieval = options.get("rag_mode") == RagEvaluationMode.RETRIEVAL_ONLY
        if retrieval:
            if any(case.case_type != CaseType.RAG for case in cases):
                raise ValueError("仅检索评测需要全部用例为 RAG")
            self._check_retrieval_cases(cases)
            if options.get("judge_config_version_ids"):
                raise ValueError('数据集直建仅评检索，使用 Judge 或其他模式请选 Benchmark')
        run, trials = self.create_run(
            name=name,
            benchmark_version_id=self._dataset_benchmark(dataset_version_id, retrieval=retrieval),
            target_version_id=target_version_id,
            idempotency_key=f"{idempotency_key}:run"[:200],
            **options,
        )
        self.repository.save_idempotency(idempotency_key, request_hash, {"id": run.id})
        return run, trials

    @staticmethod
    def _check_retrieval_cases(cases: list[Any]) -> None:
        from evalhub.domain.models import RagExpected

        for index, case in enumerate(cases, 1):
            expected = case.evaluation_context.expected
            if not (case.target_input.query or '').strip():
                raise ValueError(f'第 {index} 条缺少问题')
            if not isinstance(expected, RagExpected) or not expected.evidence:
                raise ValueError(f'第 {index} 条缺少标准检索证据')

    def _dataset_benchmark(self, dataset_version_id: str, *, retrieval: bool = False) -> str:
        benchmark_name = f"数据集 {dataset_version_id[:8]}·自动"
        metrics = ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"] if retrieval else []
        mode = RagEvaluationMode.RETRIEVAL_ONLY if retrieval else None
        if retrieval:
            benchmark_name += f'·检索@{KB_TOP_K}'
        reusable = next(
            (
                version["id"]
                for row in self.repository.list_benchmarks()
                if row.get("name") == benchmark_name
                for version in self.repository.list_versions("benchmark", str(row["id"]))
                if version["status"] == "PUBLISHED"
                and self.repository.get_benchmark(version["id"]).dataset_version_id
                == dataset_version_id
                and (not retrieval or (
                    self.repository.get_benchmark(version['id']).rag_mode == mode
                    and self.repository.get_benchmark(version['id']).evaluator_version_ids
                    == [self._evaluator_id(name) for name in metrics]
                ))
            ),
            None,
        )
        if reusable is not None:
            return str(reusable)
        benchmark_id = next(
            (
                str(row["id"])
                for row in self.repository.list_benchmarks()
                if row.get("name") == benchmark_name
            ),
            None,
        ) or self.create_benchmark(
            name=benchmark_name,
            benchmark_type="RAG" if retrieval else "MIXED",
            description="创建测评时按数据集自动生成；指标在任务里选。",
        )
        benchmark = self.create_benchmark_version(
            benchmark_id=benchmark_id,
            dataset_version_id=dataset_version_id,
            evaluator_names=metrics,
            trials_per_case=1,
            threshold_policy={},
            rag_mode=mode,
            publish=True,
        )
        return benchmark.id

    def _latest_metric_results(self, run_id: str) -> list[dict[str, Any]]:
        """Newest result per metric. A later rescore does not hide the original judge score."""
        rows: list[dict[str, Any]] = []
        for trial in self.repository.list_trials(run_id):
            if trial.execution_result_id is None:
                continue
            chosen: dict[str, Any] = {}
            for batch in self.repository.list_batches(trial.execution_result_id):
                for result in self.repository.list_results(batch.id):
                    chosen[result.score.metric_key] = result
            for result in chosen.values():
                rows.append(
                    {
                        "trialId": trial.id,
                        "trialIndex": trial.trial_index,
                        "caseKey": trial.case_key,
                        "metricKey": result.score.metric_key,
                        "status": result.status.value,
                        "value": result.score.value.numeric,
                        "normalized": result.score.normalized,
                        "ratio": metric_ratio(
                            result.score.metric_key,
                            result.status.value,
                            result.score.evidence,
                        ),
                        "reason": _metric_note(result),
                    }
                )
        return rows

    def _evaluator_id(self, name: str) -> str:
        return next(
            str(row["id"])
            for row in self.repository.list_evaluator_versions()
            if row["name"] == name
        )

    def rag_compatibility(
        self,
        *,
        benchmark_version_id: str,
        target_version_id: str,
        rag_mode: RagEvaluationMode | None,
        evaluator_version_ids: list[str] | None,
        judge_config_version_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        benchmark = self.repository.get_benchmark(benchmark_version_id)
        target = self.repository.get_target(target_version_id)
        mode = rag_mode or benchmark.rag_mode
        selected_ids = list(dict.fromkeys(evaluator_version_ids or benchmark.evaluator_version_ids))
        judge_ids = judge_config_version_ids or []
        if len(judge_ids) > 1:
            raise ValueError("a Run currently supports at most one JudgeConfig")
        judge = self.repository.get_judge_config(judge_ids[0]) if judge_ids else None
        provided_fields = {"case.evaluationContext.expected"}
        if Capability.RETRIEVAL in target.capabilities:
            provided_fields.add("execution.retrieval.items")
        if target.adapter_name == "advanced-rag" or target.adapter_config.get(
            "provides_actual_generation_contexts"
        ):
            provided_fields.add("execution.retrieval.actualGenerationContexts")
        if mode != RagEvaluationMode.RETRIEVAL_ONLY:
            provided_fields.add("execution.output")
            provided_fields.add("execution.output.answer")
            if _target_provides_citations(target):
                provided_fields.add("execution.output.citations")
        available = []
        incompatible = []
        missing_fields: dict[str, list[str]] = {}
        for evaluator_id in selected_ids:
            evaluator = self.repository.get_evaluator(evaluator_id)
            unavailable_reasons = []
            if evaluator.name.startswith("ragas_") and judge and not judge.provider_version_id:
                unavailable_reasons.append("Ragas requires a JudgeConfig with a provider version")
            if mode and evaluator.supported_modes and mode not in evaluator.supported_modes:
                unavailable_reasons.append(f"unsupported mode {mode.value}")
            if (
                (
                    evaluator.name.startswith("ragas_")
                    or evaluator.config.get("implementation") == "judge"
                )
                and evaluator.config.get("requiresLLM")
                and not judge_config_version_ids
            ):
                unavailable_reasons.append("LLM metric requires a judge config")
            if (
                evaluator.name.startswith("ragas_")
                and evaluator.config.get("requiresEmbedding")
                and not target.adapter_config.get("embedding_provider_version_id")
            ):
                unavailable_reasons.append("Ragas metric requires an embedding provider")
            missing_capabilities = sorted(
                capability.value
                for capability in evaluator.required_capabilities
                if capability not in target.capabilities
            )
            if missing_capabilities:
                unavailable_reasons.append(f"missing capabilities {missing_capabilities}")
            absent_fields = (
                sorted(
                    field
                    for field in evaluator.required_fields
                    if field.startswith("execution.") and field not in provided_fields
                )
                if mode is not None
                else []
            )
            missing_fields[evaluator.id] = absent_fields
            if absent_fields:
                unavailable_reasons.append(f"missing fields {absent_fields}")
            if unavailable_reasons:
                incompatible.append(
                    {
                        "evaluatorVersionId": evaluator.id,
                        "name": evaluator.name,
                        "reasons": unavailable_reasons,
                        "requiredFields": absent_fields,
                    }
                )
            else:
                available.append(
                    {
                        "evaluatorVersionId": evaluator.id,
                        "name": evaluator.name,
                        "requiredFields": absent_fields,
                    }
                )
        return {
            "ragMode": mode.value if mode else None,
            "targetCapabilities": sorted(item.value for item in target.capabilities),
            "availableMetrics": available,
            "incompatibleMetrics": incompatible,
            "missingFields": missing_fields,
        }

    def agent_compatibility(
        self,
        *,
        benchmark_version_id: str,
        target_version_id: str,
        evaluator_version_ids: list[str] | None = None,
        judge_config_version_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        benchmark = self.repository.get_benchmark(benchmark_version_id)
        target = self.repository.get_target(target_version_id)
        selected_ids = list(dict.fromkeys(evaluator_version_ids or benchmark.evaluator_version_ids))
        judge_ids = judge_config_version_ids or []
        provided_fields = {
            "case.evaluationContext.expected",
            "execution.output",
            "execution.output.answer",
        }
        if (
            target.adapter_name
            in {
                "scripted-agent",
                "openai-compatible-agent",
                "deterministic-bm25-rag",
                "advanced-rag",
                "customs-gateway",
            }
            or target.adapter_config.get("provides_environment_snapshot")
            or target.adapter_config.get("response_mapping", {}).get("environmentSnapshot")
        ):
            provided_fields.add("execution.environmentSnapshot.state")
        if Capability.TOOLS in target.capabilities:
            provided_fields.update({"execution.toolCalls", "execution.toolCalls.arguments"})
        if Capability.TRACE in target.capabilities:
            provided_fields.update(
                {
                    "execution.trace",
                    "execution.agentSteps",
                    "execution.llmCalls",
                }
            )
        if target.adapter_config.get("black_box"):
            provided_fields = {
                "case.evaluationContext.expected",
                "execution.output",
                "execution.output.answer",
            }
        available = []
        incompatible = []
        for evaluator_id in selected_ids:
            evaluator = self.repository.get_evaluator(evaluator_id)
            reasons = []
            if target.adapter_name == "configurable-http" and str(
                target.adapter_config.get("agent_execution_mode", "")
            ).upper() not in {"MOCK", "TEST", "SANDBOX"}:
                reasons.append("Agent HTTP targets require explicit MOCK/TEST/SANDBOX mode")
            missing_fields = sorted(
                field
                for field in evaluator.required_fields
                if field.startswith("execution.")
                and not any(
                    field == provided
                    or field.startswith(f"{provided}.")
                    or provided.startswith(f"{field}.")
                    for provided in provided_fields
                )
            )
            if missing_fields:
                reasons.append(f"missing fields {missing_fields}")
            if evaluator.config.get("requiresLLM") and not judge_ids:
                reasons.append("evaluator requires a judge config")
            if evaluator.name.startswith("deepeval_"):
                try:
                    __import__("deepeval")
                except ImportError:
                    reasons.append("optional dependency 'deepeval' is not installed")
            item = {
                "evaluatorVersionId": evaluator.id,
                "name": evaluator.name,
                "requiredFields": missing_fields,
                "reasons": reasons,
            }
            if reasons:
                incompatible.append(item)
            else:
                available.append(item)
        return {
            "targetCapabilities": sorted(item.value for item in target.capabilities),
            "availableMetrics": available,
            "incompatibleMetrics": incompatible,
        }

    def rescore(
        self,
        *,
        run_id: str,
        execution_result_id: str,
        evaluator_version_ids: list[str],
        idempotency_key: str,
        judge_config_version_id: str | None = None,
    ) -> dict[str, Any]:
        self.repository.get_run(run_id)
        execution = self.repository.get_execution(execution_result_id)
        if not is_scorable(execution):
            raise ValueError(f"执行失败（{execution.status.value}）的结果不能评分")
        for evaluator_id in evaluator_version_ids:
            self.repository.get_evaluator(evaluator_id)
        if judge_config_version_id:
            self.repository.get_judge_config(judge_config_version_id)
        request_hash = content_hash(
            {
                "runId": run_id,
                "executionResultId": execution_result_id,
                "evaluatorVersionIds": evaluator_version_ids,
                "judgeConfigVersionId": judge_config_version_id,
            }
        )
        response = {
            "runId": run_id,
            "executionResultId": execution_result_id,
            "eventId": new_id(),
        }
        payload: dict[str, Any] = {
            "runId": run_id,
            "executionId": execution_result_id,
            "evaluatorVersionIds": evaluator_version_ids,
        }
        if judge_config_version_id:
            payload["judgeConfigVersionId"] = judge_config_version_id
        event = OutboxEvent(
            id=response["eventId"],
            project_id=self.repository.project_id,
            event_type="RESCORE_EXECUTION",
            aggregate_type="EXECUTION_RESULT",
            aggregate_id=execution_result_id,
            payload=payload,
            status=OutboxEventStatus.READY,
            idempotency_key=f"rescore:{run_id}:{execution_result_id}:{idempotency_key}",
        )
        return self.repository.enqueue_outbox_event(
            event,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_json=response,
        )

    def judge_score_run(
        self,
        *,
        run_id: str,
        standard_id: str | None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Rescore saved answers: the lane's judge, plus the run's other metrics."""
        run = self.repository.get_run(run_id)
        model, standard, judge_id = self._scoring_judge(run.spec.dataset_version_id, standard_id)
        self.ensures_builtin_evaluators()
        rubric_id = self._evaluator_id("rubric_judge")
        metric_ids = list(dict.fromkeys([*run.spec.evaluator_version_ids, rubric_id]))
        executions = [
            trial.execution_result_id
            for trial in self.repository.list_trials(run_id)
            if trial.execution_result_id
            and is_scorable(self.repository.get_execution(trial.execution_result_id))
        ]
        if not executions:
            raise ValueError("这次运行没有可评分的执行结果")
        for execution_id in executions:
            self.rescore(
                run_id=run_id,
                execution_result_id=execution_id,
                evaluator_version_ids=metric_ids,
                idempotency_key=f"{idempotency_key}:{execution_id}"[:200],
                judge_config_version_id=judge_id,
            )
        return {
            "runId": run_id,
            "judgeConfigVersionId": judge_id,
            "model": model.get("modelId"),
            "modelName": model.get("name"),
            "standard": standard["name"],
            "queued": len(executions),
        }

    def _scoring_judge(
        self,
        dataset_version_id: str,
        standard_id: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any], str]:
        lane = self._scoring_lane(dataset_version_id)
        model = self._active_judge_model(lane)
        if model is None:
            raise ValueError(f"模型配置里还没有使用中的 {lane} 打分模型")
        standard = one_standard(self.repository.list_evaluation_standards(), lane)
        if standard_id is not None and standard_id != standard["id"]:
            raise ValueError("打分只能使用这一系统对应的那一条提示词")
        return model, standard, self._judge_config_for(model, standard)

    def _project_judge(self, dataset_version_id: str) -> tuple[str, str] | None:
        """The project's prompt and active model for this dataset, when both exist."""
        try:
            _model, _standard, judge_id = self._scoring_judge(dataset_version_id, None)
        except ValueError:
            return None
        self.ensures_builtin_evaluators()
        return self._evaluator_id("rubric_judge"), judge_id

    def judge_scores(self, run_id: str) -> list[dict[str, Any]]:
        """Latest rubric score of every trial.

        A later rescore of process metrics still carries the run's judge config,
        so the newest judge-tagged batch is not always the prompt score.
        """
        rows = []
        for trial in self.repository.list_trials(run_id):
            row: dict[str, Any] = {
                "trialId": trial.id,
                "caseKey": trial.case_key,
                "executionResultId": trial.execution_result_id,
                "batchId": None,
                "status": None,
                "score": None,
                "reason": None,
                "judgeConfigVersionId": None,
                "error": None,
            }
            if trial.execution_result_id:
                batches = sorted(
                    (
                        batch
                        for batch in self.repository.list_batches(trial.execution_result_id)
                        if batch.judge_config_version_ids
                    ),
                    key=lambda item: item.created_at,
                    reverse=True,
                )
                if batches:
                    batch = batches[0]
                    newest_results = self.repository.list_results(batch.id)
                    rubric = _rubric_result(newest_results)
                    if rubric is None and newest_results:
                        for older in batches[1:]:
                            found = _rubric_result(self.repository.list_results(older.id))
                            if found is not None:
                                batch = older
                                rubric = found
                                break
                    row.update(
                        batchId=batch.id,
                        status=batch.status.value,
                        judgeConfigVersionId=batch.judge_config_version_ids[0],
                    )
                    if rubric is not None:
                        row.update(
                            status=rubric.status.value,
                            score=rubric.score.normalized,
                            reason=rubric.score.reason,
                            error=rubric.error.message if rubric.error else None,
                        )
            rows.append(row)
        return rows

    def run_board(
        self,
        *,
        lane: str | None,
        status: str | None,
        query: str | None,
        newest_first: bool,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        """Runs of the project with their lane, dataset, target and judge score summary."""
        dataset_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_datasets()
        }
        target_parents = {
            str(row["id"]): row for row in self.repository.list_targets()
        }
        benchmark_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_benchmarks()
        }
        datasets: dict[str, tuple[str | None, str | None, int]] = {}
        targets: dict[str, dict[str, Any]] = {}
        benchmarks: dict[str, tuple[str | None, int | None]] = {}
        rows = []
        for run in self.repository.list_runs(limit=1000):
            dataset_id = run.spec.dataset_version_id
            if dataset_id not in datasets:
                try:
                    dataset = self.repository.get_dataset(dataset_id)
                    kinds = {case.case_type.value for case in dataset.cases}
                    run_lane = next(
                        (item for item in ("AGENT", "RAG", "LLM") if item in kinds), None
                    )
                    datasets[dataset_id] = (
                        run_lane,
                        dataset_names.get(dataset.dataset_id),
                        dataset.version,
                    )
                except Exception:  # noqa: BLE001
                    datasets[dataset_id] = (None, None, 0)
            target_id = run.spec.target_version_id
            if target_id not in targets:
                try:
                    version = self.repository.get_target(target_id)
                    parent = target_parents.get(version.target_id, {})
                    targets[target_id] = {
                        "targetId": version.target_id,
                        "targetName": parent.get("name"),
                        "targetType": parent.get("targetType"),
                        "targetTypeLabel": target_type_label(parent.get("targetType")),
                        "targetDisplayName": canonical_target_name(
                            parent.get("name"),
                            parent.get("targetType"),
                        ),
                        "targetVersion": version.version,
                    }
                except Exception:  # noqa: BLE001
                    targets[target_id] = {
                        "targetId": None,
                        "targetName": None,
                        "targetType": None,
                        "targetTypeLabel": "未分类",
                        "targetDisplayName": "未知系统",
                        "targetVersion": None,
                    }
            benchmark_version_id = run.spec.benchmark_version_id
            if benchmark_version_id not in benchmarks:
                try:
                    benchmark_version = self.repository.get_benchmark(benchmark_version_id)
                    benchmarks[benchmark_version_id] = (
                        benchmark_names.get(benchmark_version.benchmark_id),
                        benchmark_version.version,
                    )
                except Exception:  # noqa: BLE001
                    benchmarks[benchmark_version_id] = (None, None)
            run_lane, dataset_name, dataset_version = datasets[dataset_id]
            benchmark_name, benchmark_version = benchmarks[benchmark_version_id]
            target = targets[target_id]
            finished = run.finished_at
            started = run.started_at
            rows.append(
                {
                    "id": run.id,
                    "name": run.spec.name,
                    "status": run.status.value,
                    "lane": run_lane,
                    "datasetName": dataset_name,
                    "datasetVersion": dataset_version or None,
                    "targetId": target["targetId"],
                    "targetName": target["targetName"],
                    "targetType": target["targetType"],
                    "targetTypeLabel": target["targetTypeLabel"],
                    "targetDisplayName": target["targetDisplayName"],
                    "targetVersion": target["targetVersion"],
                    "benchmarkVersionId": benchmark_version_id,
                    "benchmarkName": benchmark_name,
                    "benchmarkVersion": benchmark_version,
                    "judged": bool(run.spec.judge_config_version_ids),
                    "createdAt": run.created_at.isoformat(),
                    "startedAt": started.isoformat() if started else None,
                    "finishedAt": finished.isoformat() if finished else None,
                    "durationSeconds": (finished - (started or run.created_at)).total_seconds()
                    if finished
                    else None,
                    "spec": run.spec.model_dump(mode="json"),
                }
            )
        assign_pipeline_codes(rows)
        for row in rows:
            row["canonicalName"] = canonical_run_title(
                pipeline_code="",
                target_display_name=row.get("targetDisplayName"),
                target_version=row.get("targetVersion"),
                plan_name=row.get("benchmarkName") or row.get("datasetName"),
            )
            row["displayName"] = canonical_run_title(
                pipeline_code=row.get("pipelineCode"),
                target_display_name=row.get("targetDisplayName"),
                target_version=row.get("targetVersion"),
                plan_name=row.get("benchmarkName") or row.get("datasetName"),
            )
        lane_counts = {"ALL": len(rows)}
        for row in rows:
            key = row["lane"] or "OTHER"
            lane_counts[key] = lane_counts.get(key, 0) + 1
        in_lane = [row for row in rows if not lane or (row["lane"] or "OTHER") == lane]
        status_counts: dict[str, int] = {}
        for row in in_lane:
            status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
        needle = (query or "").strip().lower()
        statuses = {item for item in (status or "").split(",") if item}
        selected = [
            row
            for row in in_lane
            if (not statuses or row["status"] in statuses)
            and (
                not needle
                or needle in str(row["name"]).lower()
                or needle in str(row.get("displayName") or "").lower()
                or needle in str(row["datasetName"] or "").lower()
                or needle in str(row.get("targetDisplayName") or "").lower()
                or needle in str(row.get("pipelineCode") or "").lower()
                or needle in row["id"]
            )
        ]
        selected.sort(key=lambda row: row["createdAt"], reverse=newest_first)
        start = (page - 1) * page_size
        items = selected[start : start + page_size]
        for row in items:
            scores = [
                item["score"]
                for item in self.judge_scores(row["id"])
                if item["score"] is not None
            ]
            row["scoredCount"] = len(scores)
            row["averageScore"] = sum(scores) / len(scores) if scores else None
            _attach_trial_progress(row, self.repository.list_trials(row["id"]))
        return {
            "data": items,
            "pagination": {"page": page, "pageSize": page_size, "total": len(selected)},
            "laneCounts": lane_counts,
            "statusCounts": status_counts,
        }

    def _active_judge_model(self, lane: str) -> dict[str, Any] | None:
        return next(
            (
                row
                for row in self.repository.list_model_provider_versions()
                if row.get("purpose") == ModelProviderPurpose.JUDGE.value
                and row.get("caseType") == lane
                and row.get("active")
            ),
            None,
        )

    def _assistant_card(self, dataset_version_id: str) -> dict[str, Any]:
        try:
            lane = self._scoring_lane(dataset_version_id)
        except ValueError:
            return {"lane": None, "modelName": None, "available": False}
        model = self._active_judge_model(lane)
        return {
            "lane": lane,
            "modelName": None if model is None else model.get("name"),
            "available": model is not None,
        }

    def _judge_provider(self, provider: ModelProviderVersion) -> OpenAICompatibleJudgeProvider:
        defaults = {
            "timeout_seconds": provider.timeout_seconds,
            "max_tokens": provider.max_tokens,
            "temperature": provider.temperature,
            **provider.extra_params,
        }
        return OpenAICompatibleJudgeProvider(
            base_url=provider.base_url,
            secret_ref=provider.secret_ref,
            secret_resolver=EnvSecretResolver(),
            default_generation_params={
                key: value for key, value in defaults.items() if value is not None
            },
            policy=EndpointPolicy(
                allowed_hosts=effective_allowed_hosts(
                    provider.allowed_hosts,
                    self.settings.allowed_model_hosts,
                ),
                allow_private_networks=self.settings.allow_private_targets,
            ),
            policy_config=provider.extra_params,
        )

    async def analyze_run(self, run_id: str) -> dict[str, Any]:
        """Ask the lane's active scoring model to explain numbers already computed."""
        run = self.repository.get_run(run_id)
        lane = self._scoring_lane(run.spec.dataset_version_id)
        model = self._active_judge_model(lane)
        if model is None:
            raise ValueError(f"模型配置里还没有使用中的 {lane} 打分模型")
        provider_version = self.repository.get_model_provider_version(str(model["id"]))
        try:
            summary = self.repository.get_summary(run_id).model_dump(mode="json")
        except RepositoryError:
            summary = None
        brief = analysis_brief(
            lane=lane,
            status=run.status.value,
            summary=summary,
            metric_results=self._latest_metric_results(run_id),
            judge_scores=self.judge_scores(run_id),
        )
        response = await self._judge_provider(provider_version).invoke(
            JudgeRequest(
                prompt=analysis_prompt(lane, brief),
                response_schema=ANALYSIS_RESPONSE_SCHEMA,
                model=provider_version.model_id,
                generation_params={
                    "temperature": 0.2,
                    "max_tokens": 800,
                    "timeout_seconds": provider_version.timeout_seconds,
                },
            ),
            EvaluationRuntime(timeout_seconds=provider_version.timeout_seconds),
        )
        return {
            "lane": lane,
            "modelName": model.get("name"),
            **read_analysis(response),
        }

    def _scoring_lane(self, dataset_version_id: str) -> str:
        dataset = self.repository.get_dataset(dataset_version_id)
        kinds = {case.case_type.value for case in dataset.cases}
        for lane in ("AGENT", "RAG", "LLM"):
            if lane in kinds:
                return lane
        raise ValueError("这次运行的用例没有 RAG、LLM 或 Agent 类型")

    def _judge_config_for(self, model: dict[str, Any], standard: dict[str, Any]) -> str:
        prompt = str(standard["promptTemplate"])
        for row in self.repository.list_judge_configs():
            if row.get("providerVersionId") == model["id"] and row.get("promptTemplate") == prompt:
                return str(row["id"])
        fingerprint = content_hash({"model": model["id"], "prompt": prompt})[:8]
        config = self.create_judge_config(
            name=f"{model.get('name')}·{standard['name']}·{fingerprint}"[:200],
            provider_version_id=model["id"],
            model="",
            prompt_template=prompt,
            generation_params={},
            response_schema=SCORE_RESPONSE_SCHEMA,
        )
        return config.id

    def run_progress(self, run_id: str) -> dict[str, Any]:
        run = self.repository.get_run(run_id)
        trials = self.repository.list_trials(run_id)
        summary = None
        if run.status.value in {
            "COMPLETED",
            "COMPLETED_WITH_ERRORS",
            "INCOMPLETE",
            "CANCELLED",
        }:
            try:
                summary = self.repository.get_summary(run_id).model_dump(mode="json")
            except RepositoryError:
                summary = None
        return {
            "runId": run_id,
            "status": run.status.value,
            "totalTrials": len(trials),
            "pending": sum(item.status.value == "PENDING" for item in trials),
            "running": sum(item.status.value == "RUNNING" for item in trials),
            "completed": sum(item.status.value == "COMPLETED" for item in trials),
            "failed": sum(
                item.status.value in {"TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"}
                for item in trials
            ),
            "incomplete": sum(item.status.value == "INCOMPLETE" for item in trials),
            "cancelled": sum(item.status.value == "CANCELLED" for item in trials),
            "summary": summary,
            "lane": self._assistant_card(run.spec.dataset_version_id)["lane"],
        }

    def run_attributions(self, run_id: str) -> list[dict[str, Any]]:
        run = self.repository.get_run(run_id)
        dataset = self.repository.get_dataset(run.spec.dataset_version_id)
        cases = {case.case_key: case for case in dataset.cases}
        trials = self.repository.list_trials(run_id)
        return self._rag_attributions(cases, trials, self.repository.report_executions(trials))

    def _rag_attributions(self, cases, trials, executions):
        batches = self.repository.report_results(
            {t.evaluation_batch_id for t in trials if t.evaluation_batch_id}
        )
        attributions = []
        for trial in trials:
            case = cases.get(trial.case_key)
            if case is None:
                continue
            execution = executions.get(trial.execution_result_id)
            results = batches.get(trial.evaluation_batch_id, [])
            attribution = attribute_rag_trial(
                trial=trial,
                case=case,
                execution=execution,
                results=results,
            )
            if attribution is not None:
                attributions.append(attribution.model_dump(mode="json"))
        return attributions

    def run_agent_attributions(self, run_id: str) -> list[dict[str, Any]]:
        run = self.repository.get_run(run_id)
        dataset = self.repository.get_dataset(run.spec.dataset_version_id)
        cases = {case.case_key: case for case in dataset.cases if case.case_type == CaseType.AGENT}
        attributions = []
        for trial in self.repository.list_trials(run_id):
            case = cases.get(trial.case_key)
            if case is None:
                continue
            execution = (
                self.repository.get_execution(trial.execution_result_id)
                if trial.execution_result_id
                else None
            )
            results = (
                self.repository.list_results(trial.evaluation_batch_id)
                if trial.evaluation_batch_id
                else []
            )
            attributions.extend(
                item.model_dump(mode="json")
                for item in attribute_agent_trial(
                    trial=trial,
                    case=case,
                    execution=execution,
                    results=results,
                )
            )
        return attributions

    def run_agent_stability(self, run_id: str) -> dict[str, Any]:
        run = self.repository.get_run(run_id)
        if run.spec.rag_mode == RagEvaluationMode.RETRIEVAL_ONLY:
            return build_stability_from_records(
                trials=[], executions=[], batches=[], results=[], k=1
            ).model_dump(mode="json")
        target = self.repository.get_target(run.spec.target_version_id)
        trials = self.repository.list_trials(run_id)
        executions = [
            self._agent_telemetry_compat(
                self.repository.get_execution(trial.execution_result_id), target.adapter_name
            )
            for trial in trials
            if trial.execution_result_id
        ]
        batches = [
            batch
            for execution in executions
            for batch in self.repository.list_batches(execution.id)
        ]
        results = [result for batch in batches for result in self.repository.list_results(batch.id)]
        k = max((trial.trial_index + 1 for trial in trials), default=1)
        return build_stability_from_records(
            trials=trials,
            executions=executions,
            batches=batches,
            results=results,
            k=k,
        ).model_dump(mode="json")

    @staticmethod
    def _agent_telemetry_compat(execution, adapter_name: str):
        if (
            adapter_name == "configurable-http"
            and execution.result_schema_version < 3
            and execution.tool_calls_collected is True
            and not execution.tool_calls
        ):
            return execution.model_copy(update={"tool_calls_collected": None})
        return execution

    def run_trace_analysis(self, run_id: str) -> dict[str, Any]:
        """Per-case stage timings read from saved executions; the target is not called."""
        run = self.repository.get_run(run_id)
        try:
            adapter_name = self.repository.get_target(run.spec.target_version_id).adapter_name
        except RepositoryError:
            adapter_name = ""
        stage_groups = _ADAPTER_STAGE_GROUPS.get(adapter_name)
        rows = [
            case_trace_row(
                (
                    self.repository.get_execution(trial.execution_result_id)
                    if trial.execution_result_id
                    else None
                ),
                trial_id=trial.id,
                case_key=trial.case_key,
                trial_index=trial.trial_index,
                trial_status=trial.status.value,
                stage_groups=stage_groups,
            )
            for trial in self.repository.list_trials(run_id)
        ]
        return {
            "runId": run.id,
            "pipelineCode": self._pipeline_codes().get(str(run.id)),
            "name": run.spec.name,
            "status": run.status.value,
            "stages": stage_order(rows),
            "cases": rows,
        }

    def agent_trace_view(
        self,
        *,
        run_id: str,
        execution_result_id: str,
    ) -> dict[str, Any]:
        execution = self.repository.get_execution(execution_result_id)
        run = self.repository.get_run(run_id)
        target = self.repository.get_target(run.spec.target_version_id)
        execution = self._agent_telemetry_compat(execution, target.adapter_name)
        trial = next(
            (
                item
                for item in self.repository.list_trials(run_id)
                if item.execution_result_id == execution_result_id
            ),
            None,
        )
        if trial is None:
            raise RepositoryError("execution result is not associated with run")
        batch = (
            self.repository.get_batch(trial.evaluation_batch_id)
            if trial.evaluation_batch_id
            else self.repository.get_main_batch_for_trial(trial.id)
        )
        results = self.repository.list_results(batch.id) if batch is not None else []
        return build_agent_trace_view(execution, results)

    def list_trace_records(
        self,
        *,
        page: int,
        page_size: int,
        query: str | None,
        group_by: str | None = None,
        hide_legacy: bool = False,
        lane: str | None = None,
    ) -> dict[str, Any]:
        codes = self._pipeline_codes()
        run_lanes = self._run_lanes() if lane else {}
        items = []
        for saved in self.repository.list_saved_traces():
            summary = trace_record_summary(*saved)
            summary["pipelineCode"] = codes.get(str(summary["runId"]))
            if hide_legacy and summary["legacy"]:
                continue
            if lane and (run_lanes.get(str(summary["runId"])) or "OTHER") != lane:
                continue
            if matches_trace_query(summary, query or ""):
                items.append(summary)
        if group_by == "run":
            labels = self._trace_run_labels(codes)
            items = group_trace_records(
                items,
                lambda run_id: labels.get(
                    run_id,
                    {
                        "runName": None,
                        "runStatus": None,
                        "runCreatedAt": None,
                        "canonicalName": None,
                        "displayName": None,
                    },
                ),
            )
        start = (page - 1) * page_size
        return {
            "data": items[start : start + page_size],
            "pagination": {
                "page": page,
                "pageSize": page_size,
                "hasMore": start + page_size < len(items),
                "total": len(items),
            },
        }

    def _pipeline_codes(self) -> dict[str, str]:
        rows = [
            {"id": run.id, "createdAt": run.created_at.isoformat()}
            for run in self.repository.list_runs(limit=1000)
        ]
        assign_pipeline_codes(rows)
        return {str(row["id"]): str(row["pipelineCode"]) for row in rows}

    def _run_lanes(self) -> dict[str, str | None]:
        dataset_lanes: dict[str, str | None] = {}
        run_lanes: dict[str, str | None] = {}
        for run in self.repository.list_runs(limit=1000):
            dataset_version_id = run.spec.dataset_version_id
            if dataset_version_id not in dataset_lanes:
                try:
                    dataset = self.repository.get_dataset(dataset_version_id)
                    kinds = {case.case_type.value for case in dataset.cases}
                    dataset_lanes[dataset_version_id] = next(
                        (item for item in ("AGENT", "RAG", "LLM") if item in kinds),
                        None,
                    )
                except Exception:  # noqa: BLE001
                    dataset_lanes[dataset_version_id] = None
            run_lanes[run.id] = dataset_lanes[dataset_version_id]
        return run_lanes

    def _trace_run_labels(self, codes: dict[str, str]) -> dict[str, dict[str, Any]]:
        dataset_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_datasets()
        }
        target_parents = {
            str(row["id"]): row for row in self.repository.list_targets()
        }
        benchmark_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_benchmarks()
        }
        labels: dict[str, dict[str, Any]] = {}
        for run in self.repository.list_runs(limit=1000):
            fallback = {
                "runName": run.spec.name,
                "runStatus": run.status.value,
                "runCreatedAt": run.created_at.isoformat(),
                "canonicalName": None,
                "displayName": run.spec.name,
            }
            try:
                metadata = self._comparison_run_metadata(
                    run,
                    pipeline_code=codes.get(run.id, ""),
                    target_parents=target_parents,
                    benchmark_names=benchmark_names,
                    dataset_names=dataset_names,
                )
            except Exception:  # noqa: BLE001
                labels[run.id] = fallback
                continue
            labels[run.id] = {
                "runName": run.spec.name,
                "runStatus": run.status.value,
                "runCreatedAt": run.created_at.isoformat(),
                "canonicalName": metadata.get("canonicalName"),
                "displayName": metadata.get("displayName") or run.spec.name,
            }
        return labels

    def get_trace_record(self, trace_id: str) -> dict[str, Any]:
        saved = self.repository.get_saved_trace(trace_id)
        if saved is None:
            raise RepositoryError("trace not found")
        detail = trace_record_detail(*saved)
        detail["pipelineCode"] = self._pipeline_codes().get(str(detail["runId"]))
        return detail

    def run_agent_report(self, run_id: str) -> dict[str, Any]:
        run = self.repository.get_run(run_id)
        summary = self.repository.get_summary(run_id).model_dump(mode="json")
        stability = self.run_agent_stability(run_id)
        attributions = self.run_agent_attributions(run_id)
        breakdown: dict[str, int] = {}
        for item in attributions:
            breakdown[item["category"]] = breakdown.get(item["category"], 0) + 1
        return {
            **summary,
            "stability": stability,
            "failureCategories": breakdown,
            "attributions": attributions,
            "caseOutcomes": stability.get("cases", []),
            "metricResults": self._latest_metric_results(run_id),
            **self._report_lane(run),
        }

    def agent_environment_configs(
        self,
        dataset_version_id: str,
    ) -> list[dict[str, Any]]:
        dataset = self.repository.get_dataset(dataset_version_id)
        return [
            {
                "caseKey": case.case_key,
                "availableTools": [
                    tool.get("function", tool).get("name")
                    for tool in case.target_input.tools
                    if tool.get("function", tool).get("name")
                ],
                "environment": (
                    case.environment_initialization.model_dump(mode="json")
                    if case.environment_initialization is not None
                    else None
                ),
            }
            for case in dataset.cases
            if case.case_type == CaseType.AGENT
        ]

    def _report_lane(self, run: EvaluationRun) -> dict[str, Any]:
        card = self._assistant_card(run.spec.dataset_version_id)
        return {"lane": card["lane"], "assistant": card}

    def run_report(self, run_id: str) -> dict[str, Any]:
        run = self.repository.get_run(run_id)
        summary = self.repository.get_summary(run_id).model_dump(mode="json")
        run = self.repository.get_run(run_id)
        dataset = self.repository.get_dataset(run.spec.dataset_version_id)
        cases = {case.case_key: case for case in dataset.cases}
        trials = self.repository.list_trials(run_id)
        executions = self.repository.report_executions(trials)
        attributions = self._rag_attributions(cases, trials, executions)
        counts: dict[str, int] = {}
        for item in attributions:
            category = item["category"]
            counts[category] = counts.get(category, 0) + 1
        if run.spec.rag_mode == RagEvaluationMode.RETRIEVAL_ONLY:
            target = self.repository.get_target(run.spec.target_version_id)
            review_mode = None
            if target.adapter_name == RETRIEVAL_REPLAY:
                review_mode = "离线回放"
            elif target.adapter_name == "electric-kb" or (
                target.adapter_name == "configurable-http"
                and target.adapter_config.get("static_fields", {}).get("top_k") == KB_TOP_K
                and target.adapter_config.get("static_fields", {}).get("kb_id")
            ):
                review_mode = "在线检索"
            if review_mode:
                summary["knowledgeReview"] = {
                    "topK": KB_TOP_K,
                    "questionCount": len({t.case_key for t in trials}),
                    "trialCount": len(trials),
                    "mode": review_mode,
                    "rows": [
                        {
                            **review_row(cases[t.case_key], executions.get(t.execution_result_id)),
                            "caseKey": t.case_key,
                            "trialId": t.id,
                            "executionResultId": t.execution_result_id,
                        }
                        for t in trials
                    ],
                }
        return {
            **summary,
            "failureCategories": counts,
            "attributions": attributions,
            "agentAttributions": self.run_agent_attributions(run_id),
            "agentStability": self.run_agent_stability(run_id),
            "metricResults": self._latest_metric_results(run_id),
            **self._report_lane(run),
        }

    def compare_runs(self, left_run_id: str, right_run_id: str) -> dict[str, Any]:
        left = self.repository.get_run(left_run_id)
        right = self.repository.get_run(right_run_id)
        comparability = compare_runs(left.spec, right.spec)
        pipeline_codes = self._pipeline_codes()
        target_parents = {
            str(row["id"]): row for row in self.repository.list_targets()
        }
        benchmark_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_benchmarks()
        }
        dataset_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_datasets()
        }
        result = build_run_comparison(
            comparability=comparability,
            left=self._comparison_run_metadata(
                left,
                pipeline_code=pipeline_codes.get(left.id, ""),
                target_parents=target_parents,
                benchmark_names=benchmark_names,
                dataset_names=dataset_names,
            ),
            right=self._comparison_run_metadata(
                right,
                pipeline_code=pipeline_codes.get(right.id, ""),
                target_parents=target_parents,
                benchmark_names=benchmark_names,
                dataset_names=dataset_names,
            ),
            left_summary=self._optional_summary(left.id),
            right_summary=self._optional_summary(right.id),
            left_metric_results=self._latest_metric_results(left.id),
            right_metric_results=self._latest_metric_results(right.id),
            left_case_keys={
                trial.case_key for trial in self.repository.list_trials(left.id)
            },
            right_case_keys={
                trial.case_key for trial in self.repository.list_trials(right.id)
            },
        )
        result.update(
            factors=comparison_factors(left.spec, right.spec),
            leftMetrics=self._metric_names(left.spec.evaluator_version_ids),
            rightMetrics=self._metric_names(right.spec.evaluator_version_ids),
        )
        return result

    def run_diagnosis(
        self,
        run_id: str,
        *,
        baseline_run_id: str | None = None,
    ) -> dict[str, Any]:
        run = self.repository.get_run(run_id)
        pipeline_codes = self._pipeline_codes()
        target_parents = {
            str(row["id"]): row for row in self.repository.list_targets()
        }
        benchmark_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_benchmarks()
        }
        dataset_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_datasets()
        }
        metadata = self._comparison_run_metadata(
            run,
            pipeline_code=pipeline_codes.get(run.id, ""),
            target_parents=target_parents,
            benchmark_names=benchmark_names,
            dataset_names=dataset_names,
        )
        if run.started_at and run.finished_at:
            metadata["durationSeconds"] = (
                run.finished_at - run.started_at
            ).total_seconds()
        summary = self._optional_summary(run_id)
        trials = self.repository.list_trials(run_id)
        executions = self.repository.report_executions(trials)
        per_case: dict[str, int] = {}
        for trial in trials:
            per_case[trial.case_key] = per_case.get(trial.case_key, 0) + 1
        trial_counts = {
            "total": len(trials),
            "completed": sum(trial.status.value == "COMPLETED" for trial in trials),
            "failed": sum(
                trial.status.value in {"TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"}
                for trial in trials
            ),
            "incomplete": sum(
                trial.status.value in {"INCOMPLETE", "COMPLETED_WITH_ERRORS"}
                for trial in trials
            ),
            "cancelled": sum(trial.status.value == "CANCELLED" for trial in trials),
            "withExecution": sum(
                trial.execution_result_id is not None for trial in trials
            ),
            "maxTrialsPerCase": max(per_case.values(), default=0),
        }
        trace_summary = summarize_trace_coverage(
            trials=trials,
            executions=executions,
        )
        attribution_rows = [
            *self.run_attributions(run_id),
            *self.run_agent_attributions(run_id),
        ]
        deduped: dict[tuple[str, str, str], dict[str, Any]] = {}
        for row in attribution_rows:
            key = (
                str(row.get("caseKey") or ""),
                str(row.get("category") or ""),
                str(row.get("reason") or ""),
            )
            deduped.setdefault(key, row)
        comparison = (
            self.compare_runs(baseline_run_id, run_id)
            if baseline_run_id and baseline_run_id != run_id
            else None
        )
        return build_run_diagnosis(
            run=metadata,
            summary=summary,
            metric_results=self._latest_metric_results(run_id),
            attributions=list(deduped.values()),
            trial_counts=trial_counts,
            trace_summary=trace_summary,
            stability=(summary or {}).get("stability"),
            comparison=comparison,
            generated_at=utc_now().isoformat(),
        )

    def _optional_summary(self, run_id: str) -> dict[str, Any] | None:
        try:
            return self.repository.get_summary(run_id).model_dump(mode="json")
        except RepositoryError:
            return None

    def _comparison_run_metadata(
        self,
        run: EvaluationRun,
        *,
        pipeline_code: str,
        target_parents: dict[str, dict[str, Any]],
        benchmark_names: dict[str, str],
        dataset_names: dict[str, str],
    ) -> dict[str, Any]:
        target_version = self.repository.get_target(run.spec.target_version_id)
        target_parent = target_parents.get(target_version.target_id, {})
        target_display_name = canonical_target_name(
            target_parent.get("name"),
            target_parent.get("targetType"),
        )
        benchmark_version = self.repository.get_benchmark(
            run.spec.benchmark_version_id
        )
        benchmark_name = benchmark_names.get(
            benchmark_version.benchmark_id,
            "",
        )
        dataset_version = self.repository.get_dataset(run.spec.dataset_version_id)
        dataset_name = dataset_names.get(dataset_version.dataset_id, "")
        plan_name = benchmark_name or dataset_name or "综合评测"
        return {
            "id": run.id,
            "pipelineCode": pipeline_code,
            "name": run.spec.name,
            "status": run.status.value,
            "createdAt": run.created_at.isoformat(),
            "targetId": target_version.target_id,
            "targetName": target_parent.get("name"),
            "targetType": target_parent.get("targetType"),
            "targetTypeLabel": target_type_label(target_parent.get("targetType")),
            "targetDisplayName": target_display_name,
            "targetVersion": target_version.version,
            "datasetVersionId": dataset_version.id,
            "datasetName": dataset_name,
            "datasetVersion": dataset_version.version,
            "benchmarkVersionId": benchmark_version.id,
            "benchmarkName": benchmark_name,
            "benchmarkVersion": benchmark_version.version,
            "ragMode": (
                run.spec.rag_mode.value if run.spec.rag_mode is not None else None
            ),
            "workflowId": run.spec.workflow_id,
            "canonicalName": canonical_run_title(
                pipeline_code="",
                target_display_name=target_display_name,
                target_version=target_version.version,
                plan_name=plan_name,
            ),
            "displayName": canonical_run_title(
                pipeline_code=pipeline_code,
                target_display_name=target_display_name,
                target_version=target_version.version,
                plan_name=plan_name,
            ),
            "manifest": run.spec.manifest,
        }

    def _metric_names(self, evaluator_version_ids: list[str]) -> list[str]:
        names = []
        for evaluator_id in evaluator_version_ids:
            try:
                names.append(self.repository.get_evaluator(evaluator_id).name)
            except RepositoryError:
                names.append(evaluator_id)
        return sorted(names)

    def benchmark_overview(self) -> list[dict[str, Any]]:
        """Benchmarks with their frozen versions and every run that used them; read only."""
        datasets: dict[str, dict[str, Any]] = {}
        dataset_names = {
            str(row["id"]): str(row["name"]) for row in self.repository.list_datasets()
        }

        def dataset_info(version_id: str) -> dict[str, Any]:
            if version_id not in datasets:
                try:
                    dataset = self.repository.get_dataset(version_id)
                    datasets[version_id] = {
                        "datasetId": dataset.dataset_id,
                        "datasetName": dataset_names.get(dataset.dataset_id),
                        "datasetVersion": dataset.version,
                        "caseCount": len(dataset.cases),
                    }
                except Exception:  # noqa: BLE001
                    datasets[version_id] = {
                        "datasetId": None,
                        "datasetName": None,
                        "datasetVersion": None,
                        "caseCount": None,
                    }
            return datasets[version_id]

        board = self.run_board(
            lane=None, status=None, query=None, newest_first=True, page=1, page_size=1000
        )["data"]
        runs_by_version: dict[str, list[dict[str, Any]]] = {}
        for row in board:
            spec = row["spec"]
            runs_by_version.setdefault(str(spec.get("benchmarkVersionId")), []).append(
                {
                    "id": row["id"],
                    "pipelineCode": row.get("pipelineCode"),
                    "name": row["name"],
                    "status": row["status"],
                    "lane": row["lane"],
                    "targetName": row["targetName"],
                    "targetVersionId": spec.get("targetVersionId"),
                    "createdAt": row["createdAt"],
                    "averageScore": row.get("averageScore"),
                    "scoredCount": row.get("scoredCount"),
                    "metricCount": len(spec.get("evaluatorVersionIds") or []),
                    "benchmarkVersionId": spec.get("benchmarkVersionId"),
                }
            )
        listed = []
        for benchmark in self.repository.list_benchmarks():
            versions = []
            runs: list[dict[str, Any]] = []
            for version in self.repository.list_versions("benchmark", str(benchmark["id"])):
                detail = self.repository.describe_benchmark_version(str(version["id"]))
                version_runs = runs_by_version.get(str(version["id"]), [])
                for run in version_runs:
                    run["benchmarkVersion"] = detail["version"]
                runs.extend(version_runs)
                versions.append(
                    {
                        "id": detail["id"],
                        "version": detail["version"],
                        "status": detail["status"],
                        "createdAt": detail["createdAt"],
                        "datasetVersionId": detail["datasetVersionId"],
                        **dataset_info(str(detail["datasetVersionId"])),
                        "metrics": self._metric_names(list(detail["evaluatorVersionIds"] or [])),
                        "trialsPerCase": detail["trialsPerCase"],
                        "ragMode": detail["ragMode"],
                        "runCount": len(version_runs),
                    }
                )
            runs.sort(key=lambda item: item["createdAt"], reverse=True)
            listed.append(
                {
                    **benchmark,
                    "auto": str(benchmark.get("name") or "").endswith("·自动"),
                    "versions": versions,
                    "runs": runs,
                }
            )
        return listed

    def compare_batches(self, left_batch_id: str, right_batch_id: str) -> dict[str, Any]:
        left = self.repository.get_batch(left_batch_id)
        right = self.repository.get_batch(right_batch_id)
        from evalhub.application.comparison import compare_batches

        return compare_batches(left, right).model_dump(mode="json")

    def sample_score_diff(self, left_batch_id: str, right_batch_id: str) -> list[dict[str, Any]]:
        self.repository.get_batch(left_batch_id)
        self.repository.get_batch(right_batch_id)
        left = {
            result.score.metric_key: result
            for result in self.repository.list_results(left_batch_id)
        }
        right = {
            result.score.metric_key: result
            for result in self.repository.list_results(right_batch_id)
        }
        keys = sorted(left.keys() | right.keys())
        return [
            {
                "metricKey": key,
                "left": left[key].score.model_dump(mode="json") if key in left else None,
                "right": right[key].score.model_dump(mode="json") if key in right else None,
            }
            for key in keys
        ]

    def dataset_evaluation_view(self, dataset_version_id: str) -> dict[str, Any]:
        dataset = self.repository.get_dataset(dataset_version_id)
        return {
            "id": dataset.id,
            "datasetId": dataset.dataset_id,
            "version": dataset.version,
            "contentSha256": dataset.content_sha256,
            "audience": "PROJECT_EVALUATION_VIEW",
            "cases": [
                {
                    "id": case.id,
                    "caseKey": case.case_key,
                    "caseType": case.case_type.value,
                    "metadata": case.metadata,
                    "evaluationContext": case.evaluation_context.model_dump(mode="json"),
                    "environmentInitialization": (
                        case.environment_initialization.model_dump(mode="json")
                        if case.environment_initialization is not None
                        else None
                    ),
                }
                for case in dataset.cases
            ],
        }

    def bootstrap_candidate_workspace(self, *, kind: str) -> dict[str, Any]:
        self.ensures_builtin_evaluators()
        spec = _BOOTSTRAP_SPECS.get(kind)
        if spec is None:
            raise ValueError(f"unknown workspace bootstrap kind: {kind}")
        dataset_id = _named_id(self.repository.list_datasets(), spec["dataset_name"])
        dataset_id = dataset_id or self.create_dataset(
            name=spec["dataset_name"],
            kind=spec["dataset_kind"],
            description=spec["description"],
        )
        case_factory = spec.get("case_factory")
        if case_factory is not None:
            dataset = self.create_dataset_version(
                dataset_id=dataset_id,
                cases=case_factory(),
                publish=True,
            )
        else:
            path = _candidate_dataset_path(spec["filename"])
            if not path.is_file():
                raise ValueError(f"candidate dataset is not available: {spec['filename']}")
            dataset = self.import_dataset(
                dataset_id=dataset_id,
                filename=path.name,
                content=path.read_bytes(),
                case_type=spec["case_type"],
                publish=True,
            )
        target_id = _named_id(self.repository.list_targets(), spec["target_name"])
        target_id = target_id or self.create_target(
            name=spec["target_name"],
            target_type=spec["target_type"],
        )
        target = self.create_target_version(
            target_id=target_id,
            adapter_name=spec["adapter_name"],
            adapter_config={},
            capabilities=set(spec["capabilities"]),
            publish=True,
        )
        benchmark_id = _named_id(
            self.repository.list_benchmarks(),
            spec["benchmark_name"],
        ) or self.create_benchmark(
            name=spec["benchmark_name"],
            benchmark_type=spec["benchmark_type"],
            description=spec["description"],
        )
        benchmark = self.create_benchmark_version(
            benchmark_id=benchmark_id,
            dataset_version_id=dataset.id,
            evaluator_names=list(spec["evaluators"]),
            trials_per_case=spec["trials_per_case"],
            threshold_policy={},
            rag_mode=spec["rag_mode"],
            publish=True,
        )
        extra: dict[str, Any] = {}
        if spec.get("optional_evaluators"):
            extended = self.create_benchmark_version(
                benchmark_id=benchmark_id,
                dataset_version_id=dataset.id,
                evaluator_names=list(spec["evaluators"]) + list(spec["optional_evaluators"]),
                trials_per_case=spec["trials_per_case"],
                threshold_policy={},
                rag_mode=spec["rag_mode"],
                publish=True,
            )
            extra = {
                "ragasBenchmarkVersionId": extended.id,
                "ragMode": spec["rag_mode"].value,
                "targetName": spec["target_name"],
                "datasetName": spec["dataset_name"],
                "benchmarkName": spec["benchmark_name"],
                "baselineIds": benchmark.evaluator_version_ids,
                "availableIds": extended.evaluator_version_ids,
            }
        return {
            **extra,
            "kind": kind,
            "reviewStatus": spec["review_status"],
            "executionClass": execution_class_for_adapter(
                spec["adapter_name"], target.adapter_config
            ),
            "workerExecutable": worker_can_execute(spec["adapter_name"]),
            "caseCount": len(dataset.cases),
            "datasetId": dataset_id,
            "datasetVersionId": dataset.id,
            "targetId": target_id,
            "targetVersionId": target.id,
            "benchmarkId": benchmark_id,
            "benchmarkVersionId": benchmark.id,
            "trialsPerCase": spec["trials_per_case"],
            "note": spec["note"],
        }


_AGENT_TRACE_METRICS = (
    "tool_execution_success_rate",
    "invalid_tool_call_rate",
    "redundant_tool_call_count",
    "recovery_success_rate",
)


def resolve_run_metrics(
    *,
    requested: list[str] | None,
    benchmark_ids: list[str],
    rubric_id: str | None,
    project_judge_id: str | None,
    supplied_judge_ids: list[str],
    llm_metric_ids: set[str],
    trace_metric_ids: list[str],
    attach_trace: bool,
) -> tuple[list[str], list[str]]:
    """Use an explicit metric list as-is. Omit it and the run keeps the previous defaults."""
    chosen = requested is not None
    selected = list(requested if chosen else benchmark_ids)
    judge_ids = list(supplied_judge_ids)
    if not chosen and attach_trace:
        for item in trace_metric_ids:
            if item not in selected:
                selected.append(item)
    if judge_ids:
        return selected, judge_ids
    if not chosen:
        if project_judge_id is not None and rubric_id is not None and rubric_id not in selected:
            selected.append(rubric_id)
        if project_judge_id is not None:
            judge_ids = [project_judge_id]
        return selected, judge_ids
    if project_judge_id is not None and any(item in llm_metric_ids for item in selected):
        judge_ids = [project_judge_id]
    return selected, judge_ids


def _rubric_result(results: list[Any]) -> Any | None:
    return next((item for item in results if item.score.metric_key == "rubric_judge"), None)


def _attach_trial_progress(row: dict[str, Any], trials: list[Any]) -> None:
    statuses = [trial.status.value for trial in trials]
    row["totalTrials"] = len(trials)
    row["completedTrials"] = sum(item == "COMPLETED" for item in statuses)
    failed = {"TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"}
    row["failedTrials"] = sum(item in failed for item in statuses)
    row["runningTrials"] = sum(item == "RUNNING" for item in statuses)
    row["pendingTrials"] = sum(item == "PENDING" for item in statuses)
    row["incompleteTrials"] = sum(item == "INCOMPLETE" for item in statuses)
    row["cancelledTrials"] = sum(item == "CANCELLED" for item in statuses)


def _target_provides_citations(target: Any) -> bool:
    if target.adapter_name in {"advanced-rag", "electric-kb"}:
        return True
    mapping = target.adapter_config.get("response_mapping") or {}
    return bool(isinstance(mapping, dict) and mapping.get("citations"))


def _metric_note(result: Any) -> str:
    evidence = result.score.evidence or {}
    key = result.score.metric_key
    status = result.status.value
    if key == "tool_execution_success_rate" and "totalCalls" in evidence:
        return f"成功 {evidence.get('successfulCalls', 0)} 次，共 {evidence['totalCalls']} 次"
    if key == "redundant_tool_call_count" and "totalCalls" in evidence:
        repeated = evidence.get("redundantSequences") or []
        return f"重复 {len(repeated)} 次，共 {evidence['totalCalls']} 次调用"
    if key == "recovery_success_rate" and status == "NOT_APPLICABLE":
        return "这次没有失败的工具，不适用"
    if status == "DATA_MISSING":
        return result.score.reason or "缺少数据"
    return str(result.score.reason or "")


_BOOTSTRAP_SPECS: dict[str, dict[str, Any]] = {
    "rag_demo": {
        "case_factory": create_advanced_cases,
        "dataset_name": "RAG 快速评测示例集",
        "dataset_kind": "DEMO",
        "description": "内置语料检索与抽取式回答",
        "target_name": "知识库 · 内置检索示例",
        "target_type": "RAG",
        "adapter_name": "advanced-rag",
        "capabilities": ["RETRIEVAL", "TRACE"],
        "benchmark_name": "RAG 快速评测",
        "benchmark_type": "RAG",
        "evaluators": ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"],
        "optional_evaluators": [
            "ragas_context_precision",
            "ragas_context_recall",
            "ragas_faithfulness",
        ],
        "trials_per_case": 1,
        "rag_mode": RagEvaluationMode.END_TO_END,
        "review_status": "DEMO",
        "note": "确定性测试替身，非公司黄金集，非真实模型结果。",
    },
    "rag": {
        "filename": "rag_golden_candidate.jsonl",
        "dataset_name": "RAG 未审核候选集",
        "dataset_kind": "CANDIDATE",
        "description": "UNREVIEWED_CANDIDATE synthetic RAG seed. Not a company golden set.",
        "case_type": CaseType.RAG,
        "target_name": "知识库 · 确定性 BM25",
        "target_type": "RAG",
        "adapter_name": "deterministic-bm25-rag",
        "capabilities": ["RETRIEVAL"],
        "benchmark_name": "RAG 候选集 Benchmark",
        "benchmark_type": "RAG",
        "evaluators": ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"],
        "trials_per_case": 1,
        "rag_mode": RagEvaluationMode.RETRIEVAL_ONLY,
        "review_status": "UNREVIEWED_CANDIDATE",
        "note": (
            "Candidate rows are unreviewed synthetic or seed data. "
            "They are not a company golden set, and this adapter is a "
            "deterministic test double."
        ),
    },
    "agent": {
        "filename": "agent_candidate.jsonl",
        "dataset_name": "Agent 未审核合成候选集",
        "dataset_kind": "CANDIDATE",
        "description": "UNREVIEWED_SYNTHETIC agent cases. Not a company golden set.",
        "case_type": CaseType.AGENT,
        "target_name": "Agent · 确定性脚本",
        "target_type": "AGENT",
        "adapter_name": "scripted-agent",
        "capabilities": ["TOOLS", "TRACE"],
        "benchmark_name": "Agent 候选集 Benchmark",
        "benchmark_type": "AGENT",
        "evaluators": [
            "task_completion",
            "environment_state",
            "tool_selection",
            "tool_argument_correctness",
            "critical_rule_compliance",
        ],
        "trials_per_case": 2,
        "rag_mode": None,
        "review_status": "UNREVIEWED_SYNTHETIC",
        "note": (
            "Candidate rows are unreviewed synthetic or seed data. "
            "They are not a company golden set, and this adapter is a "
            "deterministic test double."
        ),
    },
    "agent_demo": {
        "case_factory": create_agent_cases,
        "dataset_name": "Agent 确定性 Golden Path Demo",
        "dataset_kind": "DEMO",
        "description": "DEMO deterministic agent scenarios. Not a company golden set.",
        "case_type": CaseType.AGENT,
        "target_name": "Agent · 内置示例",
        "target_type": "AGENT",
        "adapter_name": "scripted-agent",
        "capabilities": ["TOOLS", "TRACE"],
        "benchmark_name": "Agent Golden Path Demo Benchmark",
        "benchmark_type": "AGENT",
        "evaluators": [
            "task_completion",
            "environment_state",
            "tool_selection",
            "tool_argument_correctness",
            "critical_rule_compliance",
            "mandatory_goal_coverage",
            "forbidden_action",
            "tool_execution_success_rate",
            "invalid_tool_call_rate",
            "redundant_tool_call_count",
            "step_count",
            "step_efficiency",
            "recovery_success_rate",
        ],
        "trials_per_case": 1,
        "rag_mode": None,
        "review_status": "DEMO",
        "note": (
            "Deterministic Agent demo with six matching scenarios. "
            "It is not a company golden set or a real model result."
        ),
    },
}


def _latency_ms(response: httpx.Response) -> int:
    try:
        return int(response.elapsed.total_seconds() * 1000)
    except RuntimeError:
        return 0


def _http_probe(response: httpx.Response) -> dict[str, Any]:
    passed = 200 <= response.status_code < 300
    return {
        "status": "PASSED" if passed else "FAILED",
        "httpStatus": response.status_code,
        "latencyMs": _latency_ms(response),
        "message": "地址可以连上" if passed else "后台有响应，但不是成功状态",
    }


def _named_id(rows: list[dict[str, Any]], name: str) -> str | None:
    return next((str(item["id"]) for item in rows if item.get("name") == name), None)


def _candidate_dataset_path(filename: str) -> Path:
    return Path(__file__).resolve().parents[3] / "data" / filename


def parse_dataset_file(
    filename: str,
    content: bytes,
    case_type: CaseType,
) -> list[TestCase]:
    return parse_uploaded_dataset(filename, content, case_type)
