from __future__ import annotations

import os
import time

import httpx
import pytest


@pytest.mark.e2e
def test_agent_demo_bootstrap_golden_path() -> None:
    base_url = os.getenv("EVALHUB_E2E_BASE_URL")
    if not base_url:
        pytest.skip("EVALHUB_E2E_BASE_URL is required")

    with httpx.Client(base_url=base_url, timeout=30) as client:
        project = client.post(
            "/api/v1/projects",
            headers={"X-Admin-Token": os.getenv("EVALHUB_ADMIN_TOKEN", "dev-admin-token")},
            json={"name": f"agent-golden-path-{time.time_ns()}"},
        )
        project.raise_for_status()
        project_data = project.json()
        project_id = project_data["id"]
        headers = {"Authorization": f"Bearer {project_data['token']}"}

        bootstrap_response = client.post(
            f"/api/v1/projects/{project_id}/workspace/bootstrap",
            headers=headers,
            json={"kind": "agent_demo"},
        )
        bootstrap_response.raise_for_status()
        bootstrap = bootstrap_response.json()
        assert bootstrap["caseCount"] == 6
        assert bootstrap["trialsPerCase"] == 1
        assert bootstrap["executionClass"] == "DETERMINISTIC_TEST_DOUBLE"
        assert bootstrap["reviewStatus"] == "DEMO"

        run_response = client.post(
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
        run_response.raise_for_status()
        run = run_response.json()
        assert run["totalTrials"] == 6

        progress = wait_for_run(client, project_id, headers, run["id"])
        assert progress["status"] == "COMPLETED"
        assert progress["totalTrials"] == 6

        report = client.get(
            f"/api/v1/projects/{project_id}/runs/{run['id']}/agent-report",
            headers=headers,
        )
        report.raise_for_status()
        summary = report.json()
        assert summary["totalTrials"] == 6
        assert summary["taskSuccessCount"] == 3
        assert summary["taskFailureCount"] == 3
        assert summary["incompleteCount"] == 0
        assert len(summary["caseOutcomes"]) == 6

        traces = client.get(
            f"/api/v1/projects/{project_id}/traces",
            headers=headers,
            params={"page": 1, "pageSize": 100},
        )
        traces.raise_for_status()
        trace_page = traces.json()
        assert trace_page["pagination"]["total"] == 6
        failed_trace = next(
            item for item in trace_page["data"] if item["caseKey"] == "argument-error"
        )
        trace_detail = client.get(
            f"/api/v1/projects/{project_id}/traces/{failed_trace['id']}",
            headers=headers,
        )
        trace_detail.raise_for_status()
        assert trace_detail.json()["observations"]

        trials = client.get(
            f"/api/v1/projects/{project_id}/runs/{run['id']}/trials",
            headers=headers,
            params={"page": 1, "pageSize": 100},
        )
        trials.raise_for_status()
        failed_trial = next(
            item for item in trials.json()["data"] if item["caseKey"] == "argument-error"
        )
        agent_trace = client.get(
            f"/api/v1/projects/{project_id}/runs/{run['id']}"
            f"/execution-results/{failed_trial['executionResultId']}/agent-trace",
            headers=headers,
        )
        agent_trace.raise_for_status()
        trace_view = agent_trace.json()
        assert trace_view["trace"]["errors"]
        assert trace_view["environment"]["diff"]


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
