from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.e2e
def test_worker_judge_provider_orchestration_with_test_double() -> None:
    base_url = os.getenv("EVALHUB_E2E_BASE_URL")
    mock_url = os.getenv("EVALHUB_MOCK_OPENAI_URL")
    provider_mock_url = os.getenv("EVALHUB_PROVIDER_MOCK_URL")
    if not base_url or not mock_url:
        pytest.skip("live API and mock OpenAI URL are required")
    result = subprocess.run(
        [
            sys.executable,
            str(Path("scripts/e2e_worker_judge.py")),
            "--base-url",
            base_url,
            "--mock-url",
            mock_url,
            *(
                ["--provider-mock-url", provider_mock_url]
                if provider_mock_url
                else []
            ),
        ],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert '"status": "COMPLETED"' in result.stdout
    assert '"rubric_judge"' in result.stdout
    assert '"chat": 2' in result.stdout
