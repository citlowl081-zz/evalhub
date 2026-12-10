from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from scripts.harness_common import finding, iter_files
except ModuleNotFoundError:
    from harness_common import finding, iter_files

MAX_SCAN_BYTES = 2_000_000
FORBIDDEN_FILE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".sqlite", ".sqlite3", ".db"}
SECRET_PATTERNS = [
    (
        "SEC_PRIVATE_KEY",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ),
    ("SEC_API_TOKEN", re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{20,}\b")),
    ("SEC_AWS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "SEC_CREDENTIAL_ASSIGNMENT",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|password|access[_-]?token)\b"
            r"\s*[:=]\s*['\"]([^'\"]{16,})['\"]"
        ),
    ),
]
PLACEHOLDER_MARKERS = {
    "REPLACE",
    "EXAMPLE",
    "DUMMY",
    "FAKE",
    "TEST",
    "DEV_",
    "PLAINTEXT",
    "<",
    "${",
    "YOUR_",
}


def _looks_placeholder(value: str) -> bool:
    upper = value.upper()
    return any(marker in upper for marker in PLACEHOLDER_MARKERS)


def scan_security(root: Path) -> dict:
    findings = []
    for path in iter_files(root):
        relative = str(path.relative_to(root))
        lower_name = path.name.lower()
        if lower_name == ".env.example":
            continue
        if lower_name == ".env" or lower_name.startswith(".env."):
            findings.append(
                finding(
                    "SEC_ENV_FILE",
                    "environment secret file must not be versioned",
                    path=relative,
                )
            )
            continue
        if path.suffix.lower() in FORBIDDEN_FILE_SUFFIXES:
            findings.append(
                finding(
                    "SEC_SENSITIVE_FILE",
                    "sensitive or local database file must not be versioned",
                    path=relative,
                )
            )
            continue
        try:
            if path.stat().st_size > MAX_SCAN_BYTES:
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line_number, line in enumerate(text.splitlines(), start=1):
            for code, pattern in SECRET_PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                captured = match.group(1) if match.lastindex else match.group(0)
                if _looks_placeholder(captured):
                    continue
                findings.append(
                    finding(
                        code,
                        "potential secret detected; value is intentionally redacted",
                        path=relative,
                        line=line_number,
                    )
                )
    return {
        "check": "security",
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
    payload = scan_security(Path(args.root).resolve())
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(0 if payload["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
