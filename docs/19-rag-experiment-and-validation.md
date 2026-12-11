# 19 RAG 实验与验证记录

> Phase：2  
> 日期：2026-12-10  
> 状态：`IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`

## 1. 验证边界

本文件严格区分四类证据：

| 类型 | 本次状态 | 可以证明 | 不能证明 |
|---|---|---|---|
| 单元/契约测试 | 已执行 | 确定性逻辑、错误语义、字段契约 | 真实服务可用性 |
| PostgreSQL 集成测试 | 已执行 | 事务、租约、并发、迁移、持久化 | Redis/Celery 全链路 |
| 真实 PostgreSQL + Redis + Celery E2E | 已执行 | API、Outbox、调度、Runner、评分账本 | 公司模型质量 |
| 真实公司模型 | `BLOCKED` | 无 | 不能宣称完成 |

Mock OpenAI 服务和 Ragas fake model 只属于测试替身。

## 2. 候选黄金集

文件：`data/rag_golden_candidate.jsonl`

- 样本数：40。
- 状态：`UNREVIEWED_CANDIDATE`。
- SHA256：`22ee095702b02fce6435032865af73b7ed8610a54ba078a9170b061ca0f00c3b`。
- 生成入口：`scripts/generate_rag_candidate_dataset.py`。

覆盖类型：

- 单文档事实。
- 多文档合并。
- 多跳问题。
- 无答案/应拒答。
- 冲突证据。
- 表格证据。
- 引用要求。
- 同义表达和顺序变化。

该数据集不是经业务专家签字的正式黄金集。正式使用前必须完成：

1. 业务 Owner 审阅问题和标准答案。
2. 检索单元 ID 与生产 Chunk 规范对齐。
3. 无答案样本确认应拒答理由。
4. 引用标准确认可核验来源。
5. 冻结人工审核记录和版本。

## 3. 控制变量实验

### 3.1 评估模式

| 实验 | 控制变量 | 目标 |
|---|---|---|
| 检索消融 | 固定 Query 和标准证据 | 比较 BM25、向量、Hybrid、Reranker |
| 生成隔离 | 固定 Gold Context 注入 | 只比较生成/Judge 指标 |
| 端到端 | 固定数据和模型配置 | 比较完整 RAG 链路 |
| 上下文替换 | 实际检索 vs Gold Context | 定位检索失败与生成失败 |

控制变量注入需要 TargetVersion 显式允许，不能由普通 Target 自动读取标准上下文。

### 3.2 实验冻结

每个 Run 冻结：

- DatasetVersion。
- BenchmarkVersion。
- TargetVersion。
- EvaluatorVersion 集合。
- JudgeConfigVersion 集合。
- ModelProviderVersion。
- RAG 模式、超时、重试、Seed 和并发。

`ExperimentSpec` 默认只允许 `target_version_id` 变化。违反相等字段时拒绝创建可比实验。

## 4. 自动化结果

### 4.1 最终本地回归

| 检查 | 结果 |
|---|---|
| `uv run ruff check .` | passed |
| 非 PostgreSQL/非 E2E | `83 passed, 23 deselected` |
| PostgreSQL | `20 passed, 86 deselected` |
| Ragas 原生契约 | `6 passed` |
| `uv lock --check` | passed |
| `uv build` | passed |
| 架构检查 | passed |
| 安全检查 | passed |
| Release Gate | 14 PASS，1 BLOCKED（真实模型） |

### 4.2 真实服务 E2E

本地使用真实 PostgreSQL 17.6、Redis 7.4.5、Celery 5.7、Outbox Dispatcher 和 FastAPI。

| 场景 | 证据 |
|---|---|
| Phase 1B RAG + Agent | `2 passed`（与 Phase 2 一起执行时） |
| Phase 2 BM25 RAG 40 条 | `1 passed` |
| Worker Mock JudgeProvider | `1 passed`，Mock `/chat/completions` 实际调用 2 次 |

最终 Docker 镜像 `evalhub-phase2-final3` 构建成功，Compose 六服务 healthy 后，容器 E2E 为 `2 passed in 5.93s`。最终容器 Run：

| Run | ID |
|---|---|
| RAG | `39c3e5cd-b744-415f-917b-061ce897523c` |
| Agent | `532e4108-bdff-4eee-93a9-c1fdeb04962e` |
| Phase 2 BM25 | `3d5f4124-d056-4195-83d5-85c3bdbdc873` |

最终 Phase 2 BM25 Run：

```text
Run ID: c0c16c49-e961-4da0-bc9c-4d79f8175dc2
Project: d4fe0c6a-8ba8-4f94-9c9c-6843a2a066ab
Status: COMPLETED
Trials: 40
```

指标：

| 指标 | 值 | 有效样本 | 不适用 |
|---|---:|---:|---:|
| Recall@K | 0.953125 | 32 | 8 |
| Precision@K | 0.3645833333333333 | 32 | 8 |
| MRR | 0.921875 | 32 | 8 |
| NDCG@K | 0.9195517888321255 | 32 | 8 |

任务结果：

- Task Success：31。
- Task Failure：1。
- Incomplete：0。
- 8 条无答案样本为 `NOT_APPLICABLE`，不是数据缺失。

唯一失败样本为 `warranty-invoice-multi-hop`，根因是预期证据召回为 0。

### 4.3 RAG + Agent 共用引擎

| Run | ID | 结果 |
|---|---|---|
| Phase 1B RAG | `39c3e5cd-b744-415f-917b-061ce897523c` | 4 Trial，`COMPLETED` |
| Phase 1B Agent | `532e4108-bdff-4eee-93a9-c1fdeb04962e` | 6 Trial，`COMPLETED` |
| Worker Judge | `2e38aa70-a6a6-4238-bbbd-62d0dfddc8c6` | 1 Trial，`COMPLETED` |

三者均经过同一 `EvaluationRunner`、同一 Outbox/Celery 调度、同一 `ExecutionResult` 和 `EvaluationBatch/Score` 账本。

最终数据库一致性检查：

- Result 的 `attempt_no` 与关联 EvaluationAttempt：0 条不一致。
- Result 与 Attempt 的 EvaluatorVersion ID：0 条不一致。
- Run ID 与 RunSpecSnapshot ID：0 条不一致。

Agent 指标：

- Task Completion：0.5。
- Environment State：0.5833333333333334。
- Tool Selection：0.5416666666666666。
- Tool Argument Correctness：0.611111111111111。
- Critical Rule Compliance：0.8333333333333334。

Agent Task Completion 基于 Mock 环境终态和业务规则，不依赖最终文字答案。

## 5. Mock Judge 验证

测试链路：

```text
API 创建 Provider/JudgeConfig
  -> Run 冻结 ProviderVersion
  -> PostgreSQL Outbox
  -> Redis/Celery
  -> Worker 读取 SecretRef
  -> OpenAI-compatible Mock /chat/completions
  -> JSON Schema 校验
  -> EvaluationResult/Score 持久化
  -> Report 返回 rubric_judge=1.0
```

已验证：

- ProviderVersion 跨进程哈希稳定。
- `env://EVALHUB_MOCK_JUDGE_KEY` SecretRef 可解析。
- 私网地址必须由全局开关和 Provider 显式参数共同允许。
- Judge 返回的 `usage` 被持久化。
- 非结构化/非法 JSON 不会被记为零分。

该结果只证明编排和协议正确，不代表真实裁判模型质量。

## 6. Ragas 验证

已验证：

- Ragas 0.4.4 指标类可在隔离可选组中导入。
- Adapter 将样本映射为官方 collection metric 输入。
- 合法分数转换为统一 `Score`。
- `NaN`、非法值、异常分别映射，不伪造 0 分。
- 结果记录 Ragas 版本和实现标识。

未验证：

- 公司真实 Judge Chat 模型。
- 公司真实 Embedding 模型。
- Ragas Judge Prompt 与公司语言/业务语料的稳定性。
- 真实模型的成本、延迟和评分一致性。

## 7. 复现命令

```bash
uv run ruff check .
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
uv run pytest -q -m ragas tests/unit/test_ragas_native.py
uv lock --check
uv build
```

启动容器：

```bash
docker compose up -d --build --wait
```

容器 RAG/Agent E2E：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
uv run pytest -q -m e2e \
  tests/e2e/test_phase1b_e2e.py \
  tests/e2e/test_phase2_rag.py
```

Mock Judge E2E 需要本地 API、Worker、Dispatcher 和 Mock 服务：

```bash
uv run python scripts/mock_openai_server.py --port 59090
```

API/Worker 环境：

```bash
EVALHUB_ALLOW_PRIVATE_TARGETS=true
EVALHUB_ALLOWED_MODEL_HOSTS=127.0.0.1
EVALHUB_MOCK_JUDGE_KEY=test-token
```

测试：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58001 \
EVALHUB_MOCK_OPENAI_URL=http://127.0.0.1:59090 \
uv run pytest -q -m e2e tests/e2e/test_worker_judge_e2e.py
```

## 8. 真实模型验收清单

真实模型验收必须提供：

- OpenAI-compatible Base URL。
- Chat/Judge 模型 ID。
- Embedding 模型 ID。
- 可选 Reranker 模型 ID。
- 凭据 SecretRef。
- 允许 Host 和私网策略。
- 超时、并发和速率限制。
- 结构化输出兼容性。

验收命令：

```bash
uv run python scripts/verify_real_models.py
```

当前结果：

```json
{
  "status": "BLOCKED",
  "reason": "set EVALHUB_REAL_MODEL_BASE_URL and EVALHUB_REAL_JUDGE_MODEL to run real model validation"
}
```

## 9. 验收结论

Phase 2 的软件实现和测试替身验证已完成，但真实模型验收缺失。因此：

- 可以确认统一调度、RAG 契约、Provider 注入、Ragas Adapter、持久化和报告链路可运行。
- 不能确认公司模型服务兼容性、生成质量、Embedding 质量、Reranker 效果和 Judge 稳定性。
- 状态只能是 `IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`。

