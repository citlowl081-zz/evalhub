from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import Any

CORE_DIRS = ("domain", "protocols", "runner")
FORBIDDEN_CORE_IMPORTS = {
    "celery",
    "deepeval",
    "fastapi",
    "ragas",
    "redis",
    "sqlalchemy",
}
REQUIRED_PATHS = {
    "AGENTS.md",
    "GOALS.md",
    "HANDOFF.md",
    "docs/engineering/LESSONS_LEARNED.md",
    "docs/engineering/KNOWN_ISSUES.md",
    "docs/adr/ADR-001-unified-platform-with-pluggable-engines.md",
    "src/evalhub/domain/models.py",
    "src/evalhub/protocols/core.py",
    "src/evalhub/runner/engine.py",
}


def _imports(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return set()
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    return imported


def check_core_imports(root: Path) -> list[dict[str, Any]]:
    findings = []
    src = root / "src" / "evalhub"
    for package in CORE_DIRS:
        package_dir = src / package
        if not package_dir.exists():
            continue
        for path in package_dir.rglob("*.py"):
            forbidden = sorted(_imports(path) & FORBIDDEN_CORE_IMPORTS)
            if forbidden:
                findings.append(
                    {
                        "code": "ARCH_CORE_FORBIDDEN_IMPORT",
                        "severity": "ERROR",
                        "path": str(path.relative_to(root)),
                        "message": f"core package imports forbidden dependencies: {forbidden}",
                    }
                )
    return findings


def check_target_boundary(root: Path) -> list[dict[str, Any]]:
    findings = []
    adapter_dir = root / "src" / "evalhub" / "adapters"
    if adapter_dir.exists():
        for path in adapter_dir.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if "evaluation_context" in text:
                findings.append(
                    {
                        "code": "ARCH_TARGET_CONTEXT_LEAK",
                        "severity": "ERROR",
                        "path": str(path.relative_to(root)),
                        "message": "Target adapter source references evaluation_context",
                    }
                )
    return findings


def check_required_paths(root: Path) -> list[dict[str, Any]]:
    return [
        {
            "code": "ARCH_REQUIRED_PATH_MISSING",
            "severity": "ERROR",
            "path": relative,
            "message": "required architecture/context file is missing",
        }
        for relative in sorted(REQUIRED_PATHS)
        if not (root / relative).exists()
    ]


def check_postgresql_boundary(root: Path) -> list[dict[str, Any]]:
    path = root / "src" / "evalhub" / "persistence" / "db.py"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    findings = []
    if "postgresql" not in text:
        findings.append(
            {
                "code": "ARCH_POSTGRES_BOUNDARY",
                "severity": "ERROR",
                "path": str(path.relative_to(root)),
                "message": "database factory does not enforce PostgreSQL-only persistence",
            }
        )
    if "sqlite" in text.lower():
        findings.append(
            {
                "code": "ARCH_SQLITE_PERSISTENCE",
                "severity": "ERROR",
                "path": str(path.relative_to(root)),
                "message": "SQLite must not replace PostgreSQL integration semantics",
            }
        )
    return findings


def check_evaluator_contract(root: Path) -> list[dict[str, Any]]:
    path = root / "src" / "evalhub" / "domain" / "models.py"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    if "required_fields" not in text:
        return [
            {
                "code": "ARCH_EVALUATOR_REQUIRED_FIELDS",
                "severity": "ERROR",
                "path": str(path.relative_to(root)),
                "message": "EvaluatorVersion must declare required_fields",
            }
        ]
    return []


def evaluate(root: Path) -> dict[str, Any]:
    findings = []
    findings.extend(check_core_imports(root))
    findings.extend(check_target_boundary(root))
    findings.extend(check_required_paths(root))
    findings.extend(check_postgresql_boundary(root))
    findings.extend(check_evaluator_contract(root))
    return {
        "check": "architecture",
        "root": str(root),
        "status": "PASS" if not findings else "FAIL",
        "findingCount": len(findings),
        "findings": findings,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    payload = evaluate(Path(args.root).resolve())
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(0 if payload["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
