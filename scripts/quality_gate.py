from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    from scripts.architecture_check import evaluate as evaluate_architecture
    from scripts.handoff_check import evaluate_handoff
    from scripts.harness_common import (
        changed_files,
        git_head,
        run,
        utc_now,
        worktree_fingerprint,
        write_json_report,
    )
    from scripts.security_check import scan_security
except ModuleNotFoundError:
    from architecture_check import evaluate as evaluate_architecture
    from handoff_check import evaluate_handoff
    from harness_common import (
        changed_files,
        git_head,
        run,
        utc_now,
        worktree_fingerprint,
        write_json_report,
    )
    from security_check import scan_security


@dataclass
class CheckResult:
    name: str
    status: str
    command: str | None
    durationSeconds: float
    detail: str


def _result(
    name: str,
    status: str,
    *,
    command: list[str] | None = None,
    started: float,
    detail: str = "",
) -> CheckResult:
    return CheckResult(
        name=name,
        status=status,
        command=" ".join(command) if command else None,
        durationSeconds=round(time.monotonic() - started, 3),
        detail=detail[-4000:],
    )


def _command_check(
    name: str,
    command: list[str],
    *,
    root: Path,
    timeout: int = 300,
    env: dict[str, str] | None = None,
) -> CheckResult:
    started = time.monotonic()
    try:
        result = run(command, cwd=root, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _result(
            name,
            "FAIL",
            command=command,
            started=started,
            detail=f"{type(exc).__name__}: {exc}",
        )
    output = "\n".join(item for item in [result.stdout, result.stderr] if item.strip())
    return _result(
        name,
        "PASS" if result.returncode == 0 else "FAIL",
        command=command,
        started=started,
        detail=output,
    )


def _real_model_check(root: Path) -> CheckResult:
    command = ["uv", "run", "python", "scripts/verify_real_models.py"]
    started = time.monotonic()
    try:
        result = run(command, cwd=root, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _result(
            "real_model_validation",
            "FAIL",
            command=command,
            started=started,
            detail=f"{type(exc).__name__}: {exc}",
        )
    status = (
        "PASS"
        if result.returncode == 0
        else "BLOCKED"
        if result.returncode == 2
        else "FAIL"
    )
    return _result(
        "real_model_validation",
        status,
        command=command,
        started=started,
        detail="\n".join(
            item for item in [result.stdout, result.stderr] if item.strip()
        ),
    )


def _syntax_check(root: Path) -> CheckResult:
    started = time.monotonic()
    targets = [
        path
        for path in ("src", "scripts", "tests", ".codex/hooks")
        if (root / path).exists()
    ]
    if not targets:
        return _result("python_syntax", "SKIP", started=started, detail="no Python paths")
    failures = []
    import py_compile

    for target in targets:
        for path in (root / target).rglob("*.py"):
            try:
                py_compile.compile(str(path), doraise=True)
            except py_compile.PyCompileError as exc:
                failures.append(str(exc))
    return _result(
        "python_syntax",
        "PASS" if not failures else "FAIL",
        started=started,
        detail="\n".join(failures),
    )


def _service_healthy() -> bool:
    try:
        with urllib.request.urlopen(
            "http://127.0.0.1:58000/api/v1/health", timeout=3
        ) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _dedupe(checks: list[CheckResult]) -> list[CheckResult]:
    result: dict[str, CheckResult] = {}
    for check in checks:
        result[check.name] = check
    return list(result.values())


def run_quality_gate(
    *,
    root: Path,
    level: str,
    task_id: str,
    include_tests: bool = True,
) -> dict[str, Any]:
    checks: list[CheckResult] = [_syntax_check(root), _command_check(
        "ruff",
        ["uv", "run", "ruff", "check", "."],
        root=root,
        timeout=120,
    )]

    started = time.monotonic()
    security = scan_security(root)
    checks.append(
        _result(
            "security_scan",
            security["status"],
            started=started,
            detail=json.dumps(security["findings"], ensure_ascii=False),
        )
    )
    started = time.monotonic()
    architecture = evaluate_architecture(root)
    checks.append(
        _result(
            "architecture",
            architecture["status"],
            started=started,
            detail=json.dumps(architecture["findings"], ensure_ascii=False),
        )
    )

    if include_tests:
        if level == "quick":
            checks.append(
                _command_check(
                    "unit_tests",
                    [
                        "uv",
                        "run",
                        "pytest",
                        "-q",
                        "-m",
                        "not postgres and not e2e",
                        "tests/unit",
                    ],
                    root=root,
                    timeout=180,
                )
            )
        elif level == "task":
            checks.append(
                _command_check(
                    "task_tests",
                    [
                        "uv",
                        "run",
                        "pytest",
                        "-q",
                        "-m",
                        "not postgres and not e2e",
                    ],
                    root=root,
                    timeout=300,
                )
            )

    if level in {"task", "phase", "release"}:
        started = time.monotonic()
        if include_tests:
            for script in ("typecheck", "lint", "test", "build"):
                checks.append(_command_check(
                    f"frontend_{script}", ["npm", "--prefix", "frontend", "run", script], root=root
                ))
        started = time.monotonic()
        handoff = evaluate_handoff(root)
        checks.append(
            _result(
                "handoff",
                handoff["status"],
                started=started,
                detail=json.dumps(handoff["findings"], ensure_ascii=False),
            )
        )

    if level in {"phase", "release"}:
        if include_tests:
            checks.append(
                _command_check(
                    "full_non_e2e_tests",
                    ["uv", "run", "pytest", "-q", "-m", "not e2e"],
                    root=root,
                    timeout=600,
                )
            )
        checks.append(
            _command_check(
                "alembic_current",
                ["uv", "run", "alembic", "current"],
                root=root,
                timeout=60,
            )
        )
        checks.append(
            _command_check(
                "uv_lock",
                ["uv", "lock", "--check"],
                root=root,
                timeout=120,
            )
        )
        checks.append(
            _command_check(
                "uv_build",
                ["uv", "build"],
                root=root,
                timeout=300,
            )
        )
        checks.append(
            _command_check(
                "compose_config",
                ["docker", "compose", "config", "--quiet"],
                root=root,
                timeout=60,
            )
        )
        checks.append(
            _command_check(
                "compose_services",
                ["docker", "compose", "ps"],
                root=root,
                timeout=60,
            )
        )
        if include_tests:
            checks.append(
                _command_check(
                    "ragas_contract",
                    [
                        "uv",
                        "run",
                        "pytest",
                        "-q",
                        "-m",
                        "ragas",
                        "tests/unit/test_ragas_native.py",
                    ],
                    root=root,
                    timeout=180,
                )
            )
            if _service_healthy():
                checks.append(
                    _command_check(
                        "e2e",
                        [
                            "uv",
                            "run",
                            "pytest",
                            "-q",
                            "-m",
                            "e2e",
                            "tests/e2e",
                            "-m",
                            "e2e",
                        ],
                        root=root,
                        timeout=300,
                        env={"EVALHUB_E2E_BASE_URL": "http://127.0.0.1:58000"},
                    )
                )
            else:
                checks.append(
                    CheckResult(
                        name="e2e",
                        status="BLOCKED",
                        command=None,
                        durationSeconds=0.0,
                        detail="live EvalHub API is unavailable on port 58000",
                    )
                )

    if level == "release":
        checks.append(_real_model_check(root))
        checks.append(
            _command_check(
                "release_image_build",
                ["docker", "build", "-t", "evalhub-release-gate", "."],
                root=root,
                timeout=1200,
            )
        )

    checks = _dedupe(checks)
    counts = {key: 0 for key in ("PASS", "FAIL", "SKIP", "BLOCKED")}
    for check in checks:
        counts[check.status] = counts.get(check.status, 0) + 1
    if counts["FAIL"]:
        conclusion = "FAIL"
    elif counts["BLOCKED"]:
        conclusion = "BLOCKED"
    else:
        conclusion = "PASS"
    return {
        "gateType": level,
        "checkedAt": utc_now(),
        "taskId": task_id,
        "gitHead": git_head(root),
        "worktreeFingerprint": worktree_fingerprint(root),
        "changedFiles": changed_files(root),
        "status": conclusion,
        "counts": counts,
        "checks": [asdict(check) for check in checks],
        "blockedItems": [
            check.name for check in checks if check.status == "BLOCKED"
        ],
        "failedItems": [check.name for check in checks if check.status == "FAIL"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--level",
        choices=["quick", "task", "phase", "release"],
        default="task",
    )
    parser.add_argument("--root", default=".")
    parser.add_argument("--task-id", default=os.getenv("EVALHUB_TASK_ID", "local"))
    parser.add_argument("--no-tests", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    payload = run_quality_gate(
        root=root,
        level=args.level,
        task_id=args.task_id,
        include_tests=not args.no_tests,
    )
    write_json_report(root, "latest", payload)
    write_json_report(root, args.level, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(0 if payload["status"] == "PASS" else 2 if payload["status"] == "BLOCKED" else 1)


if __name__ == "__main__":
    main()
