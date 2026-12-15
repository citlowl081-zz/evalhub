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
    provider_version = client.post(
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
    assert provider_version.status_code == 200, provider_version.text
    assert provider_version.json()["purpose"] == "JUDGE"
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
def test_rag_quick_assets_and_compatibility(client):
    project, token = create_project(client)
    base = f"/api/v1/projects/{project}"
    headers = auth_headers(token)

    def prepare(kind):
        response = client.post(base + "/workspace/bootstrap", headers=headers, json={"kind": kind})
        assert response.status_code == 200, response.text
        return response.json()

    first = prepare("rag_demo")
    second = prepare("rag_demo")
    assert first["executionClass"] == "DETERMINISTIC_TEST_DOUBLE"
    assert first["caseCount"] == 8 and first["workerExecutable"]
    assert first["benchmarkVersionId"] != second["benchmarkVersionId"]
    for key, count in [("benchmarkVersionId", 4), ("ragasBenchmarkVersionId", 7)]:
        version = client.get(base + "/benchmark-versions/" + first[key], headers=headers).json()
        assert version["datasetVersionId"] == first["datasetVersionId"]
        assert len(version["evaluatorVersionIds"]) == count
        result = client.post(
            base + "/rag/compatibility-checks",
            headers=headers,
            json={"benchmarkVersionId": first[key], "targetVersionId": first["targetVersionId"]},
        ).json()
        assert len(result["incompatibleMetrics"]) == count - 4
        assert all(
            "LLM metric requires a judge config" in m["reasons"]
            for m in result["incompatibleMetrics"]
        )
    agent = prepare("agent_demo")
    for asset, metric in [(first, "task_completion"), (agent, "mrr")]:
        response = client.post(
            base + "/benchmarks/" + asset["benchmarkId"] + "/versions",
            headers=headers,
            json={"datasetVersionId": asset["datasetVersionId"], "evaluatorNames": [metric]},
        )
        assert response.status_code in (400, 422) and "caseType" in response.text


@pytest.mark.postgres
def test_electric_replay_report(client):
    import asyncio

    import httpx

    from evalhub.persistence.postgres import PostgresRepository
    from evalhub.worker.factory import create_worker_runner
    from scripts.electric_kb import build_cases, run_probe, submit_replay

    project, token = create_project(client)
    rows = [
        dict(
            documentId="d",
            documentVersion="1",
            documentName="manual",
            chunkId=str(i),
            quote=f"维护周期{i}为一年。",
        )
        for i in range(2)
    ]

    def reply(request):
        items = (
            []
            if "周期1" in json.loads(request.content)["query"]
            else [
                dict(
                    itemId="d:0", documentId="d", documentVersion="1", chunkId="0", rank=1, score=0
                )
            ]
        )
        return httpx.Response(
            200,
            json={
                "data": {
                    "items": items,
                    "trace": {
                        "spans": [
                            dict(
                                spanType="RETRIEVER",
                                name="ragflow.retrieval",
                                startedAt="2026-12-01T00:00:00Z",
                                endedAt="2026-12-01T00:00:01Z",
                            )
                        ]
                    },
                }
            },
        )

    async def capture():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as http:
            return await run_probe(
                "kb",
                build_cases("kb", rows),
                http,
                settings=replace(
                    settings,
                    allowed_target_hosts=frozenset({"127.0.0.1"}),
                    allow_private_targets=True,
                ),
            )

    from unittest.mock import patch

    with patch.dict(os.environ, ELECTRIC_KB_EVAL_TOKEN="fixture-only"):
        _, state = asyncio.run(capture())
    client.headers.update(auth_headers(token))
    run_id = submit_replay(client, project, state)
    repo = PostgresRepository(client.app.state.session_factory, project)
    config = repo.get_target(repo.get_run(run_id).spec.target_version_id).adapter_config
    assert "一年" not in str(config) and "fixture-only" not in str(config)
    runner = create_worker_runner(repo, run_id, worker_id="test")
    asyncio.run(runner.run(run_id))
    report = client.get(f"/api/v1/projects/{project}/runs/{run_id}/report").json()
    assert len(report["metrics"]) == 4
    assert report["metrics"]["recall_at_k"]["value"] == 0.5
    for trial in repo.list_trials(run_id):
        result = repo.get_execution(trial.execution_result_id)
        assert result.trace.spans[0].name == "ragflow.retrieval"
        assert result.retrieval.top_k == 3
        assert (
            client.get(f"/api/v1/projects/{project}/traces/{result.trace.trace_id}").status_code
            == 200
        )
    second = submit_replay(client, project, state)
    asyncio.run(create_worker_runner(repo, second, worker_id="test").run(second))
    assert repo.get_run(second).status == "COMPLETED"
