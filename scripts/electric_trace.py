"""Read-only local retrieval baseline: python -m scripts.electric_trace --help."""

import argparse
import asyncio
import json
import math
import os
import re
from html import escape, unescape
from pathlib import Path
from statistics import mean

import httpx

from evalhub.adapters.python import PythonFunctionAdapter
from evalhub.demos.rag import DemoChunk, DeterministicBM25Retriever
from evalhub.domain.models import (
    ExecutionStatus,
    Span,
    TargetObservation,
    TestCase,
    Trace,
    content_hash,
    utc_now,
)
from evalhub.repositories.memory import InMemoryRepository
from scripts.electric_kb import run_diagnostic, run_probe


def identity(item):
    return item.document_id, item.document_version, item.chunk_id


def plain(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def local_target(corpus):
    index = DeterministicBM25Retriever(
        [DemoChunk(cid, doc, v, plain(row["quote"])) for (doc, v, cid), row in corpus.items()]
    )

    def search(target_input, runtime):
        start = utc_now()
        retrieval = index.retrieve(target_input.query, top_k=3)
        span = Span(
            span_type="RETRIEVER",
            name="local.bm25",
            started_at=start,
            ended_at=utc_now(),
            attributes={"topK": 3, "returned": len(retrieval.items), "corpusSize": len(corpus)},
        )
        return TargetObservation(
            status=ExecutionStatus.SUCCEEDED,
            retrieval=retrieval,
            trace=Trace(spans=[span]),
            trace_collected=True,
        )

    return PythonFunctionAdapter(search)


async def ragas_ids(items, gold):
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    from ragas import SingleTurnSample
    from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall

    sample = SingleTurnSample(
        retrieved_context_ids=[content_hash(identity(i)) for i in items],
        reference_context_ids=[content_hash(identity(gold))],
    )
    scores = {}
    for name, metric in [
        ("precision", IDBasedContextPrecision()),
        ("recall", IDBasedContextRecall()),
    ]:
        if not items and name == "precision":
            scores[name] = None
            continue
        value = await metric.single_turn_ascore(sample)
        if not math.isfinite(value):
            raise ValueError("Ragas returned a non-finite score")
        scores[name] = float(value)
    return scores


async def diagnose(data, cases, *, ragas=False, client=None, settings=None):
    corpus = {}
    for row in data["chunks"]:
        key = (row["documentId"], row["documentVersion"], row["chunkId"])
        if key in corpus or not all(
            isinstance(x, str) and x.strip() for x in (*key, row["quote"], row["documentName"])
        ):
            raise ValueError("Ambiguous or incomplete corpus")
        corpus[key] = row
    if (
        not 1 <= len(cases) <= 30
        or not data["kbId"]
        or len({c.case_key for c in cases}) != len(cases)
    ):
        raise ValueError("Empty dataset")
    for case in cases:
        if (
            case.metadata.get("kbId") != data["kbId"]
            or not case.target_input.query
            or case.case_type != "RAG"
        ):
            raise ValueError("Expected single-library RAG queries")
        (gold,) = case.evaluation_context.expected.evidence
        source = corpus.get(identity(gold.locator))
        if (
            not source
            or not (gold.locator.quote or "").strip()
            or gold.locator.quote not in source["quote"]
        ):
            raise ValueError("Reference missing or stale; no scores produced")
    config = {"strategy": "local.bm25", "top_k": 3, "corpusHash": content_hash(data)}
    live = client is not None
    baseline = {}
    if live:
        summary, state = await run_probe(
            data["kbId"], cases, client, settings=settings, top_k=3, include_excerpt=True
        )
        if any(v.valid_count != len(cases) for v in summary.metrics.values()):
            raise ValueError("RAGFlow 采集失败，请检查身份、代理版本和服务；未生成成绩")
        local, _ = await diagnose(data, cases)
        baseline = {r["caseKey"]: r["metrics"] for r in local["rows"]}
        config = dict(
            strategy="ragflow.retrieval",
            top_k=3,
            baselineConfig=config,
            baselineRunId=local["runId"],
        )
    else:
        summary, state = await run_diagnostic(cases, local_target(corpus), config, top_k=3)
    repo = InMemoryRepository.load_state(state)
    by_key = {c.case_key: c for c in cases}
    rows = []
    for trial in repo.list_trials(summary.run_id):
        case = by_key[trial.case_key]
        gold = case.evaluation_context.expected.evidence[0].locator
        ex = repo.get_execution(trial.execution_result_id)
        if ex.status != "SUCCEEDED" or not ex.retrieval or not ex.trace or not ex.trace.spans:
            raise ValueError("Missing retrieval or Trace; no report produced")
        if live:
            span = ex.trace.spans[0]
            items = ex.retrieval.items
            if (
                span.name != "ragflow.retrieval"
                or span.span_type != "RETRIEVER"
                or len(items) > 3
                or span.attributes.get("rankedIds") != [i.item_id for i in items]
                or span.attributes.get("requestedK") != 3
                or span.attributes.get("returned") != len(items)
                or len({identity(i) for i in items}) != len(items)
                or any(i.rank != j or not i.chunk_id for j, i in enumerate(items, 1))
            ):
                raise ValueError("Invalid retrieval trace")
        batch = repo.get_main_batch_for_trial(trial.id)
        metrics = {r.score.metric_key: r.score.value.numeric for r in repo.list_results(batch.id)}
        if len(metrics) != 4 or None in metrics.values():
            raise ValueError("Incomplete metric set")
        hits = []
        source_rank = content_rank = None
        for item in ex.retrieval.items:
            src = corpus.get(identity(item), {})
            exact = identity(item) == identity(gold)
            text = item.content if live else src["quote"]
            contains = bool(text and gold.quote in text)
            match = "原始来源" if exact else "其他来源"
            if not text:
                match += " · 正文未采集"
            elif contains:
                match = "原始证据" if exact else "同文待核"
            elif item.metadata.get("truncated"):
                match += " · 摘录截断，待核"
            elif not exact:
                match = "未匹配原文"
            else:
                match += " · 未匹配原文"
            if exact:
                source_rank = item.rank
            if contains and content_rank is None:
                content_rank = item.rank
            hits.append(
                dict(
                    rank=item.rank,
                    name=str(
                        item.metadata.get("documentName")
                        or src.get("documentName")
                        or item.document_id
                    ),
                    documentId=item.document_id,
                    chunk=item.chunk_id,
                    version=item.document_version,
                    score=item.score,
                    text=plain(text or ""),
                    match=match,
                )
            )
        scores = await ragas_ids(ex.retrieval.items, gold) if ragas else None
        rows.append(
            dict(
                query=case.target_input.query,
                caseKey=case.case_key,
                reference=plain(gold.quote),
                document=corpus[identity(gold)]["documentName"],
                chunk=gold.chunk_id,
                version=gold.document_version,
                traceId=ex.trace.trace_id,
                span=ex.trace.spans[0].model_dump(mode="json"),
                hits=hits,
                sourceRank=source_rank,
                contentRank=content_rank,
                metrics=metrics,
                baseline=baseline.get(case.case_key),
                ragas=scores,
            )
        )
    return dict(
        runId=summary.run_id,
        corpusSize=len(corpus),
        uniqueTexts=len({r["quote"] for r in corpus.values()}),
        rows=rows,
        config=config,
    ), state


def render(result):
    rows = result["rows"]
    live = result["config"]["strategy"] == "ragflow.retrieval"

    def avg(key):
        return f"{mean(r['metrics'][key] for r in rows):.3f}"

    def pos(n):
        return f"第 {n} 位" if n else "未命中"

    n = len(rows)
    first = sum(r["sourceRank"] == 1 for r in rows)
    first_content = sum(r["contentRank"] == 1 for r in rows)
    supported = sum(bool(r["contentRank"]) for r in rows)
    supported_sources = sum(bool(r["sourceRank"]) for r in rows)
    page = [
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy"
    content="default-src 'none';style-src 'unsafe-inline'">
    <title>电气知识库 · 检索诊断</title><style>
    body{margin:4vh auto;padding:0 4%;max-width:1040px;color:#173449;background:#f1f5f7;
    font:16px/1.65 system-ui;overflow-wrap:anywhere}small{color:#466579}
    h1{font-size:30px;margin:8px 0}article,details{background:white;padding:18px;margin:2px 0}
    article{background:#14384b;color:white}.cards{display:grid;gap:12px;
    grid-template-columns:repeat(auto-fit,minmax(128px,1fr))}b{display:block;font-size:26px}
    summary{cursor:pointer}em{font-style:normal;color:#076857;font-weight:600}.warn{color:#a64806}
    section{border-left:4px solid #9dbac7;padding:6px 14px;margin-top:12px;background:#f5f8f9}
    p{margin:8px 0}</style>
    <small>EvalHub　/　电气知识库　/　待业务审核</small><h1>检索结果能否找到原文？</h1>""",
        (
            f"<p>RAGFlow · Top 3 · {n} 道候选题 · 独立检索，未评测生成答案。"
            "本机基线仅检索本地摘录，检索范围不同，不能据此判断算法优劣。</p>"
            if live
            else f"<p>本机 BM25 · Top 3　|　{n} 道候选题 · {result['corpusSize']} 段摘录 · "
            f"{result['uniqueTexts']} 段不同文本。非线上 RAGFlow，未评测生成答案。</p>"
        ),
        '<article><div class="cards">',
    ]
    for label, key in [
        ("Recall@3", "recall_at_k"),
        ("Precision@3", "precision_at_k"),
        ("MRR@3", "mrr"),
        ("NDCG@3", "ndcg_at_k"),
    ]:
        comparison = f"本机基线 {mean(r['baseline'][key] for r in rows):.3f}" if live else ""
        page.append(f"<div>{label}<b>{avg(key)}</b>{comparison}</div>")
    page.append(
        f"</div><p>原始来源排第一：{first}/{n}　·　"
        + (
            f"前三命中来源：{supported_sources}/{n} · 摘录最多 500 字</p></article>"
            if live
            else f"首条含原文：{first_content}/{n} · 前三含原文：{supported}/{n}</p></article>"
        )
    )
    if rows[0]["ragas"] is not None:
        for key in ("precision", "recall"):
            valid = [r["ragas"][key] for r in rows if r["ragas"][key] is not None]
            value = f"{mean(valid):.3f}" if valid else "不适用"
            page.append(f"Ragas ID {key}：{value}（{len(valid)}/{n}）　")
    page.append(
        "<p>严格命中要求文档、版本和切片一致。Precision@3 固定除以 3；"
        "Ragas ID 精确率按实际返回的唯一来源数计算。同文只提示复核，不自动加分。"
        "BM25 同分按切片 ID 排序。未匹配原文不代表语义无关。</p>"
        "<h2>逐题 Trace · 原始证据排名靠后的在前</h2>"
    )
    for r in sorted(rows, key=lambda r: r["sourceRank"] or 99, reverse=True):
        cls = "warn" if r["sourceRank"] != 1 else ""
        content_pos = "未确认" if live and not r["contentRank"] else pos(r["contentRank"])
        page.append(f'''<details><summary><em class="{cls}">来源 {pos(r["sourceRank"])}
        · 原文 {content_pos}</em>　{escape(r["query"])}</summary>
        <p>候选证据：{escape(r["reference"])}</p><small>{escape(r["document"])}
        · v{escape(r["version"])} · {escape(r["chunk"])}</small>
        <p>Trace {escape(r["traceId"])} · {escape(r["span"]["name"])}
        → 返回 {len(r["hits"])} 条</p>''')
        if not r["hits"]:
            page.append("<p>空检索</p>")
        if live:
            page.append(f"<p>本机基线 MRR：{r['baseline']['mrr']:.3f}</p>")
        page.append(" · ".join(f"{key}: {v:.3f}" for key, v in r["metrics"].items()))
        for h in r["hits"]:
            score = "未采集" if h["score"] is None else f"{h['score']:.3f}"
            page.append(
                f"""<section><em>#{h["rank"]}　{escape(h["match"])}</em>　检索分 {score}
                {escape(h["name"])} · v{escape(h["version"])}<br><small>{escape(h["chunk"])}</small>
                <p>{escape(h["text"])}</p></section>"""
            )
        page.append("</details>")
    page.append(f"<small>Run {escape(result['runId'])} · 仅供内部诊断，不作验收依据</small></html>")
    return "".join(page)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--ragas", action="store_true")
    parser.add_argument("--review", type=Path)
    parser.add_argument("--review-hash")
    parser.add_argument("--live", action="store_true", help="授权后调用本机 RAGFlow 只读代理")
    args = parser.parse_args()
    from scripts.electric_review import assess, freeze

    review = None
    if args.review or args.review_hash:
        if not (args.live and args.review and args.review_hash):
            parser.error("审核评测要求 --live --review --review-hash")
        review = json.loads(args.review.read_text())
    cases = [TestCase.model_validate(c) for c in json.loads(args.cases.read_text())]
    data = json.loads(args.corpus.read_text())
    if args.live:
        if args.review and freeze(cases, review) != args.review_hash:
            parser.error("审核单指纹不一致")
        if not os.environ.get("ELECTRIC_KB_EVAL_TOKEN"):
            parser.error("缺少普通评测身份 ELECTRIC_KB_EVAL_TOKEN，未发起检索")
        async with httpx.AsyncClient(trust_env=False, timeout=25) as client:
            result, state = await diagnose(data, cases, ragas=args.ragas, client=client)
    else:
        result, state = await diagnose(data, cases, ragas=args.ragas)
    directory = Path(".evalhub/electric") / result["runId"]
    directory.mkdir(mode=0o700, parents=True)
    if review:
        assessment = assess(result, review)
        with (directory / "assessment.json").open("x") as f:
            json.dump(dict(review=review, assessment=assessment), f, ensure_ascii=False, indent=2)
    for name, text in [
        ("report.html", render(result)),
        ("trace.json", json.dumps(result, ensure_ascii=False, indent=2)),
        ("state.json", json.dumps(state, ensure_ascii=False)),
    ]:
        with (directory / name).open("x") as f:
            f.write(text)
    print(directory, len(cases))


if __name__ == "__main__":
    os.umask(0o077)
    asyncio.run(main())
