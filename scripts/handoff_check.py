from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.harness_common import (
        finding,
        git,
        git_head,
        run,
        utc_now,
        worktree_fingerprint,
    )
except ModuleNotFoundError:
    from harness_common import (  # type: ignore[no-redef]
        finding,
        git,
        git_head,
        run,
        utc_now,
        worktree_fingerprint,
    )

REQUIRED_SECTIONS = [
    "## 1. 项目目标",
    "## 2. 当前阶段",
    "## 3. 当前任务与验收标准",
    "## 4. 已完成任务",
    "## 5. 正在进行",
    "## 6. 下一步",
    "## 7. 重要架构约束",
    "## 8. 环境与服务状态",
    "## 9. 数据库迁移版本",
    "## 10. 启动命令",
    "## 11. 测试命令",
    "## 12. 最近验证结果",
    "## 13. 当前已知问题",
    "## 14. 阻塞项",
    "## 15. 最近 Git 基线",
    "## 16. 重要变更文件",
    "## 17. 下一会话恢复说明",
]
META_PATTERN = re.compile(r"<!-- harness-meta\n(?P<body>.*?)\n-->", re.DOTALL)


def parse_meta(text: str) -> dict[str, str]:
    match = META_PATTERN.search(text)
    if not match:
        return {}
    result = {}
    for line in match.group("body").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            result[key.strip()] = value.strip()
    return result


def render_meta(meta: dict[str, str]) -> str:
    keys = ["git_head", "worktree_fingerprint", "db_head", "last_verified_at"]
    body = "\n".join(f"{key}: {meta.get(key, 'PENDING')}" for key in keys)
    return f"<!-- harness-meta\n{body}\n-->"


def current_db_head(root: Path) -> str:
    if not (root / "compose.yaml").exists():
        return "unavailable"
    result = run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "evalhub",
            "-d",
            "evalhub",
            "-Atc",
            "select version_num from alembic_version",
        ],
        cwd=root,
        timeout=15,
    )
    value = result.stdout.strip()
    return value if result.returncode == 0 and value else "unavailable"


def evaluate_handoff(root: Path, *, check_freshness: bool = True) -> dict[str, Any]:
    path = root / "HANDOFF.md"
    findings = []
    if not path.exists():
        findings.append(finding("HANDOFF_MISSING", "HANDOFF.md is required"))
        return _payload(root, findings, {}, None, None)
    text = path.read_text(encoding="utf-8")
    for section in REQUIRED_SECTIONS:
        if section not in text:
            findings.append(
                finding(
                    "HANDOFF_SECTION_MISSING",
                    f"required section is missing: {section}",
                    path="HANDOFF.md",
                )
            )
    meta = parse_meta(text)
    for key in ("git_head", "worktree_fingerprint", "db_head", "last_verified_at"):
        if not meta.get(key) or meta[key] == "PENDING":
            findings.append(
                finding(
                    "HANDOFF_META_MISSING",
                    f"harness metadata is missing: {key}",
                    path="HANDOFF.md",
                )
            )

    current_head = git_head(root)
    expected_fingerprint = None
    if check_freshness and meta.get("git_head") not in {None, "", "PENDING"}:
        base = meta["git_head"]
        exists = git(root, "cat-file", "-e", f"{base}^{{commit}}")
        ancestor = git(root, "merge-base", "--is-ancestor", base, "HEAD")
        if exists.returncode != 0 or ancestor.returncode != 0:
            findings.append(
                finding(
                    "HANDOFF_GIT_BASE_INVALID",
                    "recorded Git baseline is not an ancestor of HEAD",
                    path="HANDOFF.md",
                )
            )
        else:
            expected_fingerprint = worktree_fingerprint(root, base=base)
            if meta.get("worktree_fingerprint") != expected_fingerprint:
                findings.append(
                    finding(
                        "HANDOFF_WORKTREE_STALE",
                        "HANDOFF metadata does not match the current worktree",
                        path="HANDOFF.md",
                    )
                )
    return _payload(root, findings, meta, current_head, expected_fingerprint)


def _payload(
    root: Path,
    findings: list[dict[str, Any]],
    meta: dict[str, str],
    current_head: str | None,
    expected_fingerprint: str | None,
) -> dict[str, Any]:
    return {
        "check": "handoff",
        "root": str(root),
        "status": "PASS" if not findings else "FAIL",
        "findingCount": len(findings),
        "findings": findings,
        "metadata": meta,
        "currentHead": current_head,
        "expectedFingerprint": expected_fingerprint,
    }


def update_metadata(root: Path) -> dict[str, Any]:
    path = root / "HANDOFF.md"
    text = path.read_text(encoding="utf-8")
    base = git_head(root) or "unavailable"
    db_head = current_db_head(root)
    meta = {
        "git_head": base,
        "worktree_fingerprint": worktree_fingerprint(root, base=base),
        "db_head": db_head,
        "last_verified_at": utc_now(),
    }
    block = render_meta(meta)
    if META_PATTERN.search(text):
        text = META_PATTERN.sub(block, text, count=1)
    else:
        text = f"# EvalHub Development Handoff\n\n{block}\n\n{text}"
    path.write_text(text, encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--update-meta", action="store_true")
    parser.add_argument("--no-freshness", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if args.update_meta:
        print(json.dumps(update_metadata(root), ensure_ascii=False, indent=2))
        return
    payload = evaluate_handoff(root, check_freshness=not args.no_freshness)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(0 if payload["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
