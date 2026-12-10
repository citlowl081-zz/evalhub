from __future__ import annotations

import csv
import hashlib
import io
import json
import secrets
from typing import Any

import httpx

from evalhub.adapters.http import EndpointPolicy, effective_allowed_hosts
from evalhub.application.comparison import compare_runs
from evalhub.config import Settings
from evalhub.domain.models import (
    BenchmarkVersion,
    CaseType,
    DatasetVersion,
    EvaluationRun,
    ExperimentSpec,
    JudgeConfigVersion,
    JudgeRequest,
    OutboxEvent,
    OutboxEventStatus,
    Project,
    RunSpec,
    TargetVersion,
    TestCase,
    Trial,
    content_hash,
    derive_seed,
    new_id,
)
from evalhub.judges.openai_compatible import OpenAICompatibleJudgeProvider
from evalhub.persistence.postgres import PostgresRepository
from evalhub.protocols.core import EvaluationRuntime
from evalhub.repositories.memory import RepositoryError
from evalhub.secrets import EnvSecretResolver, reject_inline_secrets
from evalhub.worker.factory import builtin_evaluators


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
    ) -> tuple[Project, str]:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        project = PostgresRepository(session_factory, "bootstrap").create_project(
            name=name,
            token_hash=token_hash,
        )
        repository = PostgresRepository(session_factory, project.id)
        for evaluator in builtin_evaluators(project.id):
            repository.save_evaluator(evaluator)
        return project, raw_token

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
        dataset = DatasetVersion(
            dataset_id=dataset_id,
            version=self.repository.next_version_no("dataset", dataset_id),
            cases=cases,
        )
        self.repository.save_dataset(
            dataset, status="PUBLISHED" if publish else "DRAFT"
        )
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

    def create_target(self, *, name: str, target_type: str) -> str:
        return self.repository.create_target(name, target_type)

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
        if adapter_name == "configurable-http":
            endpoint = adapter_config.get("endpoint")
            if not endpoint:
                raise ValueError("configurable-http requires endpoint")
            allowed = effective_allowed_hosts(
                adapter_config.get("allowed_hosts", []),
                self.settings.allowed_target_hosts,
            )
            EndpointPolicy(
                allowed_hosts=allowed,
                allow_private_networks=self.settings.allow_private_targets,
            ).validate(endpoint, adapter_config)
        target = TargetVersion(
            target_id=target_id,
            version=self.repository.next_version_no("target", target_id),
            adapter_name=adapter_name,
            adapter_config=adapter_config,
            capabilities={
                item for item in capabilities if item in {"RETRIEVAL", "TOOLS", "TRACE"}
            },
        )
        self.repository.save_target(
            target, status="PUBLISHED" if publish else "DRAFT"
        )
        return target

    def test_target_connection(self, target_version_id: str) -> dict[str, Any]:
        target = self.repository.get_target(target_version_id)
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
        policy.validate(endpoint, target.adapter_config)
        try:
            with httpx.Client(timeout=10, follow_redirects=False) as client:
                response = client.get(endpoint)
            return {
                "status": "PASSED" if response.status_code < 500 else "FAILED",
                "httpStatus": response.status_code,
                "latencyMs": int(response.elapsed.total_seconds() * 1000),
            }
        except httpx.HTTPError as exc:
            return {"status": "FAILED", "error": type(exc).__name__}

    def create_benchmark(
        self, *, name: str, benchmark_type: str, description: str | None
    ) -> str:
        return self.repository.create_benchmark(name, benchmark_type, description)

    def create_benchmark_version(
        self,
        *,
        benchmark_id: str,
        dataset_version_id: str,
        evaluator_names: list[str],
        trials_per_case: int,
        threshold_policy: dict[str, Any],
        publish: bool,
    ) -> BenchmarkVersion:
        self.repository.get_dataset(dataset_version_id)
        available = {
            row["name"]: row for row in self.repository.list_evaluator_versions()
        }
        missing = sorted(set(evaluator_names) - available.keys())
        if missing:
            raise ValueError(f"unknown evaluators: {missing}")
        benchmark = BenchmarkVersion(
            benchmark_id=benchmark_id,
            version=self.repository.next_version_no("benchmark", benchmark_id),
            dataset_version_id=dataset_version_id,
            evaluator_version_ids=[available[name]["id"] for name in evaluator_names],
            trials_per_case=trials_per_case,
            metric_policy=threshold_policy,
        )
        self.repository.save_benchmark(
            benchmark,
            benchmark_type="MIXED",
            status="PUBLISHED" if publish else "DRAFT",
        )
        return benchmark

    def create_judge_config(
        self,
        *,
        name: str,
        model: str,
        prompt_template: str,
        generation_params: dict[str, Any],
        response_schema: dict[str, Any],
    ) -> JudgeConfigVersion:
        reject_inline_secrets(generation_params, path="generationParams")
        config = JudgeConfigVersion(
            version=1,
            model=model,
            prompt_template=prompt_template,
            generation_params=generation_params,
            response_schema=response_schema,
        )
        self.repository.save_judge_config(config, name=name)
        return config

    async def test_judge_connection(self, config_id: str) -> dict[str, Any]:
        config = self.repository.get_judge_config(config_id)
        if not self.settings.judge_base_url:
            return {
                "status": "NOT_CONFIGURED",
                "message": "EVALHUB_JUDGE_BASE_URL is not configured",
            }
        provider = OpenAICompatibleJudgeProvider(
            base_url=self.settings.judge_base_url,
            secret_ref=self.settings.judge_secret_ref,
            secret_resolver=EnvSecretResolver(),
        )
        try:
            response = await provider.invoke(
                JudgeRequest(
                    prompt='Return exactly one JSON object with boolean field "ok".',
                    response_schema={
                        "type": "object",
                        "required": ["ok"],
                        "properties": {"ok": {"type": "boolean"}},
                        "additionalProperties": False,
                    },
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

    def create_run(
        self,
        *,
        name: str,
        benchmark_version_id: str,
        target_version_id: str,
        evaluator_version_ids: list[str] | None,
        judge_config_version_ids: list[str] | None,
        max_concurrency: int,
        timeout_seconds: float,
        max_attempts: int,
        evaluator_max_attempts: int,
        seed: int,
        idempotency_key: str,
    ) -> tuple[EvaluationRun, list[Trial]]:
        request_hash = content_hash(
            {
                "name": name,
                "benchmarkVersionId": benchmark_version_id,
                "targetVersionId": target_version_id,
                "evaluatorVersionIds": evaluator_version_ids,
                "judgeConfigVersionIds": judge_config_version_ids,
                "maxConcurrency": max_concurrency,
                "timeoutSeconds": timeout_seconds,
                "maxAttempts": max_attempts,
                "evaluatorMaxAttempts": evaluator_max_attempts,
                "seed": seed,
            }
        )
        existing = self.repository.get_idempotency(idempotency_key, request_hash)
        if existing:
            return self.repository.get_run(existing["id"]), self.repository.list_trials(
                existing["id"]
            )
        benchmark = self.repository.get_benchmark(benchmark_version_id)
        self.repository.get_target(target_version_id)
        dataset = self.repository.get_dataset(benchmark.dataset_version_id)
        selected_evaluators = (
            evaluator_version_ids or benchmark.evaluator_version_ids
        )
        spec = RunSpec(
            name=name,
            dataset_version_id=dataset.id,
            benchmark_version_id=benchmark_version_id,
            target_version_id=target_version_id,
            evaluator_version_ids=selected_evaluators,
            judge_config_version_ids=judge_config_version_ids or [],
            experiment=ExperimentSpec(name=name),
            max_concurrency=max_concurrency,
            timeout_seconds=timeout_seconds,
            max_attempts=max_attempts,
            evaluator_max_attempts=evaluator_max_attempts,
            seed=seed,
        )
        run = EvaluationRun(spec=spec)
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

    def rescore(
        self,
        *,
        run_id: str,
        execution_result_id: str,
        evaluator_version_ids: list[str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        self.repository.get_run(run_id)
        self.repository.get_execution(execution_result_id)
        for evaluator_id in evaluator_version_ids:
            self.repository.get_evaluator(evaluator_id)
        request_hash = content_hash(
            {
                "runId": run_id,
                "executionResultId": execution_result_id,
                "evaluatorVersionIds": evaluator_version_ids,
            }
        )
        response = {
            "runId": run_id,
            "executionResultId": execution_result_id,
            "eventId": new_id(),
        }
        event = OutboxEvent(
            id=response["eventId"],
            project_id=self.repository.project_id,
            event_type="RESCORE_EXECUTION",
            aggregate_type="EXECUTION_RESULT",
            aggregate_id=execution_result_id,
            payload={
                "runId": run_id,
                "executionId": execution_result_id,
                "evaluatorVersionIds": evaluator_version_ids,
            },
            status=OutboxEventStatus.READY,
            idempotency_key=f"rescore:{run_id}:{execution_result_id}:{idempotency_key}",
        )
        return self.repository.enqueue_outbox_event(
            event,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_json=response,
        )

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
                item.status.value
                in {"TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"}
                for item in trials
            ),
            "incomplete": sum(item.status.value == "INCOMPLETE" for item in trials),
            "cancelled": sum(item.status.value == "CANCELLED" for item in trials),
            "summary": summary,
        }

    def compare_runs(self, left_run_id: str, right_run_id: str) -> dict[str, Any]:
        left = self.repository.get_run(left_run_id)
        right = self.repository.get_run(right_run_id)
        return compare_runs(left.spec, right.spec).model_dump(mode="json")

    def compare_batches(self, left_batch_id: str, right_batch_id: str) -> dict[str, Any]:
        left = self.repository.get_batch(left_batch_id)
        right = self.repository.get_batch(right_batch_id)
        from evalhub.application.comparison import compare_batches

        return compare_batches(left, right).model_dump(mode="json")

    def sample_score_diff(
        self, left_batch_id: str, right_batch_id: str
    ) -> list[dict[str, Any]]:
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
                "right": right[key].score.model_dump(mode="json")
                if key in right
                else None,
            }
            for key in keys
        ]


def parse_dataset_file(
    filename: str,
    content: bytes,
    case_type: CaseType,
) -> list[TestCase]:
    if len(content) > 10 * 1024 * 1024:
        raise ValueError("dataset file exceeds 10MB limit")
    text = content.decode("utf-8-sig")
    if filename.lower().endswith(".jsonl"):
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif filename.lower().endswith(".csv"):
        records = list(csv.DictReader(io.StringIO(text)))
    else:
        raise ValueError("only JSONL and CSV are supported")
    if not records:
        raise ValueError("dataset file is empty")
    cases = []
    for index, record in enumerate(records):
        if "caseKey" in record:
            record = record | {"caseType": record.get("caseType", case_type.value)}
            cases.append(TestCase.model_validate(record))
            continue
        cases.append(
            TestCase(
                case_key=str(record.get("case_key") or record.get("id") or index),
                case_type=case_type,
                target_input={"query": record.get("query") or record.get("input") or ""},
                evaluation_context={
                    "expected": {
                        "answer": record.get("expected")
                        or record.get("expected_answer")
                        or ""
                    }
                },
                metadata=_json_field(record.get("metadata_json")),
            )
        )
    return cases


def _json_field(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("metadata must be a JSON object")
    return parsed
