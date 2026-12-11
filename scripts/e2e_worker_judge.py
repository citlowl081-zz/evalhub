from __future__ import annotations

import argparse
import json
import time
from urllib.parse import urlparse

import httpx


def wait_for_run(client: httpx.Client, project_id: str, headers: dict, run_id: str):
    deadline = time.monotonic() + 120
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
            "FAILED",
        }:
            return last
        time.sleep(0.5)
    raise TimeoutError(last)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:58001")
    parser.add_argument("--mock-url", default="http://127.0.0.1:59090")
    parser.add_argument(
        "--provider-mock-url",
        default=None,
        help="mock URL as seen by API/Worker containers; defaults to --mock-url",
    )
    parser.add_argument("--admin-token", default="dev-admin-token")
    args = parser.parse_args()
    provider_mock_url = args.provider_mock_url or args.mock_url
    stats_before = httpx.get(f"{args.mock_url}/stats", timeout=10).json()
    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        project = client.post(
            "/api/v1/projects",
            headers={"X-Admin-Token": args.admin_token},
            json={"name": f"worker-judge-{time.time_ns()}"},
        ).json()
        project_id = project["id"]
        headers = {"Authorization": f"Bearer {project['token']}"}
        provider = client.post(
            f"/api/v1/projects/{project_id}/model-providers",
            headers=headers,
            json={"name": "mock-judge", "purpose": "JUDGE"},
        ).json()
        provider_version_response = client.post(
            f"/api/v1/projects/{project_id}/model-providers/{provider['id']}/versions",
            headers=headers,
            json={
                "baseUrl": f"{provider_mock_url}/v1",
                "modelId": "mock-judge",
                "secretRef": "env://EVALHUB_MOCK_JUDGE_KEY",
                "allowedHosts": [urlparse(provider_mock_url).hostname],
                "capabilities": ["CHAT", "STRUCTURED_OUTPUT", "USAGE"],
                "extraParams": {"allow_private_networks": True},
            },
        )
        provider_version_response.raise_for_status()
        provider_version = provider_version_response.json()
        judge = client.post(
            f"/api/v1/projects/{project_id}/judge-configs",
            headers=headers,
            json={
                "name": "mock-rubric",
                "providerVersionId": provider_version["id"],
                "model": "mock-judge",
                "promptTemplate": (
                    "input={input}\nexpected={expected}\noutput={output}"
                ),
                "generationParams": {"temperature": 0, "max_tokens": 128},
                "responseSchema": {
                    "type": "object",
                    "required": ["score", "reason"],
                    "properties": {
                        "score": {"type": "number"},
                        "reason": {"type": "string"},
                    },
                },
            },
        )
        judge.raise_for_status()
        judge_payload = judge.json()
        judge_connection = client.post(
            f"/api/v1/projects/{project_id}/judge-configs/"
            f"{judge_payload['id']}/connection-tests",
            headers=headers,
        )
        judge_connection.raise_for_status()
        if judge_connection.json()["status"] != "PASSED":
            raise RuntimeError(f"judge provider connection failed: {judge_connection.text}")
        dataset = client.post(
            f"/api/v1/projects/{project_id}/datasets",
            headers=headers,
            json={"name": "judge-rag", "kind": "GOLDEN"},
        ).json()
        record = {
            "caseKey": "judge-case",
            "caseType": "RAG",
            "targetInput": {"query": "退款期限"},
            "evaluationContext": {
                "expected": {
                    "answer": "30 天",
                    "goldContexts": ["退款期限为 30 天"],
                }
            },
        }
        version = client.post(
            f"/api/v1/projects/{project_id}/datasets/{dataset['id']}/versions/import",
            headers=headers,
            files={
                "file": (
                    "judge.jsonl",
                    json.dumps(record, ensure_ascii=False),
                    "application/x-ndjson",
                )
            },
            data={"caseType": "RAG", "publish": "true"},
        )
        version.raise_for_status()
        target = client.post(
            f"/api/v1/projects/{project_id}/targets",
            headers=headers,
            json={"name": "judge-target", "targetType": "RAG"},
        ).json()
        target_version = client.post(
            f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
            headers=headers,
            json={
                "adapterName": "advanced-rag",
                "adapterConfig": {
                    "rag_mode": "GENERATION_ONLY",
                    "context_mode": "GOLD",
                    "context_source": "case_gold",
                    "allow_gold_context_injection": True,
                },
                "capabilities": ["TRACE"],
                "publish": True,
            },
        )
        target_version.raise_for_status()
        benchmark = client.post(
            f"/api/v1/projects/{project_id}/benchmarks",
            headers=headers,
            json={"name": "judge-benchmark", "benchmarkType": "RAG"},
        ).json()
        benchmark_version = client.post(
            f"/api/v1/projects/{project_id}/benchmarks/{benchmark['id']}/versions",
            headers=headers,
            json={
                "datasetVersionId": version.json()["id"],
                "evaluatorNames": ["rubric_judge"],
                "trialsPerCase": 1,
                "thresholdPolicy": {},
                "ragMode": "GENERATION_ONLY",
                "publish": True,
            },
        )
        benchmark_version.raise_for_status()
        run = client.post(
            f"/api/v1/projects/{project_id}/runs",
            headers={**headers, "Idempotency-Key": f"judge-{time.time_ns()}"},
            json={
                "name": "worker-judge-run",
                "benchmarkVersionId": benchmark_version.json()["id"],
                "targetVersionId": target_version.json()["id"],
                "judgeConfigVersionIds": [judge_payload["id"]],
                "ragMode": "GENERATION_ONLY",
                "maxConcurrency": 1,
                "timeoutSeconds": 30,
                "maxAttempts": 1,
                "evaluatorMaxAttempts": 2,
                "seed": 42,
            },
        )
        run.raise_for_status()
        run_id = run.json()["id"]
        progress = wait_for_run(client, project_id, headers, run_id)
        report = client.get(
            f"/api/v1/projects/{project_id}/runs/{run_id}/report",
            headers=headers,
        )
        report.raise_for_status()
        stats_after = httpx.get(f"{args.mock_url}/stats", timeout=10).json()
        stats_delta = {
            key: stats_after[key] - stats_before.get(key, 0)
            for key in stats_after
        }
        print(
            json.dumps(
                {
                    "projectId": project_id,
                    "runId": run_id,
                    "progress": progress,
                    "report": report.json(),
                    "mockStatsDelta": stats_delta,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
