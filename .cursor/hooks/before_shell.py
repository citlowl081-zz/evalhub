#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys

DENIED = (
    re.compile(r"(?:^|[;&|]\s*)git\s+reset\s+--hard\b"),
    re.compile(r"(?:^|[;&|]\s*)git\s+clean\b"),
    re.compile(r"(?:^|[;&|]\s*)git\s+push\b"),
    re.compile(r"(?:^|[;&|]\s*)rm\s+-rf\s+/"),
)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        print(json.dumps({"permission": "deny", "agent_message": "Hook input was not valid JSON."}))
        return
    command = str(payload.get("command") or "")
    if any(pattern.search(command) for pattern in DENIED):
        print(
            json.dumps(
                {
                    "permission": "deny",
                    "user_message": (
                        "这条命令会推送远程、清理工作区或强制回滚，已被项目 Hook 拦住。"
                    ),
                    "agent_message": (
                        "Denied by EvalHub Cursor hook. "
                        "Do not push, git clean, or git reset --hard."
                    ),
                },
                ensure_ascii=False,
            )
        )
        return
    print(json.dumps({"permission": "allow"}))


if __name__ == "__main__":
    main()
