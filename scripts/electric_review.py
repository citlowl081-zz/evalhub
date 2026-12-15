"""Prepare a business review or check its frozen scope. No network or database."""

import argparse
import json
import os
from pathlib import Path

from evalhub.domain.models import TestCase, content_hash


def template(cases):
    rows = []
    for case in cases:
        (evidence,) = case.evaluation_context.expected.evidence
        rows.append(
            dict(
                key=case.case_key,
                question=case.target_input.query,
                source=evidence.locator.model_dump(mode="json"),
                approved=False,
                category="",
            )
        )
    return dict(
        protocol="strict-source-hit@3/v1",
        scope="",
        samplingPlan="",
        reviewer="",
        approvalRef="",
        indexVersion="",
        minimumCases=None,
        minimumHitRate=None,
        datasetHash=content_hash([c.model_dump(mode="json") for c in cases]),
        cases=rows,
    )


def freeze(cases, review):
    expected = template(cases)
    if not isinstance(review, dict) or set(review) != set(expected):
        raise ValueError("审核单结构不匹配")
    missing = [
        k
        for k in ("scope", "samplingPlan", "reviewer", "approvalRef", "indexVersion")
        if not isinstance(review[k], str) or not review[k].strip()
    ]
    threshold = review["minimumHitRate"]
    minimum = review["minimumCases"]
    if type(threshold) not in (float, int) or not 0 < threshold <= 1:
        missing.append("minimumHitRate")
    if type(minimum) is not int or not 1 <= minimum <= len(cases):
        missing.append("minimumCases")
    if (
        not cases
        or review["datasetHash"] != expected["datasetHash"]
        or review["protocol"] != expected["protocol"]
        or not isinstance(review["cases"], list)
        or len(review["cases"]) != len(cases)
        or len({c.case_key for c in cases}) != len(cases)
        or len({(c.target_input.query or "").strip().casefold() for c in cases}) != len(cases)
    ):
        raise ValueError("题集重复、缺失或审核后发生变化")
    for row, original in zip(review["cases"], expected["cases"], strict=True):
        if not isinstance(row, dict) or dict(row, approved=False, category="") != original:
            raise ValueError("题目或证据已变化，请重新审核")
        if (
            row["approved"] is not True
            or not isinstance(row["category"], str)
            or not row["category"].strip()
        ):
            missing.append(row["key"])
    if missing:
        raise ValueError("审核未完成：" + ", ".join(missing))
    return content_hash(review)


def assess(result, review):
    if result["config"]["strategy"] != "ragflow.retrieval":
        raise ValueError("本机基线不能用于正式评测")
    rows = result["rows"]
    if not rows or [r["caseKey"] for r in rows] != [r["key"] for r in review["cases"]]:
        raise ValueError("实测题集不完整")
    groups = {}
    hits = 0
    for row, case in zip(rows, review["cases"], strict=True):
        if not row["traceId"] or row["span"]["name"] != "ragflow.retrieval":
            raise ValueError("缺少线上轨迹")
        hit = int(row["sourceRank"] in (1, 2, 3))
        if row["metrics"]["recall_at_k"] != hit:
            raise ValueError("来源排名与评分不一致")
        group = groups.setdefault(case["category"], dict(hits=0, total=0))
        group["total"] += 1
        group["hits"] += hit
        hits += hit
    return dict(
        status="PENDING_INDEPENDENT_REVIEW",
        runId=result["runId"],
        reviewHash=content_hash(review),
        hits=hits,
        total=len(rows),
        hitRate=hits / len(rows),
        meetsThreshold=hits / len(rows) >= review["minimumHitRate"],
        groups=groups,
    )


def review_page(cases):
    from scripts.electric_trace import plain

    evidence = []
    for case in cases:
        meta = case.metadata
        evidence.append(
            dict(
                name=meta.get("documentName", ""),
                quote=plain(case.evaluation_context.expected.evidence[0].locator.quote or ""),
                copies=[
                    dict(name=o.get("documentName", ""), source=o["locator"])
                    for o in meta.get("otherSources", [])
                ],
            )
        )
    data = json.dumps(dict(review=template(cases), evidence=evidence), ensure_ascii=False)
    return (
        Path(__file__)
        .with_name("electric_review.html")
        .read_text()
        .replace("__PAYLOAD__", data.replace("<", r"\u003c"))
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--page", action="store_true")
    args = parser.parse_args()
    cases = [TestCase.model_validate(c) for c in json.loads(args.cases.read_text())]
    if args.page:
        with args.review.open("x") as f:
            f.write(review_page(cases))
        print(args.review, len(cases))
    elif not args.review.exists():
        with args.review.open("x") as f:
            json.dump(template(cases), f, ensure_ascii=False, indent=2)
        print("待业务审核", len(cases))
    else:
        try:
            print(freeze(cases, json.loads(args.review.read_text())))
        except ValueError as exc:
            parser.error(str(exc))
