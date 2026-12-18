"""Local retrieval-only smoke evaluation. Never a production acceptance run."""

import argparse
import asyncio
import json
import re
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx

from evalhub.adapters.http import ConfigurableHTTPAdapter, EndpointPolicy
from evalhub.aggregators.default import DefaultAggregator
from evalhub.collectors.default import DefaultCollector
from evalhub.config import Settings
from evalhub.domain.models import (
    BenchmarkVersion,
    Capability,
    CaseType,
    DatasetVersion,
    EvaluationContext,
    EvaluationRun,
    EvidenceLocator,
    ExperimentSpec,
    RagEvaluationMode,
    RagExpected,
    RelevantEvidence,
    RunSpec,
    TargetInput,
    TargetVersion,
    TestCase,
    Trial,
    derive_seed,
)
from evalhub.evaluators.rag import (
    MRREvaluator,
    NDCGAtKEvaluator,
    PrecisionAtKEvaluator,
    RecallAtKEvaluator,
)
from evalhub.repositories.memory import InMemoryRepository
from evalhub.runner.engine import EvaluationRunner, RunnerConfig
from evalhub.secrets import EnvSecretResolver

BASE = "http://127.0.0.1:58120"
REF = "env://ELECTRIC_KB_EVAL_TOKEN"


def select_kb(catalog, requested):
    if requested:
        return requested if any(k["id"] == requested for k in catalog) else None
    matches = [k["id"] for k in catalog if "电气" in k["name"]]
    return matches[0] if len(matches) == 1 else None


def build_cases(kb_id, rows):
    cases, seen, chunks = [], set(), set()
    for row in rows:
        if not all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("documentId", "documentVersion", "chunkId", "quote", "documentName")
        ):
            continue
        match = re.search(
            r"(?:^|[。；\n])\s*([^，。；：:\n]{3,32}?)(?:为|是|：|:|应当|应)([^。；\n]{2,120})(?:[。；\n]|$)",
            row["quote"],
        )
        if not match:
            continue
        query = f"{match[1].strip()}的具体规定是什么？"
        chunk = (row["documentId"], row["documentVersion"], row["chunkId"])
        if query in seen or chunk in chunks:
            continue
        chunks.add(chunk)
        seen.add(query)
        locator = EvidenceLocator(
            document_id=row["documentId"],
            document_version=row["documentVersion"],
            chunk_id=row["chunkId"],
            quote=match[0].lstrip("。；").strip(),
        )
        key = str(
            uuid5(
                NAMESPACE_URL,
                f"{kb_id}:{locator.document_id}:{locator.document_version}:{locator.chunk_id}",
            )
        )
        cases.append(
            TestCase(
                id=key,
                case_key=key,
                case_type=CaseType.RAG,
                target_input=TargetInput(query=query),
                evaluation_context=EvaluationContext(
                    expected=RagExpected(
                        answer=locator.quote, evidence=[RelevantEvidence(locator=locator)]
                    )
                ),
                metadata={
                    "reviewStatus": "UNREVIEWED_CANDIDATE",
                    "kbId": kb_id,
                    "documentName": row["documentName"],
                    "positions": row.get("positions", []),
                },
            )
        )
        if len(cases) == 30:
            break
    return cases


async def run_probe(kb_id, cases, client, *, settings=None, top_k=5, include_excerpt=False):
    settings = settings or Settings()
    policy = EndpointPolicy(settings.allowed_target_hosts, settings.allow_private_targets)
    config = {
        "endpoint": BASE + "/retrieve",
        "request_mapping": {"query": "query"},
        "static_fields": {"kb_id": kb_id, "top_k": top_k},
        "secret_ref": REF,
        "response_mapping": {"retrieval": "data.items", "trace": "data.trace"},
        "top_k": top_k,
        "allow_private_networks": True,
        "allowed_hosts": ["127.0.0.1"],
    }
    if include_excerpt:
        config["static_fields"]["include_excerpt"] = True
    policy.validate(config["endpoint"], config)
    adapter = ConfigurableHTTPAdapter(
        policy=policy, secret_resolver=EnvSecretResolver(), client=client
    )
    return await run_diagnostic(cases, adapter, config, top_k=top_k)


async def run_diagnostic(cases, adapter, config, *, top_k):
    target = TargetVersion(
        version=1,
        adapter_name=adapter.name,
        adapter_config=config,
        capabilities={Capability.RETRIEVAL, Capability.TRACE},
    )
    dataset = DatasetVersion(version=1, cases=cases)
    evaluators = [
        RecallAtKEvaluator(top_k=top_k),
        PrecisionAtKEvaluator(top_k=top_k),
        MRREvaluator(top_k=top_k),
        NDCGAtKEvaluator(top_k=top_k),
    ]
    metrics = {item.version.id: item for item in evaluators}
    benchmark = BenchmarkVersion(
        version=1, dataset_version_id=dataset.id, evaluator_version_ids=list(metrics)
    )
    name = "电气知识库 · 独立检索 · 候选题诊断"
    spec = RunSpec(
        name=name,
        dataset_version_id=dataset.id,
        benchmark_version_id=benchmark.id,
        target_version_id=target.id,
        evaluator_version_ids=list(metrics),
        rag_mode=RagEvaluationMode.RETRIEVAL_ONLY,
        experiment=ExperimentSpec(name=name),
        max_concurrency=1,
        max_attempts=1,
    )
    repo = InMemoryRepository()
    repo.save_dataset(dataset)
    repo.save_benchmark(benchmark)
    repo.save_target(target)
    for evaluator in evaluators:
        repo.save_evaluator(evaluator)
    run = EvaluationRun(spec=spec)
    repo.create_run(
        run,
        [
            Trial(
                run_id=run.id,
                case_key=c.case_key,
                trial_index=0,
                seed=derive_seed(spec.seed, c.case_key, 0),
            )
            for c in cases
        ],
    )
    runner = EvaluationRunner(
        repository=repo,
        target_adapter=adapter,
        evaluators=metrics,
        collector=DefaultCollector(),
        aggregator=DefaultAggregator(),
        config=RunnerConfig(worker_id="electric-local", lease_seconds=60),
    )
    await runner.run(run.id)
    return repo.get_summary(run.id), repo.dump_state()


def prepare_export(path, kb_id):
    data = json.loads(path.read_text())
    if not kb_id or data.get("kbId") != kb_id or not isinstance(data.get("chunks"), list):
        raise ValueError("Expected approved chunks for the selected knowledge base")
    return build_cases(kb_id, data["chunks"])


def save_candidates(cases):
    if not cases:
        raise SystemExit("No usable evidence; no synthetic fallback")
    payload = [c.model_dump(mode="json") for c in cases]
    name = "candidates-" + str(uuid5(NAMESPACE_URL, json.dumps(payload, sort_keys=True)))
    path = Path(".evalhub/electric") / (name + ".json")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.exists():
        with path.open("x") as out:
            json.dump(payload, out, ensure_ascii=False, indent=2)
    elif json.loads(path.read_text()) != payload:
        raise SystemExit("Candidate file has local edits; not overwritten")
    print(len(cases), path)


def submit_replay(client, project, state):
    from evalhub.adapters.offline import RETRIEVAL_REPLAY, retrieval_replay
    from evalhub.domain.models import content_hash

    repo = InMemoryRepository.load_state(state)
    (run,) = repo.runs.values()
    dataset = repo.get_dataset(run.spec.dataset_version_id)
    target = repo.get_target(run.spec.target_version_id)
    if run.status != "COMPLETED" or target.adapter_config.get("endpoint") != BASE + "/retrieve":
        raise ValueError("Expected a completed electric retrieval capture")
    cases = {c.case_key: c for c in dataset.cases}
    observations = {}
    for trial in repo.list_trials(run.id):
        case = cases.pop(trial.case_key)
        execution = repo.get_execution(trial.execution_result_id)
        key = content_hash(case.target_input.model_dump(mode="json"))
        if (
            key in observations
            or execution.status != "SUCCEEDED"
            or execution.retrieval is None
            or not execution.trace
            or not execution.trace.spans
            or case.metadata.get("kbId") != target.adapter_config["static_fields"]["kb_id"]
        ):
            raise ValueError("Incomplete or ambiguous capture; collect again with Trace")
        observations[key] = dict(
            items=[i.model_dump(mode="json") for i in execution.retrieval.items],
            sourceTraceId=execution.trace.trace_id,
            spans=[s.model_dump(mode="json") for s in execution.trace.spans],
        )
    if cases:
        raise ValueError("Missing trials")
    config = dict(sourceRunId=run.id, observations=observations)
    retrieval_replay(config)
    root = f"/api/v1/projects/{project}/"

    def post(path, **kwargs):
        response = client.post(root + path, **kwargs)
        response.raise_for_status()
        return response.json()["id"]

    name = f"电气 · 候选未审 · 检索回放 Top 3 · {run.id[:8]} · {uuid4().hex[:8]}"
    target_id = post("targets", json=dict(name=name, targetType="RAG"))
    tv = post(
        f"targets/{target_id}/versions",
        json=dict(
            adapterName=RETRIEVAL_REPLAY, adapterConfig=config, capabilities=["RETRIEVAL", "TRACE"]
        ),
    )
    if not client.get(root + "target-versions/" + tv).raise_for_status().json()["workerExecutable"]:
        raise ValueError("Update local API and worker before submitting")
    ds = post("datasets", json=dict(name=name, kind="CUSTOM"))
    payload = json.dumps([c.model_dump(mode="json") for c in dataset.cases]).encode()
    dv = post(
        f"datasets/{ds}/versions/import",
        files={"file": ("cases.json", payload, "application/json")},
        data={"caseType": "RAG", "publish": "true"},
    )
    bm = post("benchmarks", json=dict(name=name, benchmarkType="RAG"))
    bv = post(
        f"benchmarks/{bm}/versions",
        json=dict(
            datasetVersionId=dv,
            evaluatorNames=["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"],
            trialsPerCase=1,
            ragMode="RETRIEVAL_ONLY",
        ),
    )
    return post(
        "runs",
        headers={"Idempotency-Key": "replay-" + bv},
        json=dict(
            name=name,
            benchmarkVersionId=bv,
            targetVersionId=tv,
            maxConcurrency=1,
            maxAttempts=1,
            ragMode="RETRIEVAL_ONLY",
        ),
    )


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["catalog", "prepare", "run", "replay"])
    parser.add_argument("--kb")
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--project", type=UUID)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.export:
        if args.action != "prepare" or not args.kb:
            parser.error("Use prepare --export FILE --kb ID")
        save_candidates(prepare_export(args.export, args.kb))
        return
    if args.action == "replay":
        if not args.project or not args.snapshot:
            parser.error("Specify --project and --snapshot")
        try:
            auth = EnvSecretResolver().resolve("env://EVALHUB_PROJECT_TOKEN")
        except KeyError:
            parser.error("Missing EVALHUB_PROJECT_TOKEN")
        with httpx.Client(
            base_url="http://127.0.0.1:58000",
            trust_env=False,
            timeout=30,
            headers={"Authorization": "Bearer " + auth},
        ) as api:
            run_id = submit_replay(api, args.project, json.loads(args.snapshot.read_text()))
            print(f"Submitted offline replay: http://127.0.0.1:5173/runs/{run_id}?tab=rag")
        return
    settings = Settings()
    if "127.0.0.1" not in settings.allowed_target_hosts or not settings.allow_private_targets:
        parser.error("Local target requires explicit host and private-target opt-in")
    try:
        token = EnvSecretResolver().resolve(REF)
    except KeyError:
        parser.error("Missing business login: ELECTRIC_KB_EVAL_TOKEN")
    async with httpx.AsyncClient(base_url=BASE, trust_env=False, timeout=25) as client:

        async def fetch(path):
            response = await client.get(path, headers={"Authorization": "Bearer " + token})
            if response.status_code != 200:
                parser.error(f"Probe HTTP {response.status_code}; no evaluation started")
            return response.json()["data"]

        catalog = await fetch("/catalog")
        if args.action == "catalog":
            print(json.dumps(catalog, ensure_ascii=False))
            return
        args.kb = select_kb(catalog, args.kb)
        if not args.kb:
            parser.error("Choose a visible knowledge base with --kb")
        folder = Path(".evalhub/electric")
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if args.action == "prepare":
            cases = build_cases(args.kb, await fetch("/candidates/" + args.kb))
            save_candidates(cases)
            return
        if not args.cases:
            parser.error("Specify the candidate file with --cases")
        cases = [TestCase.model_validate(row) for row in json.loads(args.cases.read_text())]
        if not 1 <= len(cases) <= 30 or any(c.metadata.get("kbId") != args.kb for c in cases):
            parser.error("Expected 1–30 cases from the selected knowledge base")
        summary, payload = await run_probe(args.kb, cases, client)
        name = summary.run_id
        print(
            "UNREVIEWED_CANDIDATE",
            {k: (v.value, v.valid_count) for k, v in summary.metrics.items()},
        )
        path = folder / (name + ".json")
        with path.open("x") as out:
            json.dump(payload, out, ensure_ascii=False, indent=2)
        print(len(cases), path)
        if args.action == "run" and (
            len(summary.metrics) != 4
            or any(v.valid_count != len(cases) for v in summary.metrics.values())
        ):
            raise SystemExit("Incomplete run: inspect saved execution errors")


if __name__ == "__main__":
    asyncio.run(main())
