from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from evalhub.adapters.offline import OfflineResultAdapter
from evalhub.aggregators.default import DefaultAggregator
from evalhub.application.comparison import compare_runs
from evalhub.collectors.default import DefaultCollector
from evalhub.demos.agent import build_agent_demo
from evalhub.demos.rag import build_rag_demo
from evalhub.domain.models import DatasetVersion
from evalhub.evaluators.agent import (
    CriticalRuleComplianceEvaluator,
    EnvironmentStateEvaluator,
    TaskCompletionEvaluator,
    ToolArgumentCorrectnessEvaluator,
    ToolSelectionEvaluator,
)
from evalhub.evaluators.common import ExactMatchEvaluator
from evalhub.evaluators.rag import (
    MRREvaluator,
    NDCGAtKEvaluator,
    PrecisionAtKEvaluator,
    RecallAtKEvaluator,
)
from evalhub.repositories.memory import InMemoryRepository
from evalhub.runner.engine import EvaluationRunner, RunnerConfig


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    if not hasattr(args, "handler"):
        parser.print_help()
        return
    asyncio.run(args.handler(args))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="evalhub", description="EvalHub Phase 1A CLI")
    subparsers = parser.add_subparsers(dest="command")

    run_rag = subparsers.add_parser("run-rag", help="run deterministic RAG demo")
    _state_argument(run_rag)
    run_rag.set_defaults(handler=_run_rag)

    run_agent = subparsers.add_parser("run-agent", help="run deterministic Agent demo")
    _state_argument(run_agent)
    run_agent.set_defaults(handler=_run_agent)

    list_runs = subparsers.add_parser("list-runs", help="list runs in state file")
    _state_argument(list_runs)
    list_runs.set_defaults(handler=_list_runs)

    show_run = subparsers.add_parser("show-run", help="show run and trial details")
    _state_argument(show_run)
    show_run.add_argument("--run-id", required=True)
    show_run.set_defaults(handler=_show_run)

    show_batch = subparsers.add_parser("show-batch", help="show a scoring batch")
    _state_argument(show_batch)
    show_batch.add_argument("--batch-id", required=True)
    show_batch.set_defaults(handler=_show_batch)

    compare = subparsers.add_parser("compare", help="check experiment comparability")
    _state_argument(compare)
    compare.add_argument("--left-run-id", required=True)
    compare.add_argument("--right-run-id", required=True)
    compare.set_defaults(handler=_compare)

    rescore = subparsers.add_parser("rescore", help="rescore an existing execution")
    _state_argument(rescore)
    rescore.add_argument("--run-id", required=True)
    rescore.add_argument("--execution-id", required=True)
    rescore.add_argument(
        "--evaluator",
        action="append",
        required=True,
        help="evaluator name; may be supplied multiple times",
    )
    rescore.set_defaults(handler=_rescore)

    import_dataset = subparsers.add_parser("import-dataset", help="import DatasetVersion JSON")
    _state_argument(import_dataset)
    import_dataset.add_argument("--file", required=True)
    import_dataset.set_defaults(handler=_import_dataset)
    return parser


def _state_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--state",
        default=".evalhub/state.json",
        help="JSON state file for the engine-first MVP",
    )


async def _run_rag(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    runner, run = build_rag_demo(repository)
    await runner.run(run.id)
    _save_repository(args.state, repository)
    _print_run(repository, run.id)


async def _run_agent(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    runner, run = build_agent_demo(repository)
    await runner.run(run.id)
    _save_repository(args.state, repository)
    _print_run(repository, run.id)


async def _list_runs(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    payload = [
        {
            "runId": run.id,
            "name": run.spec.name,
            "status": run.status.value,
            "createdAt": run.created_at.isoformat(),
        }
        for run in repository.runs.values()
    ]
    print(json.dumps(payload, ensure_ascii=False, indent=2))


async def _show_run(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    _print_run(repository, args.run_id)


async def _show_batch(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    batch = repository.get_batch(args.batch_id)
    print(
        json.dumps(
            {
                "batch": batch.model_dump(mode="json"),
                "attempts": [
                    attempt.model_dump(mode="json")
                    for attempt in repository.list_evaluation_attempts(batch.id)
                ],
                "results": [
                    result.model_dump(mode="json")
                    for result in repository.list_results(batch.id)
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


async def _compare(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    left = repository.get_run(args.left_run_id)
    right = repository.get_run(args.right_run_id)
    print(compare_runs(left.spec, right.spec).model_dump_json(indent=2))


async def _rescore(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    evaluators = {name: _known_evaluator(name) for name in args.evaluator}
    runner = EvaluationRunner(
        repository=repository,
        target_adapter=OfflineResultAdapter({}),
        evaluators={evaluator.version.id: evaluator for evaluator in evaluators.values()},
        collector=DefaultCollector(),
        aggregator=DefaultAggregator(),
        config=RunnerConfig(worker_id="rescore-worker"),
    )
    batch, results = await runner.rescore_execution(
        run_id=args.run_id,
        execution_result_id=args.execution_id,
        evaluator_version_ids=[evaluator.version.id for evaluator in evaluators.values()],
    )
    _save_repository(args.state, repository)
    print(
        json.dumps(
            {
                "batch": batch.model_dump(mode="json"),
                "results": [result.model_dump(mode="json") for result in results],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


async def _import_dataset(args: argparse.Namespace) -> None:
    repository = _load_repository(args.state)
    payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
    dataset = DatasetVersion.model_validate(payload)
    repository.save_dataset(dataset)
    _save_repository(args.state, repository)
    print(
        json.dumps(
            {
                "datasetId": dataset.id,
                "version": dataset.version,
                "caseCount": len(dataset.cases),
                "contentSha256": dataset.content_sha256,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _known_evaluator(name: str):
    registry = {
        "recall_at_k": lambda: RecallAtKEvaluator(top_k=3, threshold=0.5),
        "precision_at_k": lambda: PrecisionAtKEvaluator(top_k=3, threshold=0.2),
        "mrr": lambda: MRREvaluator(top_k=3, threshold=0.5),
        "ndcg_at_k": lambda: NDCGAtKEvaluator(top_k=3, threshold=0.5),
        "task_completion": TaskCompletionEvaluator,
        "environment_state": lambda: EnvironmentStateEvaluator(threshold=1.0),
        "tool_selection": lambda: ToolSelectionEvaluator(threshold=0.5),
        "tool_argument_correctness": lambda: ToolArgumentCorrectnessEvaluator(
            threshold=1.0
        ),
        "critical_rule_compliance": CriticalRuleComplianceEvaluator,
        "exact_match": ExactMatchEvaluator,
    }
    try:
        return registry[name]()
    except KeyError as exc:
        raise SystemExit(f"unknown evaluator {name!r}; choose from {sorted(registry)}") from exc


def _load_repository(path: str) -> InMemoryRepository:
    state_path = Path(path)
    if not state_path.exists():
        return InMemoryRepository()
    return InMemoryRepository.load_state(
        json.loads(state_path.read_text(encoding="utf-8"))
    )


def _save_repository(path: str, repository: InMemoryRepository) -> None:
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = state_path.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(repository.dump_state(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(state_path)


def _print_run(repository: InMemoryRepository, run_id: str) -> None:
    run = repository.get_run(run_id)
    summary = repository.get_summary(run_id)
    trials = repository.list_trials(run_id)
    payload: dict[str, Any] = {
        "run": run.model_dump(mode="json"),
        "summary": summary.model_dump(mode="json"),
        "trials": [
            {
                "trialId": trial.id,
                "caseKey": trial.case_key,
                "status": trial.status.value,
                "executionResultId": trial.execution_result_id,
                "evaluationBatchId": trial.evaluation_batch_id,
            }
            for trial in trials
        ],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
