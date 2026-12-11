#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _excerpt(path: Path, limit: int) -> str:
    if not path.exists():
        return f"MISSING {path.name}"
    return "\n".join(path.read_text(encoding="utf-8").splitlines()[:limit])


def main() -> None:
    sys.stdin.read()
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
            "EvalHub context. AGENTS.md and GOALS.md are the source of truth.",
            _excerpt(ROOT / "GOALS.md", 40),
            _excerpt(ROOT / "HANDOFF.md", 40),
            f"Git status:\n{status or '(clean)'}",
            "Do not rewrite the shared Runner. "
            "Do not treat mock or deterministic results as real-model validation.",
        ]
    )
    print(json.dumps({"additional_context": context[:4000]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
