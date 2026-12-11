from __future__ import annotations

import argparse
import json
import time

import httpx

from evalhub.demos.agent import create_agent_cases
from evalhub.demos.rag import create_demo_cases


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:58001")
    parser.add_argument("--admin-token", default="dev-admin-token")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        project = client.post(
            "/api/v1/projects",
            headers={"X-Admin-Token": args.admin_token},
            json={"name": f"phase1b-e2e-{int(time.time())}"},
        )
        project.raise_for_status()
        project_data = project.json()
        headers = {"Authorization": f"Bearer {project_data['token']}"}
        project_id = project_data["id"]

        rag = run_rag(client, project_id, headers)
        agent = run_agent(client, project_id, headers)
        print(
            json.dumps(
                {
                    "projectId": project_id,
                    "rag": rag,
                    "agent": agent,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


def run_rag(client: httpx.Client, project_id: str, headers: dict[str, str]) -> dict:
    dataset = create_dataset(client, project_id, headers, "rag-e2e", "GOLDEN")
    cases = [case.model_dump(mode="json") for case in create_demo_cases()]
    version = import_cases(client, project_id, headers, dataset["id"], cases, "RAG")
    target = create_target(client, project_id, headers, "rag-target", "RAG")
    target_version = create_target_version(
        client,
        project_id,
        headers,
        target["id"],
        "deterministic-bm25-rag",
        {},
        ["RETRIEVAL"],
    )
    benchmark = create_benchmark(client, project_id, headers, "rag-benchmark", "RAG")
    benchmark_version = create_benchmark_version(
        client,
        project_id,
        headers,
        benchmark["id"],
        version["id"],
        ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"],
    )
    run = create_run(
        client,
        project_id,
        headers,
        "rag-e2e-run",
        benchmark_version["id"],
        target_version["id"],
        f"rag-{int(time.time_ns())}",
    )
    progress = wait_for_run(client, project_id, headers, run["id"])
    report = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/report",
        headers=headers,
    )
    report.raise_for_status()
    return {"runId": run["id"], "progress": progress, "report": report.json()}


def run_agent(client: httpx.Client, project_id: str, headers: dict[str, str]) -> dict:
    dataset = create_dataset(client, project_id, headers, "agent-e2e", "GOLDEN")
    cases = [case.model_dump(mode="json") for case in create_agent_cases()]
    version = import_cases(client, project_id, headers, dataset["id"], cases, "AGENT")
    environments = client.get(
        f"/api/v1/projects/{project_id}/dataset-versions/{version['id']}"
        "/agent-environments",
        headers=headers,
    )
    environments.raise_for_status()
    target = create_target(client, project_id, headers, "agent-target", "AGENT")
    target_version = create_target_version(
        client,
        project_id,
        headers,
        target["id"],
        "scripted-agent",
        {},
        ["TOOLS", "TRACE"],
    )
    benchmark = create_benchmark(client, project_id, headers, "agent-benchmark", "AGENT")
    benchmark_version = create_benchmark_version(
        client,
        project_id,
        headers,
        benchmark["id"],
        version["id"],
        [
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
            "deepeval_tool_correctness",
        ],
        trials_per_case=2,
    )
    run = create_run(
        client,
        project_id,
        headers,
        "agent-e2e-run",
        benchmark_version["id"],
        target_version["id"],
        f"agent-{int(time.time_ns())}",
    )
    progress = wait_for_run(client, project_id, headers, run["id"])
    report = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/report",
        headers=headers,
    )
    report.raise_for_status()
    trials = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/trials",
        headers=headers,
        params={"pageSize": 20},
    ).json()["data"]
    normal = next(item for item in trials if item["caseKey"] == "normal-completion")
    agent_trace = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}"
        f"/execution-results/{normal['executionResultId']}/agent-trace",
        headers=headers,
    )
    agent_trace.raise_for_status()
    agent_stability = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/agent-stability",
        headers=headers,
    )
    agent_stability.raise_for_status()
    agent_failures = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/agent-failures",
        headers=headers,
    )
    agent_failures.raise_for_status()
    agent_report = client.get(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/agent-report",
        headers=headers,
    )
    agent_report.raise_for_status()
    evaluators = client.get(f"/api/v1/projects/{project_id}/evaluators", headers=headers).json()
    task_evaluator = next(item for item in evaluators if item["name"] == "task_completion")
    before_batches = client.get(
        f"/api/v1/projects/{project_id}/execution-results/{normal['executionResultId']}/batches",
        headers=headers,
    ).json()
    rescore = client.post(
        f"/api/v1/projects/{project_id}/runs/{run['id']}/rescore",
        headers={**headers, "Idempotency-Key": f"rescore-{run['id']}"},
        json={
            "executionResultId": normal["executionResultId"],
            "evaluatorVersionIds": [task_evaluator["id"]],
        },
    )
    rescore.raise_for_status()
    deadline = time.monotonic() + 60
    after_batches = before_batches
    while time.monotonic() < deadline:
        after_batches = client.get(
            f"/api/v1/projects/{project_id}/execution-results/{normal['executionResultId']}/batches",
            headers=headers,
        ).json()
        if len(after_batches) > len(before_batches):
            break
        time.sleep(0.5)
    return {
        "runId": run["id"],
        "progress": progress,
        "report": report.json(),
        "executionResultId": normal["executionResultId"],
        "batchCountBeforeRescore": len(before_batches),
        "batchCountAfterRescore": len(after_batches),
        "trace": agent_trace.json(),
        "stability": agent_stability.json(),
        "failures": agent_failures.json(),
        "agentReport": agent_report.json(),
        "environments": environments.json(),
    }


def create_dataset(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    name: str,
    kind: str,
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        headers=headers,
        json={"name": name, "kind": kind},
    )
    response.raise_for_status()
    return response.json()


def import_cases(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    dataset_id: str,
    cases: list[dict],
    case_type: str,
) -> dict:
    content = "\n".join(json.dumps(case, ensure_ascii=False) for case in cases)
    response = client.post(
        f"/api/v1/projects/{project_id}/datasets/{dataset_id}/versions/import",
        headers=headers,
        files={"file": ("dataset.jsonl", content, "application/x-ndjson")},
        data={"caseType": case_type, "publish": "true"},
    )
    response.raise_for_status()
    return response.json()


def create_target(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    name: str,
    target_type: str,
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/targets",
        headers=headers,
        json={"name": name, "targetType": target_type},
    )
    response.raise_for_status()
    return response.json()


def create_target_version(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    target_id: str,
    adapter_name: str,
    config: dict,
    capabilities: list[str],
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/targets/{target_id}/versions",
        headers=headers,
        json={
            "adapterName": adapter_name,
            "adapterConfig": config,
            "capabilities": capabilities,
            "publish": True,
        },
    )
    response.raise_for_status()
    return response.json()


def create_benchmark(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    name: str,
    benchmark_type: str,
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/benchmarks",
        headers=headers,
        json={"name": name, "benchmarkType": benchmark_type},
    )
    response.raise_for_status()
    return response.json()


def create_benchmark_version(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    benchmark_id: str,
    dataset_version_id: str,
    evaluator_names: list[str],
    *,
    trials_per_case: int = 1,
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/benchmarks/{benchmark_id}/versions",
        headers=headers,
        json={
            "datasetVersionId": dataset_version_id,
            "evaluatorNames": evaluator_names,
            "trialsPerCase": trials_per_case,
            "thresholdPolicy": {},
            "publish": True,
        },
    )
    response.raise_for_status()
    return response.json()


def create_run(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    name: str,
    benchmark_version_id: str,
    target_version_id: str,
    idempotency_key: str,
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/runs",
        headers={**headers, "Idempotency-Key": idempotency_key},
        json={
            "name": name,
            "benchmarkVersionId": benchmark_version_id,
            "targetVersionId": target_version_id,
            "maxConcurrency": 2,
            "timeoutSeconds": 30,
            "maxAttempts": 2,
            "evaluatorMaxAttempts": 1,
            "seed": 42,
        },
    )
    response.raise_for_status()
    return response.json()


def wait_for_run(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    run_id: str,
) -> dict:
    deadline = time.monotonic() + 90
    last = None
    while time.monotonic() < deadline:
        response = client.get(
            f"/api/v1/projects/{project_id}/runs/{run_id}/progress",
            headers=headers,
        )
        response.raise_for_status()
        last = response.json()
        if last["status"] in {
            "COMPLETED",
            "COMPLETED_WITH_ERRORS",
            "INCOMPLETE",
            "CANCELLED",
            "FAILED",
        }:
            return last
        time.sleep(0.5)
    raise TimeoutError(f"run {run_id} did not finish; last progress={last}")


if __name__ == "__main__":
    main()
