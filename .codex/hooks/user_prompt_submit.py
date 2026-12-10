#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".codex" / "state"
OUT_OF_SCOPE = {
    "Agent-as-a-Judge",
    "DeepEval 全量",
    "Kubernetes",
    "OCR",
    "OIDC",
    "React 前端",
    "完整知识库管理",
    "多 Agent 编排",
}


def main() -> None:
    payload = json.load(sys.stdin)
    prompt = str(payload.get("prompt", ""))
    turn_id = str(payload.get("turn_id", "unknown"))
    STATE.mkdir(parents=True, exist_ok=True)
    record = {
        "turnId": turn_id,
        "promptSha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "promptChars": len(prompt),
    }
    with (STATE / "prompt_events.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    warnings = sorted(keyword for keyword in OUT_OF_SCOPE if keyword.lower() in prompt.lower())
    if warnings:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "UserPromptSubmit",
                        "additionalContext": (
                            "Potential scope warning. The current approved phase excludes: "
                            + ", ".join(warnings)
                            + ". Do not expand scope without explicit user approval."
                        ),
                    }
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
