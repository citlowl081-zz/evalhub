import pytest

from scripts.electric_kb import build_cases


def fixture():
    gold = dict(
        documentId="a",
        documentVersion="2",
        documentName="手册",
        chunkId="z",
        quote="维护周期为每月一次。",
    )
    copy = dict(gold, documentId="b", chunkId="a")
    noise = dict(gold, documentId="x", chunkId="x", quote="维护记录的其他规定。")
    return {"kbId": "kb", "chunks": [gold, copy, noise]}, build_cases("kb", [gold])


async def test_trace_distinguishes_copy_and_exact_source():
    from scripts.electric_trace import diagnose, render

    data, cases = fixture()
    cases[0].target_input.query = "维护周期<script>"
    result, state = await diagnose(data, cases)
    row = result["rows"][0]
    assert row["contentRank"] == 1 and row["sourceRank"] == 2
    assert row["metrics"]["mrr"] == 0.5
    assert row["hits"][0]["match"] == "同文待核"
    assert row["hits"][1]["match"] == "原始证据"
    assert row["hits"][2]["match"] == "未匹配原文"
    assert state["executions"] and row["traceId"]
    assert "<script>" not in render(result)
    assert "每月一次" not in str(next(iter(state["targets"].values())))


async def test_measured_empty_is_miss():
    from scripts.electric_trace import diagnose

    data, cases = fixture()
    cases[0].target_input.query = "zzqqxx"
    result, _ = await diagnose(data, cases)
    row = result["rows"][0]
    assert row["hits"] == [] and row["contentRank"] is None and row["metrics"]["recall_at_k"] == 0


@pytest.mark.parametrize("problem", ["version", "quote", "kb", "duplicate"])
async def test_unusable_gold_not_scored(problem):
    from scripts.electric_trace import diagnose

    data, cases = fixture()
    if problem == "version":
        data["chunks"][0]["documentVersion"] = "3"
    if problem == "quote":
        data["chunks"][0]["quote"] = "其他"
    if problem == "kb":
        data["kbId"] = "different"
    if problem == "duplicate":
        data["chunks"].append(data["chunks"][0])
    with pytest.raises(ValueError):
        await diagnose(data, cases)


@pytest.mark.ragas
async def test_ragas_precision_uses_actual_count(monkeypatch):
    monkeypatch.setenv("RAGAS_DO_NOT_TRACK", "true")
    pytest.importorskip("ragas")
    from scripts.electric_trace import diagnose

    data, cases = fixture()
    data["chunks"].pop()
    result, _ = await diagnose(data, cases, ragas=True)
    row = result["rows"][0]
    assert row["metrics"]["precision_at_k"] == pytest.approx(1 / 3)
    assert row["ragas"] == {"precision": 0.5, "recall": 1.0}


async def test_blank_reference_is_not_evidence():
    from scripts.electric_trace import diagnose

    data, cases = fixture()
    data["chunks"][0]["quote"] += " "
    cases[0].evaluation_context.expected.evidence[0].locator.quote = " "
    with pytest.raises(ValueError, match="Reference"):
        await diagnose(data, cases)


@pytest.mark.ragas
async def test_ragas_empty_retrieval(monkeypatch):
    monkeypatch.setenv("RAGAS_DO_NOT_TRACK", "true")
    pytest.importorskip("ragas")
    from scripts.electric_trace import diagnose, render

    data, cases = fixture()
    cases[0].target_input.query = "zzqqxx"
    result, _ = await diagnose(data, cases, ragas=True)
    assert result["rows"][0]["ragas"] == {"precision": None, "recall": 0.0}
    assert "不适用" in render(result)


@pytest.mark.parametrize("mode", ["ok", "denied", "missing", "empty", "bad_rank"])
async def test_live_comparison(mode, monkeypatch):
    import httpx

    from evalhub.config import Settings
    from scripts.electric_trace import diagnose, render

    data, cases = fixture()
    monkeypatch.setenv("ELECTRIC_KB_EVAL_TOKEN", "fixture")

    def reply(request):
        if mode == "denied":
            return httpx.Response(403)
        items = (
            []
            if mode == "empty"
            else [
                dict(
                    itemId="u:c",
                    documentId="u",
                    documentVersion="1",
                    chunkId="c",
                    rank=2 if mode == "bad_rank" else 1,
                )
            ]
        )
        payload = {"items": items}
        if mode != "missing":
            payload["trace"] = {
                "spans": [
                    dict(
                        name="ragflow.retrieval",
                        spanType="RETRIEVER",
                        startedAt="2026-12-15T00:00:00Z",
                        endedAt="2026-12-15T00:00:01Z",
                        attributes=dict(
                            requestedK=3,
                            returned=len(items),
                            rankedIds=[i["itemId"] for i in items],
                        ),
                    )
                ]
            }
        return httpx.Response(200, json={"data": payload})

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        task = diagnose(
            data,
            cases,
            client=client,
            settings=Settings(
                allowed_target_hosts=frozenset({"127.0.0.1"}), allow_private_targets=True
            ),
        )
        if mode not in ("ok", "empty"):
            with pytest.raises(ValueError):
                await task
            return
        result, _ = await task
    html = render(result)
    assert "RAGFlow · Top 3" in html and "本机基线" in html
    assert result["rows"][0]["metrics"]["recall_at_k"] == 0
    assert result["rows"][0]["baseline"]["recall_at_k"] == 1
    assert ("正文未采集" if mode == "ok" else "空检索") in html
