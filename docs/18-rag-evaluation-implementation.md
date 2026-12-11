# 18 RAG 评测实现说明

> Phase：2  
> 状态：`IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`  
> 数据库 Head：`a9d2e4f6b801`  
> 最后更新：2026-12-10

## 1. 实现范围

Phase 2 在既有统一 Runner 和 PostgreSQL 账本上增加真实 RAG 评测能力，没有新建第二套执行器：

```text
FastAPI
  -> RunSpec / Outbox
  -> Redis / Celery
  -> EvaluationRunner
  -> TargetAdapter
  -> ExecutionResult / Trace
  -> Evaluator / JudgeProvider
  -> EvaluationResult / Score
  -> RunSummary / FailureAttribution
```

本阶段实现：

- 独立 Target、Judge、Embedding、Reranker 模型 Provider 与不可变版本。
- OpenAI-compatible Chat、Embedding、Rerank Gateway。
- Worker 侧真实 JudgeProvider 编排。
- Ragas 0.4.4 可选指标插件。
- `RETRIEVAL_ONLY`、`GENERATION_ONLY`、`END_TO_END` 三种 RAG 模式。
- 实际检索上下文、最终上下文和实际生成上下文持久化。
- BM25、向量检索、Hybrid RRF、可选 Reranker 的轻量 RAG Demo。
- 40 条候选黄金集、控制变量实验、确定性失败归因和报告扩展。

不在本阶段：

- 真实公司模型凭据验收。
- 正式知识库、文档管理、OCR 和生产向量数据库。
- DeepEval 全量集成、EvalScope/Inspect AI Benchmark 执行器。
- 正式 React 前端。

## 2. 核心契约

### 2.1 领域模型

Phase 2 新增或扩展：

| 模型 | 关键字段 | 说明 |
|---|---|---|
| `ModelProviderVersion` | purpose、base_url、model_id、secret_ref、capabilities、max_concurrency | 模型服务不可变版本 |
| `JudgeConfigVersion` | provider_version_id、prompt、schema、generation_params | 冻结裁判配置 |
| `BenchmarkVersion` | rag_mode | 声明 Benchmark 的 RAG 模式 |
| `EvaluatorVersion` | supported_modes、required_fields、required_capabilities | 声明指标适用范围和输入依赖 |
| `RunSpec` | rag_mode | 冻结本次运行模式 |
| `RagExpected` | gold_contexts、answerable、evidence、citations | 检索与生成标准答案 |
| `RetrievalObservation` | initial/fused/reranked/final/actual contexts | 记录检索各阶段和实际生成输入 |
| `EvaluationResult` | usage | 指标调用 Token 与延迟 |
| `RunSummary` | token、latency、P95 | 运行级成本与性能汇总 |
| `FailureAttribution` | category、metric_keys、evidence、uncertainty | 确定性失败归因 |

`DatasetVersion`、`BenchmarkVersion`、`TargetVersion`、`EvaluatorVersion`、`JudgeConfigVersion`、`ModelProviderVersion` 和 `RunSpec` 均保持冻结。重新评分只追加 `EvaluationBatch`，不修改旧结果。

### 2.2 RAG 模式

| 模式 | Target 输入 | Evaluator 输入 | 适用指标 |
|---|---|---|---|
| `RETRIEVAL_ONLY` | Query | 检索项与标准证据 | Recall、Precision、MRR、NDCG |
| `GENERATION_ONLY` | 显式控制变量上下文 | 答案、实际上下文、标准答案 | Faithfulness、Answer Correctness、Answer Relevancy、引用/拒答 |
| `END_TO_END` | Query 和生产 RAG 链路 | 检索、生成、Trace 与标准答案 | 检索 + 生成 + 引用 + 拒答 |

兼容性检查只有在 Run 明确设置 `ragMode` 时才校验 RAG 专用字段。Agent Run 不会被误套 RAG 字段规则。

### 2.3 上下文隔离

- `TargetAdapter` 仍只接收 `TargetInput` 和运行时依赖。
- 黄金答案、标准上下文和评分 Rubric 只进入 `EvaluationContext`。
- Ragas Context Precision/Recall 和 Faithfulness 只接受
  `retrieval.actualGenerationContexts`；缺失时返回 `DATA_MISSING`，不从最终检索列表兜底。
- 黄金上下文注入必须同时满足：
  - TargetVersion 显式声明 `allow_gold_context_injection=true`；
  - 指定 `context_mode` 和 `context_source=case_gold`；
  - 注入原因记录为 `explicit_target_control_variable`。
- Evaluator 使用实际生成上下文，而不是把标准上下文当作生产输入。

## 3. Model Provider Gateway

实现文件：

- `src/evalhub/models/gateway.py`
- `src/evalhub/adapters/http.py`
- `src/evalhub/judges/openai_compatible.py`
- `src/evalhub/worker/factory.py`

### 3.1 支持能力

| 用途 | Endpoint | 能力 |
|---|---|---|
| `TARGET` / `JUDGE` | `/chat/completions` | Chat、结构化 JSON |
| `EMBEDDING` | `/embeddings` | 向量生成 |
| `RERANKER` | `/rerank` | 候选重排 |

### 3.2 安全边界

- 凭据只能通过 `env://` 或 `secret://` SecretRef 解析。
- ProviderVersion 只保存 SecretRef，不保存明文密钥。
- 全局 `EVALHUB_ALLOWED_MODEL_HOSTS` 是不可扩张上界。
- 私网模型需要同时满足：
  - 环境允许 `EVALHUB_ALLOW_PRIVATE_TARGETS=true`；
  - ProviderVersion 的 `extraParams.allow_private_networks=true`。
- 响应有超时、字节上限、HTTP 错误和 Schema 校验。
- ProviderVersion 哈希对集合字段先排序，避免 Python Hash Seed 导致跨进程校验失败。
- ProviderVersion 的 `extraParams` 禁止明文密钥和 `model/messages/input` 等保留字段；
  `allow_private_networks`、`max_response_bytes` 只作为平台控制参数，不发送给模型服务。

### 3.3 版本冻结

`ModelProviderVersion.config_sha256` 覆盖除 `config_sha256` 和 `created_at` 外的全部配置。数据库读取时重新计算哈希；任何配置漂移都会拒绝加载。

## 4. Worker 执行与并发

统一 Worker 入口：

- `execute_trial_task`
- `rescore_execution_task`

执行 `EXECUTE_TRIAL` 或 `SCORE_EXISTING` 时，按以下顺序获取 PostgreSQL Advisory Slot：

```text
trial:{trial_id}:1
  -> run:{run_id}:max_concurrency
  -> judge-provider:{provider_id}:max_concurrency
```

Trial 槽位使同一 Trial 的重复 `EXECUTE_TRIAL`、lease recovery 产生的 `SCORE_EXISTING` 和重复消息串行化，避免并发创建两个 MAIN EvaluationBatch。

租约丢失时，Runner 不再次调用 `retry_claim`；Recovery Worker 负责把过期 Attempt 标记为 `LOST` 并发出补偿 Outbox。这样不会把可恢复状态放大成二次 `LeaseError`。

Worker 初始化在 Claim 前失败时，会将该 Trial 标记为 `PLATFORM_FAILED`，同时关闭活动
Attempt，避免 Recovery 对确定性配置错误无限重投。

MAIN EvaluationBatch 使用原子 get-or-create；崩溃恢复时按已有 EvaluationAttempt
继续递增 attempt_no，不重复占用唯一键。

## 5. Ragas 0.4.4 插件

可选依赖：

```toml
[dependency-groups]
ragas = ["openai>=1,<3", "ragas==0.4.4"]
```

实现文件：`src/evalhub/evaluators/ragas_adapter.py`

首批指标：

| metric_key | Ragas 指标 |
|---|---|
| `ragas_context_precision` | Context Precision |
| `ragas_context_recall` | Context Recall |
| `ragas_faithfulness` | Faithfulness |
| `ragas_answer_correctness` | Answer Correctness |
| `ragas_answer_relevancy` | Answer Relevancy |

错误语义：

- Ragas 返回 `NaN` 或非法值：`DATA_MISSING`，数值为空。
- Ragas 依赖缺失或配置不完整：`NOT_APPLICABLE`/明确错误，不转为 0。
- Ragas 抛异常：`EVALUATOR_ERROR` 或 `JUDGE_ERROR`，保留错误信息。
- 每个结果记录 Ragas 包版本和指标实现标识。

### 5.1 阈值

Benchmark 的 `metric_policy` 在 Runner 评分阶段应用。支持：

```json
{
  "ragas_faithfulness": 0.8,
  "latency": {"threshold": 3000, "higherIsBetter": false}
}
```

数值指标低于阈值时 Score 和 EvaluationResult 均为 `FAILED`；缺失阈值不再把 0 分自动视为 PASSED。

契约测试使用 modern fake `InstructorLLM`/embedding，不伪装真实模型调用。真实模型验收仍需要公司 OpenAI-compatible 服务。

## 6. RAG Demo

实现文件：`src/evalhub/demos/advanced_rag.py`

能力：

- BM25 词法检索。
- In-memory Embedding 向量检索。
- Hybrid RRF 融合。
- 可选 Reranker。
- 可选文本生成器。
- 无外部模型时使用显式确定性 Extractive Fallback。

输出包含：

- 初始、融合、重排和最终上下文；
- 实际生成上下文；
- 引用；
- 检索与生成延迟；
- Trace Span；
- 检索/生成失败状态。

Demo 的确定性结果不会标记为真实 LLM 指标。

## 7. 失败归因

实现文件：`src/evalhub/application/rag_attribution.py`

归因优先级：

1. 平台或 Target 执行错误。
2. 检索结果为空或召回不足。
3. 检索命中但顺序/上下文选择失败。
4. 实际生成上下文不足。
5. 生成答案错误或引用错误。
6. LLM Judge/Evaluator 错误。
7. 仅剩数据缺失或不适用。

归因只使用确定性字段和已保存评分，不生成伪因果结论。每条结果携带 `LOW/MEDIUM/HIGH` 不确定性。

## 8. API 扩展

新增或扩展端点：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/projects/{project_id}/model-providers` | 创建 Provider |
| POST | `/projects/{project_id}/model-providers/{provider_id}/versions` | 创建不可变版本 |
| GET | `/projects/{project_id}/model-providers/{provider_id}/versions` | 查询版本 |
| POST | `/projects/{project_id}/model-providers/versions/{version_id}/connection-tests` | 真实连接测试 |
| POST | `/projects/{project_id}/rag/compatibility-check` | RAG 模式/字段兼容性检查 |
| GET | `/projects/{project_id}/evaluators/ragas-metrics` | Ragas 指标与可用性 |
| GET | `/projects/{project_id}/runs/{run_id}/attributions` | 失败归因 |
| GET | `/projects/{project_id}/runs/{run_id}/report` | 增加失败分类与成本性能 |

## 9. 数据库变更

迁移：

- `migrations/versions/e2a4c6d8f901_phase2_model_and_rag_contracts.py`
- `migrations/versions/f7b9c1d2e304_repair_phase2_frozen_hashes.py`
- `migrations/versions/a9d2e4f6b801_finalize_result_uniqueness.py`

主要变更：

- 新表：`model_providers`、`model_provider_versions`。
- `judge_config_versions` 增加 `provider_version_id`。
- `benchmark_versions` 增加 `rag_mode`。
- `evaluator_versions` 增加 `supported_modes`。
- `run_specs` 增加 `rag_mode`。
- `evaluation_results` 增加 `usage_json`。

修复迁移会重算旧 JudgeConfig、ModelProviderVersion 和 RunSpecSnapshot 哈希，
回填 Run manifest/spec hash，统一历史 EvaluationAttempt 的 EvaluatorVersion ID，
并将 EvaluationResult 唯一约束改为 `NULLS NOT DISTINCT`。

迁移后 Head：`a9d2e4f6b801`。禁止清空现有 PostgreSQL 卷；生产迁移前必须备份并评审回滚方案。

## 10. 验证入口

```bash
uv run ruff check .
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
uv lock --check
uv build
```

Ragas 可选组：

```bash
uv sync --group ragas
uv run pytest -q -m ragas
```

真实模型：

```bash
EVALHUB_REAL_MODEL_BASE_URL=https://internal.example/v1 \
EVALHUB_REAL_JUDGE_MODEL=judge-v1 \
EVALHUB_REAL_MODEL_API_KEY='<secret>' \
uv run python scripts/verify_real_models.py
```

## 11. 当前状态与阻塞

状态为 `IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`：

- 真实 PostgreSQL、Redis、Celery、Outbox、Dispatcher 和 Recovery 已验证。
- Mock OpenAI-compatible Judge 已验证 Worker 注入、SecretRef、私有网络策略、结构化输出和评分持久化。
- Ragas 原生契约测试通过，但使用 fake model，不等同真实模型质量。
- 未提供公司 Chat、Embedding、Reranker 凭据，因此不得宣称真实模型验收完成。

