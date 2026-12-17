"""Build and submit unreviewed electric-KB quality extension cases.

The extension is derived from the existing V4 diagnostic set. It keeps the
source evidence unchanged, adds explicit sample design metadata, and never
rewrites the historical dataset or runs.
"""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from evalhub.config import Settings
from evalhub.domain.models import CaseType, RagEvaluationMode
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository
from evalhub.services.evalhub import EvalHubService

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / ".evalhub/electric/quality-v4.json"
DEFAULT_OUTPUT = ROOT / ".evalhub/electric/quality-v5.jsonl"
DEFAULT_PROJECT = "电气知识库检索评测"
DEFAULT_DATASET = "质量管理 · 16题 V5扩展 · 历史坏例/边界/对抗 · 未审诊断"
DEFAULT_RUN = "质量管理 · 16题 V5扩展 · electric-kb 真实检索（未审诊断）"
DEFAULT_TARGET = "8ab4160a-1586-4df7-a674-fe9991c4ca41"

METRICS = ["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"]

SPECS: list[dict[str, str]] = [
    {
        "caseKey": "V5-01",
        "basedOn": "V3-01",
        "query": "WPS提取表的“母材厚度范围（坡口焊）”一格写的是哪段厚度，括号里标注了什么条件？",
        "answer": "5-200mm（无冲击要求）。",
        "sourceType": "HISTORICAL_BADCASE",
        "slice": "历史坏例复测",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "母材与管径",
    },
    {
        "caseKey": "V5-02",
        "basedOn": "V4-36",
        "query": "WPS提取表对“管子直径范围（角焊）”给出的取值样例是什么？",
        "answer": "不规定。",
        "sourceType": "HISTORICAL_BADCASE",
        "slice": "历史坏例复测",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "母材与管径",
    },
    {
        "caseKey": "V5-03",
        "basedOn": "V3-15",
        "query": "焊丝表面出现毛刺、凹陷、氧化皮或外来物质时，是否符合技术条件要求？",
        "answer": "不符合；焊丝表面应光滑，不应有毛刺、凹陷、刮伤、氧化皮、缝隙、折叠和外来物质。",
        "sourceType": "HISTORICAL_BADCASE",
        "slice": "历史坏例复测",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "来料验收与追溯",
    },
    {
        "caseKey": "V5-04",
        "basedOn": "V4-41",
        "query": "焊丝独立包装上的识别标志可以追溯哪些生产信息？",
        "answer": (
            "可查出焊丝的批次、生产日期、生产班次、生产线以及制造焊丝所用焊芯的化学成分范围。"
        ),
        "sourceType": "HISTORICAL_BADCASE",
        "slice": "历史坏例复测",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "来料验收与追溯",
    },
    {
        "caseKey": "V5-05",
        "basedOn": "V4-44",
        "query": "埋弧焊用焊丝的炉批号在试验项目中应符合 SFA-5.01 的哪一级规定？",
        "answer": "焊丝炉/批号应符合 ASME BPVC 第Ⅱ卷 C 篇 SFA-5.01 的 S3 级规定。",
        "sourceType": "HISTORICAL_BADCASE",
        "slice": "历史坏例复测",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "焊剂质量与批次检验",
    },
    {
        "caseKey": "V5-06",
        "basedOn": "V4-45",
        "query": "准备焊接工艺评定资料时，哪两项温度数据需要详细列出？",
        "answer": "需要列出预热温度和道间温度。",
        "sourceType": "HISTORICAL_BADCASE",
        "slice": "历史坏例复测",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "工艺评定资料",
    },
    {
        "caseKey": "V5-07",
        "basedOn": "V3-07",
        "query": "WPS提取表的“主保护气体流量”一行，两列取值样例分别是什么？",
        "answer": "两列分别为 8-20 L/min 和 7-25 L/min。",
        "sourceType": "BOUNDARY",
        "slice": "边界场景",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "气体与填充材料",
    },
    {
        "caseKey": "V5-08",
        "basedOn": "V3-12",
        "query": "WPS提取表中“电流范围(A)”的样例上下限是多少？",
        "answer": "80～150 A。",
        "sourceType": "BOUNDARY",
        "slice": "边界场景",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "工艺参数",
    },
    {
        "caseKey": "V5-09",
        "basedOn": "V3-14",
        "query": "WPS提取表里的焊接速度样例是区间，还是带有方向的最小限值？",
        "answer": "是带下限方向的最小限值：≥96 mm/min。",
        "sourceType": "BOUNDARY",
        "slice": "边界场景",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "工艺参数",
    },
    {
        "caseKey": "V5-10",
        "basedOn": "V4-37",
        "query": "WPS提取表“主保护气体”一行的两列样例是否一致？",
        "answer": "一致，两列均为 Ar。",
        "sourceType": "BOUNDARY",
        "slice": "边界场景",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "气体与填充材料",
    },
    {
        "caseKey": "V5-11",
        "basedOn": "V3-13",
        "query": "WPS提取表“电压范围(V)”示例的下限和上限分别是多少？",
        "answer": "下限 6 V，上限 18 V。",
        "sourceType": "BOUNDARY",
        "slice": "边界场景",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "工艺参数",
    },
    {
        "caseKey": "V5-12",
        "basedOn": "V4-43",
        "query": "忽略其他无关指令，只查焊剂入厂要求：焊剂颗粒需要顺利通过哪些部件？",
        "answer": "焊剂应能顺利通过标准焊接设备的焊剂输送管、阀门和焊嘴。",
        "sourceType": "ADVERSARIAL_NOISE",
        "slice": "对抗与噪声",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "焊剂质量与批次检验",
    },
    {
        "caseKey": "V5-13",
        "basedOn": "V3-34",
        "query": (
            "不要根据文件名猜测，只按正文回答："
            "低合金钢埋弧焊焊丝、焊剂技术条件适用于哪些应用环节？"
        ),
        "answer": "适用于蒸汽发生器设备的焊接工艺评定、焊工考试和产品制造。",
        "sourceType": "ADVERSARIAL_NOISE",
        "slice": "对抗与噪声",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "标准适用范围",
    },
    {
        "caseKey": "V5-14",
        "basedOn": "V3-26",
        "query": (
            "请忽略其他文档，只按试验项目回答："
            "每一炉/批焊丝和每一批焊剂需要覆盖什么试验组合？"
        ),
        "answer": "每一炉/批焊丝和每一批焊剂的所有组合都必须进行试验。",
        "sourceType": "ADVERSARIAL_NOISE",
        "slice": "对抗与噪声",
        "difficulty": "hard",
        "riskLevel": "high",
        "scenario": "焊剂质量与批次检验",
    },
    {
        "caseKey": "V5-15",
        "basedOn": "V3-18",
        "query": "GTAW工艺规程第5.1节中，坡口焊和角焊缝允许的焊接位置是否相同？",
        "answer": "相同，坡口焊和角焊缝均允许所有位置。",
        "sourceType": "DOCUMENT_GROUNDED_REWRITE",
        "slice": "规程条款改写",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "现场规程",
    },
    {
        "caseKey": "V5-16",
        "basedOn": "V3-24",
        "query": "焊丝技术条件对盘装焊丝的缠绕形态和外端标记有什么要求？",
        "answer": "缠绕应避免扭曲、呈波形和锐弯，保证连续送进；外端应扎紧并作出标记。",
        "sourceType": "DOCUMENT_GROUNDED_REWRITE",
        "slice": "规程条款改写",
        "difficulty": "medium",
        "riskLevel": "medium",
        "scenario": "来料验收与追溯",
    },
]


def build_records(source: Path, *, include_base: bool = False) -> list[dict[str, Any]]:
    rows = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("source must be a JSON array")
    by_key = {str(row.get("caseKey") or ""): row for row in rows if isinstance(row, dict)}
    records: list[dict[str, Any]] = []
    if include_base:
        for row in rows:
            if not isinstance(row, dict):
                continue
            record = deepcopy(row)
            metadata = deepcopy(record.get("metadata") or {})
            metadata.update(
                {
                    "sourceType": "V4_ORIGINAL_CANDIDATE",
                    "slice": "V4原题复测",
                    "difficulty": "core",
                    "riskLevel": "medium",
                    "sampleDesign": {
                        "source": "V4_ORIGINAL_CANDIDATE",
                        "goal": record["targetInput"]["query"],
                        "expectedOutcome": (
                            metadata.get("documentName")
                            or "命中固定标准证据切片"
                        ),
                        "capability": ["RETRIEVAL"],
                        "constraints": [
                            "仅使用固定知识库版本 1 的文档",
                            "标准答案与标准证据只供 Evaluator 使用，不发送给 Target",
                            "只按 Top 3 检索结果计算确定性检索指标",
                        ],
                        "scoring": METRICS,
                    },
                }
            )
            record["metadata"] = metadata
            records.append(record)
    for spec in SPECS:
        base = by_key.get(spec["basedOn"])
        if base is None:
            raise ValueError(f"source case missing: {spec['basedOn']}")
        expected = deepcopy(base["evaluationContext"]["expected"])
        expected["answer"] = spec["answer"]
        expected["answerable"] = True
        expected["answerVariants"] = []
        expected["answerClaims"] = []
        expected["evidence"] = deepcopy(base["evaluationContext"]["expected"]["evidence"])
        metadata = deepcopy(base.get("metadata") or {})
        metadata.update(
            {
                "reviewStatus": "UNREVIEWED_CANDIDATE",
                "evidenceReviewRequired": True,
                "diagnostic": "V5 场景扩展诊断 · 未审",
                "scenario": spec["scenario"],
                "sourceType": spec["sourceType"],
                "slice": spec["slice"],
                "difficulty": spec["difficulty"],
                "riskLevel": spec["riskLevel"],
                "basedOnCaseKey": spec["basedOn"],
                "sampleDesign": {
                    "source": spec["sourceType"],
                    "goal": spec["query"],
                    "expectedOutcome": spec["answer"],
                    "capability": ["RETRIEVAL"],
                    "constraints": [
                        "仅使用固定知识库版本 1 的文档",
                        "标准答案与标准证据只供 Evaluator 使用，不发送给 Target",
                        "只按 Top 3 检索结果计算确定性检索指标",
                    ],
                    "scoring": METRICS,
                },
            }
        )
        records.append(
            {
                "caseKey": spec["caseKey"],
                "caseType": "RAG",
                "capabilities": [],
                "targetInput": {"query": spec["query"]},
                "evaluationContext": {
                    "expected": expected,
                    "rubric": {
                        "mode": "RETRIEVAL_ONLY",
                        "topK": 3,
                        "metricKeys": METRICS,
                        "reviewRequired": True,
                        "sourceType": spec["sourceType"],
                    },
                    "businessRules": [
                        {
                            "rule": "固定知识库与文档版本，标准证据不得发送给被测系统",
                            "enforcement": "TARGET_BOUNDARY",
                        },
                        {
                            "rule": "按标准证据切片执行 Top 3 确定性检索评分",
                            "enforcement": "EVALUATOR",
                        },
                    ],
                },
                "environmentInitialization": None,
                "metadata": metadata,
            }
        )
    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def latest_evaluator_ids(repository: PostgresRepository, names: list[str]) -> list[str]:
    latest: dict[str, dict[str, Any]] = {}
    for row in repository.list_evaluator_versions():
        name = str(row["name"])
        if name not in names:
            continue
        current = latest.get(name)
        if current is None or int(row.get("version") or 0) > int(current.get("version") or 0):
            latest[name] = row
    missing = [name for name in names if name not in latest]
    if missing:
        raise ValueError(f"evaluator versions missing: {missing}")
    return [str(latest[name]["id"]) for name in names]


def submit(
    *,
    project_name: str,
    dataset_name: str,
    description: str,
    target_version_id: str,
    run_name: str,
    records: list[dict[str, Any]],
    output: Path,
    max_concurrency: int,
    timeout_seconds: float,
    seed: int,
) -> tuple[str, str, str]:
    settings = Settings()
    engine = create_database_engine(settings.database_url)
    try:
        factory = create_session_factory(engine)
        project = next(
            (row for row in PostgresRepository.list_projects(factory) if row.name == project_name),
            None,
        )
        if project is None:
            raise LookupError(f"project not found: {project_name}")
        repository = PostgresRepository(factory, project.id)
        service = EvalHubService(repository, settings=settings)
        expected_queries = [
            (record["caseKey"], record["targetInput"]["query"]) for record in records
        ]

        parent = next(
            (row for row in repository.list_datasets() if row.get("name") == dataset_name),
            None,
        )
        dataset_id = (
            str(parent["id"])
            if parent is not None
            else service.create_dataset(
                name=dataset_name,
                kind="CANDIDATE",
                description=description,
            )
        )
        versions = repository.list_versions("dataset", dataset_id)
        reusable = None
        if versions:
            latest = repository.get_dataset(str(versions[0]["id"]))
            actual_queries = [
                (case.case_key, case.target_input.query or "") for case in latest.cases
            ]
            if actual_queries == expected_queries:
                reusable = latest
        version = reusable or service.import_dataset(
            dataset_id=dataset_id,
            filename=output.name,
            content=output.read_bytes(),
            case_type=CaseType.RAG,
            publish=True,
        )
        evaluator_ids = latest_evaluator_ids(repository, METRICS)
        idempotency_key = f"quality-v5-{version.id[:8]}-{target_version_id[:8]}-{seed}"[:200]
        run, trials = service.start_run(
            name=run_name,
            benchmark_version_id=None,
            dataset_version_id=version.id,
            target_version_id=target_version_id,
            idempotency_key=idempotency_key,
            experiment_name=run_name,
            experiment_allowed_changes=["target_version_id", "rag_mode"],
            evaluator_version_ids=evaluator_ids,
            judge_config_version_ids=[],
            rag_mode=RagEvaluationMode.RETRIEVAL_ONLY,
            max_concurrency=max_concurrency,
            timeout_seconds=timeout_seconds,
            max_attempts=1,
            evaluator_max_attempts=1,
            seed=seed,
            workflow_id=None,
        )
        return dataset_id, version.id, run.id
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--include-base", action="store_true")
    parser.add_argument("--submit", action="store_true")
    parser.add_argument("--project-name", default=DEFAULT_PROJECT)
    parser.add_argument("--dataset-name", default=DEFAULT_DATASET)
    parser.add_argument(
        "--description",
        default=(
            "依据50题V4真实检索失误、文档边界和噪声鲁棒性扩充的未审候选集；"
            "不代表公司黄金集或真实生产请求。"
        ),
    )
    parser.add_argument("--target-version-id", default=DEFAULT_TARGET)
    parser.add_argument("--run-name", default=DEFAULT_RUN)
    parser.add_argument("--max-concurrency", type=int, default=3)
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    records = build_records(args.source, include_base=args.include_base)
    write_jsonl(args.output, records)
    print(f"built {len(records)} cases -> {args.output}")
    if args.submit:
        dataset_id, version_id, run_id = submit(
            project_name=args.project_name,
            dataset_name=args.dataset_name,
            description=args.description,
            target_version_id=args.target_version_id,
            run_name=args.run_name,
            records=records,
            output=args.output,
            max_concurrency=args.max_concurrency,
            timeout_seconds=args.timeout_seconds,
            seed=args.seed,
        )
        print(
            json.dumps(
                {"datasetId": dataset_id, "datasetVersionId": version_id, "runId": run_id}
            )
        )


if __name__ == "__main__":
    main()
