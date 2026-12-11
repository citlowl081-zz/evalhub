#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(path: Path, limit: int = 100) -> str:
    if not path.exists():
        return f"MISSING: {path.relative_to(ROOT)}"
    return "\n".join(path.read_text(encoding="utf-8").splitlines()[:limit])


def main() -> None:
    with contextlib.suppress(json.JSONDecodeError, UnicodeDecodeError):
        json.load(sys.stdin)
    required = [ROOT / "AGENTS.md", ROOT / "GOALS.md", ROOT / "HANDOFF.md"]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.exists()]
    status = subprocess.run(
        ["git", "status", "--short", "--branch"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    ).stdout.strip()
    context = "\n\n".join(
        [
            "EvalHub development context:",
            _read(ROOT / "GOALS.md", 80),
            _read(ROOT / "HANDOFF.md", 120),
            f"Git status:\n{status or '(clean)'}",
            "Do not expand beyond the approved Phase 3 scope. Phase 4 frontend "
            "requires explicit human approval.",
        ]
    )
    payload = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": context,
        }
    }
    if missing:
        payload["systemMessage"] = f"Missing development context files: {missing}"
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
