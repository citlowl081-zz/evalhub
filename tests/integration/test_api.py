from __future__ import annotations

import json
import os
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from evalhub.api import deps
from evalhub.api.main import create_app
from evalhub.config import settings
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.tables import Base

DATABASE_URL = os.getenv(
    "EVALHUB_TEST_DATABASE_URL",
    "postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub_test",
)


@pytest.fixture()
def client():
    try:
        engine = create_database_engine(DATABASE_URL)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL unavailable: {exc}")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    with TestClient(create_app(session_factory=factory)) as test_client:
        yield test_client
    engine.dispose()


def create_project(client: TestClient) -> tuple[str, str]:
    response = client.post(
        "/api/v1/projects",
        headers={"X-Admin-Token": settings.admin_token},
        json={"name": f"api-project-{time.time_ns()}"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["id"], payload["token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.postgres
def test_api_project_auth_pagination_and_hidden_context(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id, token = create_project(client)
    other_project_id, _other_token = create_project(client)

    unauthorized = client.get(f"/api/v1/projects/{project_id}/datasets")
    assert unauthorized.status_code == 401
    assert unauthorized.json()["error"]["code"] == "UNAUTHORIZED"
    cross_project = client.get(
        f"/api/v1/projects/{other_project_id}/datasets",
        headers=auth_headers(token),
    )
    assert cross_project.status_code == 403
    assert cross_project.json()["error"]["code"] == "PROJECT_MISMATCH"
    forbidden_admin = client.post(
        "/api/v1/projects",
        headers={"X-Admin-Token": "wrong"},
        json={"name": "forbidden"},
    )
    assert forbidden_admin.status_code == 403

    dataset = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        headers=auth_headers(token),
        json={"name": "rag-golden", "kind": "GOLDEN"},
    )
    assert dataset.status_code == 200
    dataset_id = dataset.json()["id"]
    record = {
        "caseKey": "rag-1",
        "caseType": "RAG",
        "targetInput": {"query": "policy"},
        "evaluationContext": {
            "expected": {
                "answer": "secret gold answer",
                "evidence": [
                    {
                        "locator": {
                            "documentId": "doc",
                            "documentVersion": "v1",
                            "chunkId": "chunk"
                        }
                    }
                ],
            }
        },
    }
    imported = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/import",
        headers=auth_headers(token),
        files={"file": ("dataset.jsonl", json.dumps(record), "application/x-ndjson")},
        data={"caseType": "RAG", "publish": "true"},
    )
    assert imported.status_code == 200, imported.text
    version_id = imported.json()["id"]

    detail = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/{version_id}",
        headers=auth_headers(token),
    )
    assert detail.status_code == 200
    assert "secret gold answer" not in detail.text
    assert "evaluationContext" not in detail.text

    page = client.get(
        f"/api/v1/projects/{project_id}/datasets?page=1&pageSize=1",
        headers=auth_headers(token),
    )
    assert page.status_code == 200
    assert page.json()["pagination"]["pageSize"] == 1
    assert page.json()["data"][0]["caseTypes"] == ["RAG"]

    target = client.post(
        f"/api/v1/projects/{project_id}/targets",
        headers=auth_headers(token),
        json={"name": "secret-target", "targetType": "RAG"},
    ).json()
    inline_target_secret = client.post(
        f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
        headers=auth_headers(token),
        json={
            "adapterName": "configurable-http",
            "adapterConfig": {"api_key": "plaintext"},
        },
    )
    assert inline_target_secret.status_code == 422

    inline_judge_secret = client.post(
        f"/api/v1/projects/{project_id}/judge-configs",
        headers=auth_headers(token),
        json={
            "name": "bad-judge",
            "model": "judge",
            "promptTemplate": "answer={answer}",
            "generationParams": {"api_key": "plaintext"},
            "responseSchema": {"type": "object"},
        },
    )
    assert inline_judge_secret.status_code == 422

    judge = client.post(
        f"/api/v1/projects/{project_id}/judge-configs",
        headers=auth_headers(token),
        json={
            "name": "judge",
            "model": "judge",
            "promptTemplate": "answer={answer}",
            "generationParams": {},
            "responseSchema": {"type": "object"},
        },
    ).json()
    judge_connection = client.post(
        f"/api/v1/projects/{project_id}/judge-configs/{judge['id']}/connection-tests",
        headers=auth_headers(token),
    )
    assert judge_connection.status_code == 200
    assert judge_connection.json()["status"] == "NOT_CONFIGURED"

    provider = client.post(
        f"/api/v1/projects/{project_id}/model-providers",
        headers=auth_headers(token),
        json={"name": "judge-provider", "purpose": "JUDGE"},
    )
    assert provider.status_code == 200
    provider_id = provider.json()["id"]
    inline_provider_secret = client.post(
        f"/api/v1/projects/{project_id}/model-providers/{provider_id}/versions",
        headers=auth_headers(token),
        json={
            "baseUrl": "https://judge.example/v1",
            "modelId": "judge-model-v1",
            "secretRef": "env://EVALHUB_JUDGE_API_KEY",
            "allowedHosts": ["judge.example"],
            "capabilities": ["CHAT", "STRUCTURED_OUTPUT"],
            "extraParams": {"api_key": "sk-plaintext"},
        },
    )
    assert inline_provider_secret.status_code == 422
    closed_provider = client.post(
        f"/api/v1/projects/{project_id}/model-providers/{provider_id}/versions",
        headers=auth_headers(token),
        json={
            "baseUrl": "https://judge.example/v1",
            "modelId": "judge-model-v1",
            "secretRef": "env://EVALHUB_JUDGE_API_KEY",
            "allowedHosts": ["judge.example"],
            "capabilities": ["CHAT", "STRUCTURED_OUTPUT"],
        },
    )
    assert closed_provider.status_code == 422
    assert "allowlist is empty" in closed_provider.text
    monkeypatch.setattr(
        deps,
        "settings",
        replace(settings, allowed_model_hosts=frozenset({"judge.example"})),
    )
    model_extra_params = {
        "chat_template_kwargs": {"enable_thinking": False},
        "max_response_bytes": 1_000_000,
    }
    provider_version = client.post(
        f"/api/v1/projects/{project_id}/model-providers/{provider_id}/versions",
        headers=auth_headers(token),
        json={
            "baseUrl": "https://judge.example/v1",
            "modelId": "judge-model-v1",
            "secretRef": "env://EVALHUB_JUDGE_API_KEY",
            "allowedHosts": ["judge.example"],
            "capabilities": ["CHAT", "STRUCTURED_OUTPUT"],
            "extraParams": model_extra_params,
        },
    )
    assert provider_version.status_code == 200, provider_version.text
    assert provider_version.json()["purpose"] == "JUDGE"
    assert provider_version.json()["extraParams"] == model_extra_params
    mismatched_judge_model = client.post(
        f"/api/v1/projects/{project_id}/judge-configs",
        headers=auth_headers(token),
        json={
            "name": "mismatched-judge",
            "providerVersionId": provider_version.json()["id"],
            "model": "different-model",
            "promptTemplate": "answer={answer}",
            "generationParams": {},
            "responseSchema": {"type": "object"},
        },
    )
    assert mismatched_judge_model.status_code == 422
    providers = client.get(
        f"/api/v1/projects/{project_id}/model-providers",
        headers=auth_headers(token),
    ).json()
    assert any(item["id"] == provider_version.json()["id"] for item in providers)
    created_row = next(
        item for item in providers if item["id"] == provider_version.json()["id"]
    )
    assert created_row["extraParams"] == model_extra_params
    detail = client.get(
        f"/api/v1/projects/{project_id}/model-provider-versions/"
        f"{provider_version.json()['id']}",
        headers=auth_headers(token),
    )
    assert detail.status_code == 200
    assert detail.json()["extraParams"] == model_extra_params


@pytest.mark.postgres
def test_api_rag_run_creation_idempotency_and_outbox(client: TestClient) -> None:
    project_id, token = create_project(client)
    headers = auth_headers(token)
    dataset = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        headers=headers,
        json={"name": "rag-api", "kind": "GOLDEN"},
    ).json()
    record = {
        "caseKey": "rag-1",
        "caseType": "RAG",
        "targetInput": {"query": "退款期限"},
        "evaluationContext": {
            "expected": {
                "evidence": [
                    {
                        "locator": {
                            "documentId": "refund",
                            "documentVersion": "v1",
                            "chunkId": "refund#1"
                        }
                    }
                ]
            }
        },
    }
    version = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset['id']}/versions/import",
        headers=headers,
        files={"file": ("dataset.jsonl", json.dumps(record), "application/x-ndjson")},
        data={"caseType": "RAG", "publish": "true"},
    ).json()
    target = client.post(
        f"/api/v1/projects/{project_id}/targets",
        headers=headers,
        json={"name": "rag-target", "targetType": "RAG"},
    ).json()
    target_version = client.post(
        f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
        headers=headers,
        json={
            "adapterName": "deterministic-bm25-rag",
            "adapterConfig": {},
            "capabilities": ["RETRIEVAL"],
            "publish": True,
        },
    ).json()
    benchmark = client.post(
        f"/api/v1/projects/{project_id}/benchmarks",
        headers=headers,
        json={"name": "rag-benchmark", "benchmarkType": "RAG"},
    ).json()
    duplicate_evaluator_benchmark = client.post(
        f"/api/v1/projects/{project_id}/benchmarks/{benchmark['id']}/versions",
        headers=headers,
        json={
            "datasetVersionId": version["id"],
            "evaluatorNames": ["recall_at_k", "recall_at_k"],
            "trialsPerCase": 1,
            "thresholdPolicy": {},
            "ragMode": "END_TO_END",
            "publish": True,
        },
    )
    assert duplicate_evaluator_benchmark.status_code == 422
    benchmark_version = client.post(
        f"/api/v1/projects/{project_id}/benchmarks/{benchmark['id']}/versions",
        headers=headers,
        json={
            "datasetVersionId": version["id"],
            "evaluatorNames": ["recall_at_k"],
            "trialsPerCase": 1,
            "thresholdPolicy": {"recall_at_k": 0.5},
            "ragMode": "END_TO_END",
            "publish": True,
        },
    ).json()
    compatibility = client.post(
        f"/api/v1/projects/{project_id}/rag/compatibility-checks",
        headers=headers,
        json={
            "benchmarkVersionId": benchmark_version["id"],
            "targetVersionId": target_version["id"],
            "ragMode": "END_TO_END",
            "evaluatorVersionIds": [benchmark_version["evaluatorVersionIds"][0]],
        },
    )
    assert compatibility.status_code == 200
    assert compatibility.json()["incompatibleMetrics"] == []
    run_body = {
        "name": "rag-run",
        "benchmarkVersionId": benchmark_version["id"],
        "targetVersionId": target_version["id"],
        "maxConcurrency": 2,
        "timeoutSeconds": 30,
        "maxAttempts": 2,
        "evaluatorMaxAttempts": 1,
        "seed": 42,
    }

    invalid_judge = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "invalid-judge-run"},
        json={**run_body, "judgeConfigVersionIds": ["missing-judge"]},
    )
    assert invalid_judge.status_code == 422
    disallowed_mode_change = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "disallowed-mode-change"},
        json={**run_body, "ragMode": "RETRIEVAL_ONLY"},
    )
    assert disallowed_mode_change.status_code == 422
    duplicate_evaluators = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "duplicate-evaluators"},
        json={
            **run_body,
            "evaluatorVersionIds": [
                benchmark_version["evaluatorVersionIds"][0],
                benchmark_version["evaluatorVersionIds"][0],
            ],
        },
    )
    assert duplicate_evaluators.status_code == 422

    first = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "rag-run-idem-001"},
        json=run_body,
    )
    second = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "rag-run-idem-001"},
        json=run_body,
    )

    assert first.status_code == 202, first.text
    assert second.status_code == 202, second.text
    assert first.json()["id"] == second.json()["id"]
    conflict = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "rag-run-idem-001"},
        json={**run_body, "name": "different-body"},
    )
    assert conflict.status_code == 422
    run_id = first.json()["id"]
    progress = client.get(
        f"/api/v1/projects/{project_id}/runs/{run_id}/progress",
        headers=headers,
    )
    assert progress.status_code == 200
    assert progress.json()["totalTrials"] == 1

    evaluators = client.get(
        f"/api/v1/projects/{project_id}/evaluators",
        headers=headers,
    ).json()
    recall = next(item for item in evaluators if item["name"] == "recall_at_k")
    assert "execution.retrieval.items" in recall["requiredFields"]
    ragas_metrics = client.get(
        f"/api/v1/projects/{project_id}/ragas/metrics",
        headers=headers,
    ).json()
    assert {item["name"] for item in ragas_metrics} == {
        "ragas_context_precision",
        "ragas_context_recall",
        "ragas_faithfulness",
        "ragas_answer_correctness",
        "ragas_answer_relevancy",
    }
    assert all(item["requiredFields"] for item in ragas_metrics)
    deepeval_metrics = client.get(
        f"/api/v1/projects/{project_id}/deepeval/metrics",
        headers=headers,
    ).json()
    assert {item["name"] for item in deepeval_metrics} == {
        "deepeval_task_completion",
        "deepeval_tool_correctness",
        "deepeval_argument_correctness",
        "deepeval_step_efficiency",
        "deepeval_g_eval",
    }
    assert all(
        item["config"]["thirdPartyVersion"] == "4.3.7"
        for item in deepeval_metrics
    )

    with client.app.state.session_factory() as session, session.begin():
        session.execute(
            text(
                "UPDATE evaluation_runs SET status = 'COMPLETED' "
                "WHERE id = :run_id"
            ),
            {"run_id": run_id},
        )
    cancel_completed = client.post(
        f"/api/v1/projects/{project_id}/runs/{run_id}/cancel",
        headers=headers,
    )
    assert cancel_completed.status_code == 409
    assert cancel_completed.json()["error"]["code"] == "HTTP_409"
    completed = client.get(
        f"/api/v1/projects/{project_id}/runs/{run_id}",
        headers=headers,
    )
    assert completed.json()["status"] == "COMPLETED"


@pytest.mark.postgres
def test_experiment_batch_endpoints_return_404_for_unknown_batch(
    client: TestClient,
) -> None:
    project_id, token = create_project(client)
    headers = auth_headers(token)
    params = {"leftBatchId": "missing-left", "rightBatchId": "missing-right"}

    for path in (
        "compare-batches",
        "sample-diff",
    ):
        response = client.get(
            f"/api/v1/projects/{project_id}/experiments/{path}",
            headers=headers,
            params=params,
        )

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "HTTP_404"


@pytest.mark.postgres
def test_workspace_queries_keep_hidden_context_and_real_pagination(
    client: TestClient,
) -> None:
    project_id, token = create_project(client)
    headers = auth_headers(token)
    dataset = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        headers=headers,
        json={"name": "workspace-cases", "kind": "CANDIDATE"},
    ).json()
    records = [
        {
            "caseKey": f"case-{index}",
            "caseType": "RAG",
            "targetInput": {"query": f"问题 {index}"},
            "evaluationContext": {"expected": {"answer": f"参考答案 {index}"}},
            "metadata": {"reviewStatus": "UNREVIEWED_CANDIDATE"},
        }
        for index in (1, 2)
    ]
    imported = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset['id']}/versions/import",
        headers=headers,
        files={"file": ("cases.json", json.dumps(records), "application/json")},
        data={"caseType": "RAG", "publish": "true"},
    )
    assert imported.status_code == 200, imported.text
    version_id = imported.json()["id"]
    cases = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/{version_id}/cases",
        headers=headers,
        params={"page": 2, "pageSize": 1},
    )
    assert cases.status_code == 200, cases.text
    assert cases.json()["pagination"]["total"] == 2
    assert len(cases.json()["data"]) == 1
    assert "参考答案" not in cases.text
    assert "evaluationContext" not in cases.text
    evaluation_view = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/{version_id}/evaluation-view",
        headers=headers,
    )
    assert evaluation_view.status_code == 200, evaluation_view.text
    assert evaluation_view.json()["audience"] == "PROJECT_EVALUATION_VIEW"
    assert "参考答案 1" in evaluation_view.text

    target = client.post(
        f"/api/v1/projects/{project_id}/targets",
        headers=headers,
        json={"name": "workspace-target", "targetType": "RAG"},
    ).json()
    rejected = client.post(
        f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
        headers=headers,
        json={
            "adapterName": "deterministic-bm25-rag",
            "adapterConfig": {"token": "should-not-be-stored"},
            "capabilities": ["RETRIEVAL"],
            "publish": True,
        },
    )
    assert rejected.status_code == 422
    created = client.post(
        f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
        headers=headers,
        json={
            "adapterName": "deterministic-bm25-rag",
            "adapterConfig": {},
            "capabilities": ["RETRIEVAL"],
            "publish": True,
        },
    )
    assert created.status_code == 200, created.text
    detail = client.get(
        f"/api/v1/projects/{project_id}/target-versions/{created.json()['id']}",
        headers=headers,
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["executionClass"] == "DETERMINISTIC_TEST_DOUBLE"
    assert detail.json()["workerExecutable"] is True

    benchmark = client.post(
        f"/api/v1/projects/{project_id}/benchmarks",
        headers=headers,
        json={"name": "workspace-benchmark", "benchmarkType": "RAG"},
    ).json()
    benchmark_version = client.post(
        f"/api/v1/projects/{project_id}/benchmarks/{benchmark['id']}/versions",
        headers=headers,
        json={
            "datasetVersionId": version_id,
            "evaluatorNames": ["recall_at_k"],
            "trialsPerCase": 1,
            "thresholdPolicy": {},
            "ragMode": "RETRIEVAL_ONLY",
            "publish": True,
        },
    )
    assert benchmark_version.status_code == 200, benchmark_version.text
    frozen = client.get(
        f"/api/v1/projects/{project_id}/benchmark-versions/{benchmark_version.json()['id']}",
        headers=headers,
    )
    assert frozen.status_code == 200
    assert frozen.json()["trialsPerCase"] == 1
    assert frozen.json()["status"] == "PUBLISHED"
    run = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "workspace-page-run"},
        json={
            "name": "workspace-run",
            "benchmarkVersionId": benchmark_version.json()["id"],
            "targetVersionId": created.json()["id"],
            "ragMode": "RETRIEVAL_ONLY",
            "maxConcurrency": 1,
            "timeoutSeconds": 30,
            "maxAttempts": 1,
            "evaluatorMaxAttempts": 1,
            "seed": 7,
        },
    )
    assert run.status_code == 202, run.text
    second_page = client.get(
        f"/api/v1/projects/{project_id}/runs/{run.json()['id']}/trials",
        headers=headers,
        params={"page": 2, "pageSize": 1},
    )
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()["pagination"]["total"] == 2
    assert len(second_page.json()["data"]) == 1
    assert client.get(
        f"/api/v1/projects/{project_id}/judge-configs",
        headers=headers,
    ).json() == []


@pytest.mark.postgres
def test_agent_demo_bootstrap_creates_frozen_matching_assets(
    client: TestClient,
) -> None:
    project_id, token = create_project(client)
    headers = auth_headers(token)

    response = client.post(
        f"/api/v1/projects/{project_id}/workspace/bootstrap",
        headers=headers,
        json={"kind": "agent_demo"},
    )

    assert response.status_code == 200, response.text
    bootstrap = response.json()
    assert bootstrap["kind"] == "agent_demo"
    assert bootstrap["reviewStatus"] == "DEMO"
    assert bootstrap["executionClass"] == "DETERMINISTIC_TEST_DOUBLE"
    assert bootstrap["workerExecutable"] is True
    assert bootstrap["caseCount"] == 6
    assert bootstrap["trialsPerCase"] == 1
    assert "not a company golden set" in bootstrap["note"]

    evaluation_view = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/"
        f"{bootstrap['datasetVersionId']}/evaluation-view",
        headers=headers,
    )
    assert evaluation_view.status_code == 200, evaluation_view.text
    cases = evaluation_view.json()["cases"]
    assert len(cases) == 6
    assert {case["caseKey"] for case in cases} == {
        "normal-completion",
        "argument-error",
        "permission-violation",
        "tool-recovery",
        "alternate-path",
        "false-success",
    }
    assert all(case["metadata"]["reviewStatus"] == "DEMO" for case in cases)
    assert all(
        case["metadata"]["executionClass"] == "DETERMINISTIC_TEST_DOUBLE"
        for case in cases
    )

    run = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "agent-demo-golden-path"},
        json={
            "name": "agent-demo-golden-path",
            "benchmarkVersionId": bootstrap["benchmarkVersionId"],
            "targetVersionId": bootstrap["targetVersionId"],
            "maxConcurrency": 2,
            "timeoutSeconds": 30,
            "maxAttempts": 1,
            "evaluatorMaxAttempts": 1,
            "seed": 42,
        },
    )
    assert run.status_code == 202, run.text
    assert run.json()["totalTrials"] == 6
    targets = client.get(
        f"/api/v1/projects/{project_id}/targets",
        headers=headers,
    )
    assert targets.status_code == 200, targets.text
    assert targets.json()[0]["displayName"] == "Agent · 内置示例"
    board = client.get(
        f"/api/v1/projects/{project_id}/runs/board",
        headers=headers,
    )
    assert board.status_code == 200, board.text
    assert board.json()["data"][0]["canonicalName"] == (
        "Agent · 内置示例 v1 · Agent Golden Path Demo Benchmark"
    )
    assert board.json()["data"][0]["displayName"].endswith(
        "Agent · 内置示例 v1 · Agent Golden Path Demo Benchmark"
    )
    target_version = client.get(
        f"/api/v1/projects/{project_id}/target-versions/{bootstrap['targetVersionId']}",
        headers=headers,
    )
    assert target_version.status_code == 200, target_version.text
    version_detail = target_version.json()
    next_version = client.post(
        f"/api/v1/projects/{project_id}/targets/{version_detail['targetId']}/versions",
        headers=headers,
        json={
            "adapterName": version_detail["adapterName"],
            "adapterConfig": version_detail["adapterConfig"],
            "capabilities": version_detail["capabilities"],
            "publish": True,
        },
    )
    assert next_version.status_code == 200, next_version.text
    assert next_version.json()["version"] == 2
    candidate = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "agent-demo-version-compare"},
        json={
            "benchmarkVersionId": bootstrap["benchmarkVersionId"],
            "targetVersionId": next_version.json()["id"],
            "maxConcurrency": 1,
            "timeoutSeconds": 30,
            "maxAttempts": 1,
            "evaluatorMaxAttempts": 1,
            "seed": 42,
        },
    )
    assert candidate.status_code == 202, candidate.text
    comparison = client.get(
        f"/api/v1/projects/{project_id}/experiments/compare-runs",
        headers=headers,
        params={"leftRunId": run.json()["id"], "rightRunId": candidate.json()["id"]},
    )
    assert comparison.status_code == 200, comparison.text
    comparison_payload = comparison.json()
    assert comparison_payload["comparisonMode"] == "SAME_SYSTEM_VERSION"
    target_check = next(
        item
        for item in comparison_payload["checks"]
        if item["key"] == "target_version_id"
    )
    assert target_check["status"] == "ALLOWED"
    assert comparison_payload["verdict"]["status"] == "INCOMPLETE"
    diagnosis = client.get(
        f"/api/v1/projects/{project_id}/runs/{candidate.json()['id']}/diagnosis",
        headers=headers,
        params={"baselineRunId": run.json()["id"]},
    )
    assert diagnosis.status_code == 200, diagnosis.text
    diagnosis_payload = diagnosis.json()
    assert diagnosis_payload["status"] == "RUNNING"
    assert diagnosis_payload["verdict"]["status"] == "RUNNING"
    assert "测评诊断报告" in diagnosis_payload["markdown"]

    second = client.post(
        f"/api/v1/projects/{project_id}/workspace/bootstrap",
        headers=headers,
        json={"kind": "agent_demo"},
    )
    assert second.status_code == 200, second.text
    second_bootstrap = second.json()
    assert second_bootstrap["datasetVersionId"] != bootstrap["datasetVersionId"]
    assert second_bootstrap["targetVersionId"] != bootstrap["targetVersionId"]
    assert second_bootstrap["benchmarkVersionId"] != bootstrap["benchmarkVersionId"]
    assert second_bootstrap["caseCount"] == 6
    first_view_after_second = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/"
        f"{bootstrap['datasetVersionId']}/evaluation-view",
        headers=headers,
    )
    assert first_view_after_second.status_code == 200
    assert len(first_view_after_second.json()["cases"]) == 6

    unknown = client.post(
        f"/api/v1/projects/{project_id}/workspace/bootstrap",
        headers=headers,
        json={"kind": "unknown"},
    )
    assert unknown.status_code == 422


@pytest.mark.postgres
def test_http_target_host_allowlist_fails_closed_until_global_is_set(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "evalhub.adapters.http.socket.getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    project_id, token = create_project(client)
    headers = auth_headers(token)
    target = client.post(
        f"/api/v1/projects/{project_id}/targets",
        headers=headers,
        json={"name": "http-target", "targetType": "RAG"},
    ).json()
    path = f"/api/v1/projects/{project_id}/targets/{target['id']}/versions"

    def create(hosts: list[str], endpoint: str = "https://api.example/run"):
        return client.post(
            path,
            headers=headers,
            json={
                "adapterName": "configurable-http",
                "adapterConfig": {"endpoint": endpoint, "allowed_hosts": hosts},
                "capabilities": ["RETRIEVAL"],
                "publish": True,
            },
        )

    closed = create(["api.example"])
    assert closed.status_code == 422
    assert "allowlist is empty" in closed.text
    monkeypatch.setattr(
        deps,
        "settings",
        replace(settings, allowed_target_hosts=frozenset({"api.example"})),
    )
    inherited = create([], endpoint="https://api.example/run")
    assert inherited.status_code == 200, inherited.text
    outside = create([], endpoint="https://evil.example/run")
    assert outside.status_code == 422
    assert "not allowlisted" in outside.text
    expanded = create(["evil.example"])
    assert expanded.status_code == 422
    assert "expands" in expanded.text


@pytest.mark.postgres
def test_workbench_login_opens_projects_by_category(client: TestClient) -> None:
    denied = client.post(
        "/api/v1/login",
        json={"username": "admin", "password": "nope"},
    )
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "INVALID_LOGIN"

    logged_in = client.post(
        "/api/v1/login",
        json={"username": "admin", "password": "admin"},
    )
    assert logged_in.status_code == 200, logged_in.text
    body = logged_in.json()
    assert body["username"] == "admin"
    assert "password" not in body
    token = body["token"]
    name = f"customs-{time.time_ns()}"
    created = client.post(
        "/api/v1/workspace/projects",
        headers=auth_headers(token),
        json={"name": name, "category": "海关"},
    )
    assert created.status_code == 200, created.text
    assert "token" not in created.json()
    project_id = created.json()["id"]
    listing = client.get("/api/v1/workspace/projects", headers=auth_headers(token))
    assert listing.status_code == 200
    match = next(item for item in listing.json()["data"] if item["id"] == project_id)
    assert match["category"] == "海关"
    assert match["name"] == name
    opened = client.get(
        f"/api/v1/projects/{project_id}/datasets",
        headers=auth_headers(token),
    )
    assert opened.status_code == 200, opened.text
    missing = client.get(
        "/api/v1/projects/missing-project/datasets",
        headers=auth_headers(token),
    )
    assert missing.status_code == 404


@pytest.mark.postgres
def test_dataset_unfreeze_adds_cases_and_reports_the_total(client: TestClient) -> None:
    project_id, token = create_project(client)
    headers = auth_headers(token)
    dataset = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        headers=headers,
        json={"name": f"manual-{time.time_ns()}", "kind": "CUSTOM"},
    )
    assert dataset.status_code == 200, dataset.text
    dataset_id = dataset.json()["id"]
    record = {
        "caseKey": "row-1",
        "caseType": "LLM",
        "targetInput": {"query": "第一问"},
        "evaluationContext": {"expected": {"answer": "hidden gold"}},
    }
    imported = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/import",
        headers=headers,
        files={"file": ("rows.jsonl", json.dumps(record), "application/x-ndjson")},
        data={"caseType": "LLM", "publish": "true"},
    )
    assert imported.status_code == 200, imported.text
    version_id = imported.json()["id"]
    blocked = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset_id}/cases",
        headers=headers,
        json={"caseKey": "row-2", "caseType": "LLM", "query": "第二问"},
    )
    assert blocked.status_code == 409, blocked.text
    unfrozen = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/unfreeze",
        headers=headers,
    )
    assert unfrozen.status_code == 200, unfrozen.text
    assert unfrozen.json()["status"] == "DRAFT"
    added = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset_id}/cases",
        headers=headers,
        json={"caseKey": "row-2", "caseType": "LLM", "query": "第二问"},
    )
    assert added.status_code == 200, added.text
    assert added.json()["caseCount"] == 2
    structure = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/{version_id}/structure",
        headers=headers,
    )
    assert structure.status_code == 200, structure.text
    assert structure.json()["caseCount"] == 2
    assert "hidden gold" not in structure.text
    listing = client.get(f"/api/v1/projects/{project_id}/datasets", headers=headers)
    listed = next(item for item in listing.json()["data"] if item["id"] == dataset_id)
    assert listed["caseCount"] == 2
    assert listed["caseTypes"] == ["LLM"]


@pytest.mark.postgres
def test_a_run_can_start_from_a_dataset_without_a_benchmark(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "evalhub.adapters.http.socket.getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    monkeypatch.setattr(
        deps,
        "settings",
        replace(
            settings,
            allowed_target_hosts=frozenset({"customs.example"}),
            allowed_model_hosts=frozenset({"judge.example"}),
        ),
    )
    project_id, token = create_project(client)
    headers = auth_headers(token)
    target = client.post(
        f"/api/v1/projects/{project_id}/targets",
        headers=headers,
        json={"name": "customs", "targetType": "AGENT"},
    ).json()
    version = client.post(
        f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
        headers=headers,
        json={
            "adapterName": "customs-gateway",
            "adapterConfig": {
                "gateway_url": "https://customs.example",
                "username_secret_ref": "env://CUSTOMS_USERNAME",
                "password_secret_ref": "env://CUSTOMS_PASSWORD",
                "allowed_hosts": ["customs.example"],
                "agent_execution_mode": "TEST",
            },
            "capabilities": ["TOOLS", "TRACE"],
            "publish": True,
        },
    )
    assert version.status_code == 200, version.text
    dataset = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        headers=headers,
        json={"name": "customs-cases", "kind": "AGENT"},
    ).json()
    added = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset['id']}/cases",
        headers=headers,
        json={"caseKey": "q1", "caseType": "AGENT", "query": "进口需要哪些单证"},
    )
    assert added.status_code == 200, added.text
    dataset_version_id = client.get(
        f"/api/v1/projects/{project_id}/datasets/{dataset['id']}/versions",
        headers=headers,
    ).json()[-1]["id"]

    neither = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "customs-neither"},
        json={"name": "customs smoke", "targetVersionId": version.json()["id"]},
    )
    assert neither.status_code == 422, neither.text

    runs = []
    for key in ("customs-first", "customs-second"):
        response = client.post(
            f"/api/v1/projects/{project_id}/runs",
            headers={**headers, "Idempotency-Key": key},
            json={
                "name": "customs smoke",
                "datasetVersionId": dataset_version_id,
                "targetVersionId": version.json()["id"],
            },
        )
        assert response.status_code == 202, response.text
        runs.append(response.json()["id"])
    assert runs[0] != runs[1]
    benchmarks = [
        client.get(f"/api/v1/projects/{project_id}/runs/{run_id}", headers=headers).json()
        for run_id in runs
    ]
    assert benchmarks[0]["spec"]["benchmarkVersionId"] == benchmarks[1]["spec"][
        "benchmarkVersionId"
    ]

    no_model = client.post(
        f"/api/v1/projects/{project_id}/runs/{runs[0]}/judge-scores",
        headers={**headers, "Idempotency-Key": "judge-first"},
        json={},
    )
    assert no_model.status_code == 422, no_model.text
    assert "使用中的 AGENT 打分模型" in no_model.text
    scores = client.get(
        f"/api/v1/projects/{project_id}/runs/{runs[0]}/judge-scores",
        headers=headers,
    )
    assert scores.status_code == 200, scores.text
    assert scores.json()["data"][0]["score"] is None
    assert benchmarks[0]["spec"]["judgeConfigVersionIds"] == []

    model = client.post(
        f"/api/v1/projects/{project_id}/model-providers",
        headers=headers,
        json={"name": "Qwen 打分", "purpose": "JUDGE", "caseType": "AGENT"},
    )
    assert model.status_code == 200, model.text
    model_version = client.post(
        f"/api/v1/projects/{project_id}/model-providers/{model.json()['id']}/versions",
        headers=headers,
        json={
            "baseUrl": "https://judge.example/v1",
            "modelId": "Qwen3.6-27B",
            "secretRef": "env://EVALHUB_QWEN_API_KEY",
            "allowedHosts": ["judge.example"],
            "capabilities": ["CHAT"],
        },
    )
    assert model_version.status_code == 200, model_version.text
    standard = client.post(
        f"/api/v1/projects/{project_id}/evaluation-standards",
        headers=headers,
        json={
            "name": "回答质量",
            "caseType": "AGENT",
            "standard": "答到点上接近 1。",
            "promptTemplate": "输入 {input}\n标准 {expected}\n输出 {output}",
        },
    )
    assert standard.status_code == 200, standard.text
    scored = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": "customs-scored"},
        json={
            "name": "customs scored",
            "datasetVersionId": dataset_version_id,
            "targetVersionId": version.json()["id"],
        },
    )
    assert scored.status_code == 202, scored.text
    spec = client.get(
        f"/api/v1/projects/{project_id}/runs/{scored.json()['id']}", headers=headers
    ).json()["spec"]
    assert len(spec["judgeConfigVersionIds"]) == 1
    assert spec["benchmarkVersionId"] == benchmarks[0]["spec"]["benchmarkVersionId"]
    evaluators = {
        item["id"]: item["name"]
        for item in client.get(
            f"/api/v1/projects/{project_id}/evaluators",
            headers=headers,
        ).json()
    }
    assert {
        evaluators[item] for item in spec["evaluatorVersionIds"]
    } >= {
        "rubric_judge",
        "tool_execution_success_rate",
        "invalid_tool_call_rate",
        "redundant_tool_call_count",
        "recovery_success_rate",
    }
    board = client.get(
        f"/api/v1/projects/{project_id}/runs/board",
        headers=headers,
        params={"lane": "AGENT", "order": "asc"},
    )
    assert board.status_code == 200, board.text
    listed = board.json()
    assert listed["laneCounts"]["AGENT"] == 3
    assert [row["id"] for row in listed["data"]] == [*runs, scored.json()["id"]]
    assert listed["data"][0]["datasetName"] == "customs-cases"
    assert listed["data"][0]["averageScore"] is None


@pytest.mark.postgres
def test_scoring_models_can_be_selected_and_standards_stay_separate(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        deps,
        "settings",
        replace(settings, allowed_model_hosts=frozenset({"judge.example"})),
    )
    project_id, token = create_project(client)
    headers = auth_headers(token)

    def add_model(name: str) -> str:
        created = client.post(
            f"/api/v1/projects/{project_id}/model-providers",
            headers=headers,
            json={"name": name, "purpose": "JUDGE", "caseType": "AGENT"},
        )
        assert created.status_code == 200, created.text
        version = client.post(
            f"/api/v1/projects/{project_id}/model-providers/{created.json()['id']}/versions",
            headers=headers,
            json={
                "baseUrl": "https://judge.example/v1",
                "modelId": "Qwen3.6-27B",
                "secretRef": "env://EVALHUB_QWEN_API_KEY",
                "allowedHosts": ["judge.example"],
                "capabilities": ["CHAT"],
            },
        )
        assert version.status_code == 200, version.text
        return created.json()["id"]

    first = add_model("主评分")
    second = add_model("备用评分")
    listed = client.get(f"/api/v1/projects/{project_id}/model-providers", headers=headers).json()
    active = {item["providerId"]: item["active"] for item in listed}
    assert active[first] is True
    assert active[second] is False
    chosen = client.post(
        f"/api/v1/projects/{project_id}/model-providers/{second}/activation",
        headers=headers,
    )
    assert chosen.status_code == 200, chosen.text
    listed = client.get(f"/api/v1/projects/{project_id}/model-providers", headers=headers).json()
    active = {item["providerId"]: item["active"] for item in listed}
    assert active[first] is False
    assert active[second] is True
    renamed = client.patch(
        f"/api/v1/projects/{project_id}/model-providers/{second}",
        headers=headers,
        json={"name": "当前评分", "caseType": "LLM"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["caseType"] == "LLM"
    removed = client.delete(
        f"/api/v1/projects/{project_id}/model-providers/{first}",
        headers=headers,
    )
    assert removed.status_code == 204, removed.text
    refused = client.post(
        f"/api/v1/projects/{project_id}/evaluation-standards",
        headers=headers,
        json={
            "name": "缺字段",
            "caseType": "AGENT",
            "standard": "缺材料不要记 0 分。",
            "promptTemplate": "只看 {output}",
        },
    )
    assert refused.status_code == 422
    created = client.post(
        f"/api/v1/projects/{project_id}/evaluation-standards",
        headers=headers,
        json={
            "name": "海关可比分析",
            "caseType": "AGENT",
            "standard": "画像和财务一致时接近 1。",
            "promptTemplate": "输入 {input}\n标准 {expected}\n输出 {output}",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["projectId"] == project_id
    assert "promptTemplate" in created.json()
    duplicate = client.post(
        f"/api/v1/projects/{project_id}/evaluation-standards",
        headers=headers,
        json={
            "name": "另一条 Agent 标准",
            "caseType": "AGENT",
            "standard": "另一条标准。",
            "promptTemplate": "输入 {input}\n标准 {expected}\n输出 {output}",
        },
    )
    assert duplicate.status_code == 409, duplicate.text
    deleted = client.delete(
        f"/api/v1/projects/{project_id}/evaluation-standards/{created.json()['id']}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text
