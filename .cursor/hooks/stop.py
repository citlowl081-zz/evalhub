#!/usr/bin/env python3
"""Lightweight stop check. It does not run the release gate.

Native Cursor triggering is only confirmed when Cursor itself executes this
script. Running it manually proves the script, not automatic hook delivery.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.handoff_check import evaluate_handoff  # noqa: E402


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    if payload.get("status") not in {None, "completed"}:
        print("{}")
        return
    if int(payload.get("loop_count") or 0) >= 1:
        print("{}")
        return
    result = evaluate_handoff(ROOT)
    if result.get("status") == "PASS":
        print("{}")
        return
    print(
        json.dumps(
            {
                "followup_message": (
                    "EvalHub HANDOFF metadata is stale or incomplete. "
                    "Update HANDOFF.md before delivery. Do not start Phase 5, "
                    "and do not treat this hook as a substitute for the manual quality gate."
                )
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
