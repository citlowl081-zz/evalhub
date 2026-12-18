import json

import httpx
import pytest

from evalhub.config import Settings
from scripts.electric_kb import build_cases, run_probe


@pytest.fixture
def row():
    return dict(
        documentId="doc",
        documentName="操作手册",
        documentVersion="3",
        chunkId="c1",
        quote="设备维护周期为每年一次。",
        positions=[[2, 1, 2, 3, 4]],
    )


def test_candidates_preserve_evidence(row):
    cases = build_cases("kb", [row, row, dict(row, quote="")])
    assert len(cases) == 1
    case = cases[0]
    assert case.metadata["reviewStatus"] == "UNREVIEWED_CANDIDATE"
    assert case.metadata["positions"] == row["positions"]
    assert "每年一次" not in case.target_input.query
    assert case.evaluation_context.expected.evidence[0].locator.document_version == "3"
    assert build_cases("kb", [dict(row, documentVersion="")]) == []


@pytest.mark.parametrize(("version", "value"), [("3", 1), ("4", 0)])
async def test_probe_through_runner(row, version, value, monkeypatch):
    def reply(request):
        data = json.loads(request.content)
        assert set(data) == {"query", "kb_id", "top_k"} and data["kb_id"] == "kb"
        assert "每年一次" not in request.content.decode()
        return httpx.Response(
            200,
            json={
                "data": {
                    "items": [
                        dict(
                            itemId="doc:c1",
                            documentId="doc",
                            documentVersion=version,
                            chunkId="c1",
                            rank=1,
                        )
                    ]
                }
            },
        )

    monkeypatch.setenv("ELECTRIC_KB_EVAL_TOKEN", "fixture")
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        summary, state = await run_probe(
            "kb",
            build_cases("kb", [row]),
            client,
            settings=Settings(
                allowed_target_hosts=frozenset({"127.0.0.1"}), allow_private_targets=True
            ),
        )
    assert summary.metrics["recall_at_k"].value == value
    assert len(summary.metrics) == 4
    assert "fixture" not in json.dumps(state)


def test_auto_selects_one_visible_electrical_library_without_combining_scopes():
    from scripts.electric_kb import select_kb

    catalog = [{"id": "a", "name": "项目资料"}, {"id": "b", "name": "电气技术标准"}]
    assert select_kb(catalog, None) == "b"
    assert select_kb(catalog, "a") == "a"
    assert select_kb(catalog, "unknown") is None
    assert select_kb(catalog[:1], None) is None
    assert select_kb(catalog + [{"id": "c", "name": "电气技术标准二"}], None) is None


def test_unique_chunk_and_no_filename_hint(row):
    cases = build_cases("kb", [row, dict(row, quote="设备保养周期为三个月。")])
    assert len(cases) == 1
    assert row["documentName"] not in cases[0].target_input.query


@pytest.mark.parametrize("items", [None, [{"rank": 2}], ""])
def test_replay_rejects_invalid_capture(items):
    from evalhub.adapters.offline import retrieval_replay

    with pytest.raises(ValueError):
        retrieval_replay({"observations": {"a" * 64: {"items": items}}})


def test_prepare_from_authorized_export_without_login(row, tmp_path):
    from scripts.electric_kb import prepare_export

    path = tmp_path / "approved.json"
    path.write_text(json.dumps({"kbId": "kb", "chunks": [row]}))
    assert prepare_export(path, "kb")[0].metadata["kbId"] == "kb"
    with pytest.raises(ValueError):
        prepare_export(path, "different")
