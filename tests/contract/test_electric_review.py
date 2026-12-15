import pytest

from scripts.electric_kb import build_cases


def test_review_freezes_evidence_and_policy():
    from scripts.electric_review import freeze, template

    cases = build_cases(
        "k",
        [
            dict(
                documentId="d",
                documentVersion="1",
                documentName="x",
                chunkId="a",
                quote="设备维护周期为每月一次。",
            )
        ],
    )
    review = template(cases)
    with pytest.raises(ValueError):
        freeze(cases, review)
    review.update(
        scope="维护",
        reviewer="业务组",
        approvalRef="TEST",
        indexVersion="v1",
        minimumCases=1,
        minimumHitRate=0.9,
        samplingPlan="独立抽样",
    )
    review["cases"][0].update(approved=True, category="维护")
    assert freeze(cases, review)
    cases[0].target_input.query = "新题"
    with pytest.raises(ValueError):
        freeze(cases, review)


def test_no_partial_grade():
    from scripts.electric_review import assess

    with pytest.raises(ValueError):
        assess({"config": {"strategy": "local.bm25"}}, {})


def test_offline_review_page():
    from scripts.electric_review import review_page

    cases = build_cases(
        "k",
        [
            dict(
                documentId="d",
                documentVersion="1",
                documentName="x",
                chunkId="a",
                quote="设备维护周期为每月一次。",
            )
        ],
    )
    cases[0].metadata["otherSources"] = [{"documentName": "副本</script><img>", "locator": {}}]
    html = review_page(cases)
    assert "副本" in html and "<img>" not in html
    assert "设备维护周期" in html and "导出审核单" in html


def test_assessment_counts_miss_and_blocks_missing_trial():
    from scripts.electric_review import assess

    review = dict(minimumHitRate=0.8, cases=[dict(key=k, category="维护") for k in ["a", "b"]])
    result = dict(
        config=dict(strategy="ragflow.retrieval"),
        runId="fixture",
        rows=[
            dict(
                caseKey=k,
                traceId=k,
                span=dict(name="ragflow.retrieval"),
                sourceRank=rank,
                metrics=dict(recall_at_k=int(rank is not None)),
            )
            for k, rank in [("a", 2), ("b", None)]
        ],
    )
    grade = assess(result, review)
    assert grade["hitRate"] == 0.5 and not grade["meetsThreshold"]
    assert grade["groups"]["维护"] == dict(hits=1, total=2)
    result["rows"].pop()
    with pytest.raises(ValueError):
        assess(result, review)
