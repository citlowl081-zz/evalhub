#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".codex" / "state"
MAX_CONTINUATIONS = 1


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    turn_id = str(payload.get("turn_id") or payload.get("session_id") or "unknown")
    STATE.mkdir(parents=True, exist_ok=True)
    attempts_path = STATE / "stop_attempts.json"
    try:
        attempts = json.loads(attempts_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        attempts = {}
    used = int(attempts.get(turn_id, 0))

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "quality_gate.py"),
            "--level",
            "task",
            "--task-id",
            f"hook-stop:{turn_id}",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
        env={**os.environ, "EVALHUB_HOOK_CONTEXT": "1"},
    )
    if result.returncode == 0:
        attempts.pop(turn_id, None)
        attempts_path.write_text(json.dumps(attempts, ensure_ascii=False), encoding="utf-8")
        return
    detail = (result.stdout or result.stderr)[-3000:]
    if used >= MAX_CONTINUATIONS or payload.get("stop_hook_active"):
        print(
            json.dumps(
                {
                    "continue": True,
                    "systemMessage": (
                        "EvalHub task gate is still not passing after the configured "
                        "continuation limit. Inspect .evalhub/quality-gate/task.json."
                    ),
                },
                ensure_ascii=False,
            )
        )
        return
    attempts[turn_id] = used + 1
    attempts_path.write_text(json.dumps(attempts, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": (
                    "EvalHub task gate failed. Fix the reported failures, refresh "
                    "HANDOFF.md, and rerun the gate.\n" + detail
                ),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
