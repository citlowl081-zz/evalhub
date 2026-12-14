from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from scripts import quality_gate
from scripts.architecture_check import check_core_imports
from scripts.handoff_check import evaluate_handoff, update_metadata
from scripts.harness_common import worktree_fingerprint
from scripts.security_check import scan_security


def test_quality_gate_detects_isolated_syntax_failure(tmp_path: Path) -> None:
    source = tmp_path / "src" / "broken.py"
    source.parent.mkdir(parents=True)
    source.write_text("def broken(:\n", encoding="utf-8")

    result = quality_gate._syntax_check(tmp_path)

    assert result.status == "FAIL"
    assert "broken.py" in result.detail


def test_handoff_check_detects_missing_sections(tmp_path: Path) -> None:
    (tmp_path / "HANDOFF.md").write_text(
        "# Handoff\n\n<!-- harness-meta\n"
        "git_head: PENDING\nworktree_fingerprint: PENDING\n"
        "db_head: PENDING\nlast_verified_at: PENDING\n-->\n",
        encoding="utf-8",
    )

    result = evaluate_handoff(tmp_path, check_freshness=False)

    assert result["status"] == "FAIL"
    assert any(
        finding["code"] == "HANDOFF_SECTION_MISSING"
        for finding in result["findings"]
    )


def test_handoff_metadata_includes_files_written_during_db_lookup(
    tmp_path: Path,
    monkeypatch,
) -> None:
    (tmp_path / "compose.yaml").write_text("name: fixture\n", encoding="utf-8")
    (tmp_path / "HANDOFF.md").write_text(
        "# Handoff\n\n<!-- harness-meta\n"
        "git_head: PENDING\nworktree_fingerprint: PENDING\n"
        "db_head: PENDING\nlast_verified_at: PENDING\n-->\n",
        encoding="utf-8",
    )

    def db_lookup_writes_a_file(root: Path) -> str:
        (root / "appeared.py").write_text("value = 1\n", encoding="utf-8")
        return "abc123"

    monkeypatch.setattr(
        "scripts.handoff_check.current_db_head",
        db_lookup_writes_a_file,
    )
    monkeypatch.setattr("scripts.handoff_check.git_head", lambda _root: "baseline")

    meta = update_metadata(tmp_path)

    assert meta["db_head"] == "abc123"
    assert meta["worktree_fingerprint"] == worktree_fingerprint(tmp_path)


def test_cursor_stop_refreshes_a_stale_fingerprint_without_another_turn() -> None:
    hook_path = Path(".cursor/hooks/stop.py").resolve()
    spec = importlib.util.spec_from_file_location("evalhub_cursor_stop_hook", hook_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.stop_action({"status": "PASS", "findings": []}) == "ok"
    assert module.stop_action(
        {"status": "FAIL", "findings": [{"code": "HANDOFF_WORKTREE_STALE"}]}
    ) == "refresh"
    assert module.stop_action(
        {
            "status": "FAIL",
            "findings": [
                {"code": "HANDOFF_WORKTREE_STALE"},
                {"code": "HANDOFF_SECTION_MISSING"},
            ],
        }
    ) == "followup"


def test_architecture_check_detects_core_dependency_violation(tmp_path: Path) -> None:
    source = tmp_path / "src" / "evalhub" / "domain" / "bad.py"
    source.parent.mkdir(parents=True)
    source.write_text("import fastapi\n", encoding="utf-8")

    findings = check_core_imports(tmp_path)

    assert findings
    assert findings[0]["code"] == "ARCH_CORE_FORBIDDEN_IMPORT"


def test_security_check_detects_isolated_secret(tmp_path: Path) -> None:
    fake_secret = "sk-" + "A" * 24
    (tmp_path / "config.py").write_text(
        f'API_TOKEN = "{fake_secret}"\n',
        encoding="utf-8",
    )

    result = scan_security(tmp_path)

    assert result["status"] == "FAIL"
    assert result["findings"][0]["code"] == "SEC_API_TOKEN"


def test_stop_hook_has_bounded_continuation(
    monkeypatch,
    tmp_path: Path,
    capsys,
) -> None:
    hook_path = Path(".codex/hooks/stop.py").resolve()
    spec = importlib.util.spec_from_file_location("evalhub_stop_hook", hook_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "STATE", tmp_path)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="{}", stderr="fail"),
    )

    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"turn_id": "turn-1", "stop_hook_active": False})),
    )
    module.main()
    first = json.loads(capsys.readouterr().out)
    assert first["decision"] == "block"

    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"turn_id": "turn-1", "stop_hook_active": True})),
    )
    module.main()
    second = json.loads(capsys.readouterr().out)
    assert second["continue"] is True
