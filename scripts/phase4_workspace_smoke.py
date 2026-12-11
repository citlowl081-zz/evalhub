"""Drive a real local API through one RAG and one Agent run.

This script talks to a running EvalHub API. It does not print project tokens.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("EVALHUB_SMOKE_BASE_URL", "http://127.0.0.1:58010")
ADMIN = os.environ.get("EVALHUB_ADMIN_TOKEN", "dev-admin-token")


def request(
    method: str,
    path: str,
    *,
    body: object | None = None,
    headers: dict[str, str] | None = None,
):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method)
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()
        raise RuntimeError(f"{method} {path} -> {exc.code} {detail}") from exc


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def first_record(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8").splitlines()[0])


def import_one(token: str, project_id: str, name: str, case_type: str, record: dict) -> str:
    headers = auth(token)
    status, dataset = request(
        "POST",
        f"/api/v1/projects/{project_id}/datasets",
        body={"name": name, "kind": "CANDIDATE"},
        headers=headers,
    )
    del status
    boundary = "evalhubsmoke"
    payload = json.dumps(record).encode()
    content = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="one.jsonl"\r\n'
        f"Content-Type: application/x-ndjson\r\n\r\n"
    ).encode() + payload + (
        f"\r\n--{boundary}\r\n"
        f'Content-Disposition: form-data; name="caseType"\r\n\r\n{case_type}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="publish"\r\n\r\ntrue\r\n'
        f"--{boundary}--\r\n"
    ).encode()
    req = urllib.request.Request(
        BASE + f"/api/v1/projects/{project_id}/datasets/{dataset['id']}/versions/import",
        data=content,
        method="POST",
    )
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urllib.request.urlopen(req, timeout=60) as response:
        version = json.loads(response.read())
    return version["id"]


def create_target(token: str, project_id: str, name: str, target_type: str, adapter: str, capabilities: list[str]) -> str:
    _, target = request(
        "POST",
        f"/api/v1/projects/{project_id}/targets",
        body={"name": name, "targetType": target_type},
        headers=auth(token),
    )
    _, version = request(
        "POST",
        f"/api/v1/projects/{project_id}/targets/{target['id']}/versions",
        body={
            "adapterName": adapter,
            "adapterConfig": {},
            "capabilities": capabilities,
            "publish": True,
        },
        headers=auth(token),
    )
    return version["id"]


def create_benchmark(token: str, project_id: str, name: str, benchmark_type: str, dataset_version_id: str, evaluators: list[str], trials: int, rag_mode: str | None) -> str:
    _, benchmark = request(
        "POST",
        f"/api/v1/projects/{project_id}/benchmarks",
        body={"name": name, "benchmarkType": benchmark_type},
        headers=auth(token),
    )
    _, version = request(
        "POST",
        f"/api/v1/projects/{project_id}/benchmarks/{benchmark['id']}/versions",
        body={
            "datasetVersionId": dataset_version_id,
            "evaluatorNames": evaluators,
            "trialsPerCase": trials,
            "thresholdPolicy": {},
            "ragMode": rag_mode,
            "publish": True,
        },
        headers=auth(token),
    )
    return version["id"]


def create_run(token: str, project_id: str, name: str, benchmark_version_id: str, target_version_id: str, rag_mode: str | None) -> str:
    _, run = request(
        "POST",
        f"/api/v1/projects/{project_id}/runs",
        body={
            "name": name,
            "benchmarkVersionId": benchmark_version_id,
            "targetVersionId": target_version_id,
            "ragMode": rag_mode,
            "maxConcurrency": 2,
            "timeoutSeconds": 60,
            "maxAttempts": 1,
            "evaluatorMaxAttempts": 1,
            "seed": 11,
        },
        headers={**auth(token), "Idempotency-Key": f"smoke-{name}"},
    )
    return run["id"]


def wait_run(token: str, project_id: str, run_id: str) -> dict:
    deadline = time.time() + 90
    last = {}
    while time.time() < deadline:
        _, last = request("GET", f"/api/v1/projects/{project_id}/runs/{run_id}/progress", headers=auth(token))
        if last["status"] not in {"QUEUED", "RUNNING"}:
            return last
        time.sleep(2)
    return last


def main() -> None:
    _, project = request(
        "POST",
        "/api/v1/projects",
        body={"name": f"phase4-smoke-{int(time.time())}"},
        headers={"X-Admin-Token": ADMIN},
    )
    project_id = project["id"]
    token = project["token"]
    rag_record = first_record(ROOT / "data" / "rag_golden_candidate.jsonl")
    agent_record = first_record(ROOT / "data" / "agent_candidate.jsonl")
    rag_version = import_one(token, project_id, "smoke-rag", "RAG", rag_record)
    agent_version = import_one(token, project_id, "smoke-agent", "AGENT", agent_record)
    _, cases = request(
        "GET",
        f"/api/v1/projects/{project_id}/dataset-versions/{rag_version}/cases?page=1&pageSize=5",
        headers=auth(token),
    )
    if "evaluationContext" in json.dumps(cases):
        raise RuntimeError("ordinary case list leaked evaluation context")
    _, evaluation_view = request(
        "GET",
        f"/api/v1/projects/{project_id}/dataset-versions/{rag_version}/evaluation-view",
        headers=auth(token),
    )
    if "参考" not in json.dumps(evaluation_view, ensure_ascii=False) and "answer" not in json.dumps(evaluation_view):
        raise RuntimeError("evaluation view did not return reference material")
    rag_target = create_target(token, project_id, "smoke-rag-target", "RAG", "deterministic-bm25-rag", ["RETRIEVAL"])
    agent_target = create_target(token, project_id, "smoke-agent-target", "AGENT", "scripted-agent", ["TOOLS", "TRACE"])
    _, target_detail = request("GET", f"/api/v1/projects/{project_id}/target-versions/{rag_target}", headers=auth(token))
    if target_detail["executionClass"] != "DETERMINISTIC_TEST_DOUBLE":
        raise RuntimeError("deterministic adapter was not labeled as a test double")
    rag_benchmark = create_benchmark(
        token, project_id, "smoke-rag-benchmark", "RAG", rag_version,
        ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"], 1, "RETRIEVAL_ONLY",
    )
    agent_benchmark = create_benchmark(
        token, project_id, "smoke-agent-benchmark", "AGENT", agent_version,
        ["task_completion", "tool_selection", "environment_state"], 2, None,
    )
    rag_run = create_run(token, project_id, "smoke-rag-run", rag_benchmark, rag_target, "RETRIEVAL_ONLY")
    agent_run = create_run(token, project_id, "smoke-agent-run", agent_benchmark, agent_target, None)
    rag_progress = wait_run(token, project_id, rag_run)
    agent_progress = wait_run(token, project_id, agent_run)
    _, rag_report = request("GET", f"/api/v1/projects/{project_id}/runs/{rag_run}/report", headers=auth(token))
    _, agent_report = request("GET", f"/api/v1/projects/{project_id}/runs/{agent_run}/agent-report", headers=auth(token))
    _, trials = request("GET", f"/api/v1/projects/{project_id}/runs/{agent_run}/trials?page=1&pageSize=20", headers=auth(token))
    execution_id = next(item["executionResultId"] for item in trials["data"] if item.get("executionResultId"))
    _, trace = request(
        "GET",
        f"/api/v1/projects/{project_id}/runs/{agent_run}/execution-results/{execution_id}/agent-trace",
        headers=auth(token),
    )
    _, stability = request("GET", f"/api/v1/projects/{project_id}/runs/{agent_run}/agent-stability", headers=auth(token))
    summary = {
        "projectId": project_id,
        "ragRun": rag_run,
        "ragStatus": rag_progress.get("status"),
        "ragMetrics": sorted((rag_report.get("metrics") or {}).keys()),
        "agentRun": agent_run,
        "agentStatus": agent_progress.get("status"),
        "agentTaskSuccess": agent_report.get("endToEndTaskSuccessRate"),
        "traceRoots": len((trace.get("trace") or {}).get("roots") or []),
        "toolCalls": len(trace.get("toolCalls") or []),
        "passAtK": stability.get("passAtK"),
        "validTrials": stability.get("validTrials"),
        "executionClass": target_detail["executionClass"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
