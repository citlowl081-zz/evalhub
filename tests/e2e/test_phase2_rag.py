from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.e2e
def test_phase2_advanced_rag_bm25_end_to_end() -> None:
    base_url = os.getenv("EVALHUB_E2E_BASE_URL")
    if not base_url:
        pytest.skip("EVALHUB_E2E_BASE_URL is required")
    result = subprocess.run(
        [
            sys.executable,
            str(Path("scripts/e2e_phase2_rag.py")),
            "--base-url",
            base_url,
        ],
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert '"caseCount": 40' in result.stdout
    assert '"status": "COMPLETED"' in result.stdout
