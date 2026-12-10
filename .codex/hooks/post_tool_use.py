#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".codex" / "state"
RELEVANT_SUFFIXES = {".py", ".toml", ".yaml", ".yml", ".json", ".ini"}
RELEVANT_NAMES = {"Dockerfile", "compose.yaml"}


def changed_files() -> list[str]:
    result = subprocess.run(
        ["git", "status", "--short"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    files = []
    for line in result.stdout.splitlines():
        value = line[3:].strip()
        if " -> " in value:
            value = value.split(" -> ", 1)[1]
        if value:
            files.append(value)
    return files


def fingerprint(files: list[str]) -> str:
    result = subprocess.run(
        [
            "git",
            "diff",
            "--binary",
            "HEAD",
            "--",
            ".",
            ":(exclude)HANDOFF.md",
            ":(exclude).codex/state/**",
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=20,
        check=False,
    )
    digest = hashlib.sha256(result.stdout)
    for relative in sorted(files):
        digest.update(relative.encode())
    return digest.hexdigest()


def main() -> None:
    if os.getenv("EVALHUB_HOOK_CONTEXT") == "1":
        return
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        payload = {}
    del payload
    files = changed_files()
    relevant = [
        path
        for path in files
        if Path(path).name in RELEVANT_NAMES
        or Path(path).suffix in RELEVANT_SUFFIXES
        or path.startswith("migrations/")
    ]
    if not relevant:
        return
    STATE.mkdir(parents=True, exist_ok=True)
    state_path = STATE / "post_tool_fingerprint"
    current = fingerprint(files)
    if state_path.exists() and state_path.read_text(encoding="utf-8").strip() == current:
        return
    state_path.write_text(current, encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "quality_gate.py"),
            "--level",
            "quick",
            "--task-id",
            "hook-post-tool",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
        env={**os.environ, "EVALHUB_HOOK_CONTEXT": "1"},
    )
    if result.returncode == 0:
        return
    detail = (result.stdout or result.stderr)[-2500:]
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": "Quick quality gate failed after file changes.\n" + detail,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
