from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx


def wait_for_run(
    client: httpx.Client,
    project_id: str,
    headers: dict[str, str],
    run_id: str,
) -> dict:
    deadline = time.monotonic() + 180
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
    raise TimeoutError(f"run {run_id} did not finish: {last}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:58000")
    parser.add_argument("--admin-token", default="dev-admin-token")
    args = parser.parse_args()
    dataset_path = Path("data/rag_golden_candidate.jsonl")
    with httpx.Client(base_url=args.base_url, timeout=60) as client:
        project = client.post(
            "/api/v1/projects",
            headers={"X-Admin-Token": args.admin_token},
            json={"name": f"phase2-rag-e2e-{int(time.time())}"},
        )
        project.raise_for_status()
        project_data = project.json()
        project_id = project_data["id"]
        headers = {"Authorization": f"Bearer {project_data['token']}"}

        dataset = client.post(
            f"/api/v1/projects/{project_id}/datasets",
            headers=headers,
            json={"name": "rag-candidate-golden", "kind": "GOLDEN"},
        )
        dataset.raise_for_status()
        imported = client.post(
            f"/api/v1/projects/{project_id}/datasets/{dataset.json()['id']}/versions/import",
            headers=headers,
            files={
                "file": (
                    "rag_golden_candidate.jsonl",
                    dataset_path.read_bytes(),
                    "application/x-ndjson",
                )
            },
            data={"caseType": "RAG", "publish": "true"},
        )
        imported.raise_for_status()
        dataset_version = imported.json()

        target = client.post(
            f"/api/v1/projects/{project_id}/targets",
            headers=headers,
            json={"name": "advanced-rag-bm25", "targetType": "RAG"},
        ).json()
        target_version = client.post(
            f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
            headers=headers,
            json={
                "adapterName": "advanced-rag",
                "adapterConfig": {
                    "rag_mode": "RETRIEVAL_ONLY",
                    "retrieval_strategy": "bm25",
                    "top_k": 5,
                    "final_context_k": 3,
                },
                "capabilities": ["RETRIEVAL", "TRACE"],
                "publish": True,
            },
        )
        target_version.raise_for_status()

        benchmark = client.post(
            f"/api/v1/projects/{project_id}/benchmarks",
            headers=headers,
            json={"name": "advanced-rag-retrieval", "benchmarkType": "RAG"},
        ).json()
        benchmark_version = client.post(
            f"/api/v1/projects/{project_id}/benchmarks/{benchmark['id']}/versions",
            headers=headers,
            json={
                "datasetVersionId": dataset_version["id"],
                "evaluatorNames": [
                    "recall_at_k",
                    "precision_at_k",
                    "mrr",
                    "ndcg_at_k",
                ],
                "trialsPerCase": 1,
                "thresholdPolicy": {},
                "ragMode": "RETRIEVAL_ONLY",
                "publish": True,
            },
        )
        benchmark_version.raise_for_status()

        run = client.post(
            f"/api/v1/projects/{project_id}/runs",
            headers={**headers, "Idempotency-Key": f"phase2-{time.time_ns()}"},
            json={
                "name": "phase2-rag-bm25",
                "benchmarkVersionId": benchmark_version.json()["id"],
                "targetVersionId": target_version.json()["id"],
                "maxConcurrency": 4,
                "timeoutSeconds": 60,
                "maxAttempts": 2,
                "evaluatorMaxAttempts": 1,
                "ragMode": "RETRIEVAL_ONLY",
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
        attributions = client.get(
            f"/api/v1/projects/{project_id}/runs/{run_id}/attributions",
            headers=headers,
        )
        attributions.raise_for_status()
        print(
            json.dumps(
                {
                    "projectId": project_id,
                    "runId": run_id,
                    "caseCount": len(dataset_version["cases"]),
                    "progress": progress,
                    "report": report.json(),
                    "attributions": attributions.json(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
