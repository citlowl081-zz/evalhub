from __future__ import annotations

import os
import time

import httpx
import pytest

from scripts.e2e_phase1b import run_agent, run_rag


@pytest.mark.e2e
def test_live_api_postgres_redis_celery_rag_and_agent() -> None:
    base_url = os.getenv("EVALHUB_E2E_BASE_URL")
    if not base_url:
        pytest.skip("EVALHUB_E2E_BASE_URL is not configured")
    with httpx.Client(base_url=base_url, timeout=30) as client:
        project = client.post(
            "/api/v1/projects",
            headers={"X-Admin-Token": os.getenv("EVALHUB_ADMIN_TOKEN", "dev-admin-token")},
            json={"name": f"pytest-e2e-{time.time_ns()}"},
        )
        project.raise_for_status()
        data = project.json()
        headers = {"Authorization": f"Bearer {data['token']}"}
        rag = run_rag(client, data["id"], headers)
        agent = run_agent(client, data["id"], headers)

    assert rag["progress"]["status"] == "COMPLETED"
    assert rag["report"]["taskSuccessCount"] == 4
    assert agent["progress"]["status"] == "COMPLETED"
    assert agent["report"]["taskSuccessCount"] == 3
    assert agent["report"]["taskFailureCount"] == 3
    assert agent["batchCountAfterRescore"] > agent["batchCountBeforeRescore"]
