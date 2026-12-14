from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    ".evalhub",
    ".deepeval",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    "coverage",
    "htmlcov",
}


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def run(
    command: list[str],
    *,
    cwd: Path,
    timeout: int = 120,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        env={**os.environ, **(env or {})},
    )


def git(root: Path, *args: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return run(["git", *args], cwd=root, timeout=timeout)


def is_git_repo(root: Path) -> bool:
    return git(root, "rev-parse", "--show-toplevel").returncode == 0


def git_head(root: Path) -> str | None:
    result = git(root, "rev-parse", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def changed_files(root: Path) -> list[str]:
    if not is_git_repo(root):
        return []
    tracked = git(root, "diff", "--name-only", "HEAD")
    untracked = git(root, "ls-files", "--others", "--exclude-standard")
    if tracked.returncode != 0 or untracked.returncode != 0:
        return []
    return sorted(
        {
            item
            for item in (tracked.stdout + "\n" + untracked.stdout).splitlines()
            if item
        }
    )


def iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.is_file():
            files.append(path)
    return sorted(files)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def worktree_fingerprint(root: Path, *, base: str | None = None) -> str:
    digest = hashlib.sha256()
    if is_git_repo(root):
        base_ref = base or "HEAD"
        diff = git(
            root,
            "diff",
            "--binary",
            base_ref,
            "--",
            ".",
            ":(exclude)HANDOFF.md",
            ":(exclude).codex/state/**",
        )
        digest.update(diff.stdout.encode())
        untracked = git(root, "ls-files", "--others", "--exclude-standard")
        if untracked.returncode == 0:
            for relative in sorted(untracked.stdout.splitlines()):
                if relative in {"HANDOFF.md"} or relative.startswith(".codex/state/"):
                    continue
                path = root / relative
                if path.is_file():
                    digest.update(relative.encode())
                    digest.update(file_sha256(path).encode())
        return digest.hexdigest()

    for path in iter_files(root):
        if path.name == "HANDOFF.md":
            continue
        digest.update(str(path.relative_to(root)).encode())
        digest.update(file_sha256(path).encode())
    return digest.hexdigest()


def write_json_report(root: Path, name: str, payload: dict[str, Any]) -> Path:
    output_dir = root / ".evalhub" / "quality-gate"
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{name}.json"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return path


def finding(
    code: str,
    message: str,
    *,
    path: str | None = None,
    line: int | None = None,
    severity: str = "ERROR",
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "message": message,
        "path": path,
        "line": line,
    }
