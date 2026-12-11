# 21 Agent Experiment and Validation

> 阶段：Phase 3  
> 日期：2026-12-11  
> 状态：`COMPLETED_WITH_LIMITATIONS`

## 1. 实验可比性

RunSpec 固定以下因素：

- DatasetVersion
- BenchmarkVersion
- TargetVersion
- Evaluator Set
- Judge Set
- timeout、max attempts 和 seed

`compare_runs` 只允许 ExperimentSpec 声明的变化。Agent 实验建议：

| 实验 | 固定因素 | 变化因素 |
|---|---|---|
| A 不同模型 | Loop、Prompt、Tools、Environment、Dataset、Evaluator | TargetVersion/Model |
| B 不同策略 | 模型、Dataset、Tools、Environment、评分规则 | Agent Loop/TargetVersion |
| C 恢复策略 | 故障注入、模型、任务 | 恢复机制/TargetVersion |
| D Judge 版本 | ExecutionResult | EvaluatorVersion/JudgeConfig |

D 类实验通过独立 rescore 生成新 `RESCORE` Batch。旧 MAIN Batch 和 Score
不会被覆盖。

## 2. 报告字段

`GET /runs/{id}/agent-report` 返回：

- Task Completion
- Tool Selection
- Argument Correctness
- Environment Pass Rate
- Critical Violation Rate
- Recovery Rate
- pass@k / pass^k
- Step Count
- Token Usage
- Latency
- Evaluation Coverage
- Error Breakdown
- sample/case outcome
- 失败归因

实验样本级分数差通过现有 `/experiments/sample-diff` 查询。没有实际运行
对应实验时，不生成提升幅度或显著性结论。

## 3. 确定性验证

2026-12-11 本轮实际结果：

```text
非 PostgreSQL/非 E2E: 130 passed, 23 deselected
PostgreSQL:           20 passed, 133 deselected
全量非 E2E:           150 passed, 3 deselected
Ragas native:          6 passed
DeepEval native contract: passed
Ruff:                  passed
uv lock --check:       passed
uv build:              passed
Phase Gate:            13 PASS
Release Gate:          14 PASS / 1 BLOCKED
独立 Reviewer:         Approve
```

新增覆盖：

- Tool Calling 动态多调用和工具结果回填。
- 参数 JSON Schema 拒绝。
- 最大工具数和 Token 预算。
- 黑盒空轨迹与白盒完整证据映射。
- Offline Execution 回放。
- 环境终态独立读取和状态 Diff。
- Timeout、Unavailable、Response Lost 和隐式幂等键。
- pass@k/pass^k 公式、边界和实际多 Trial 分布。
- 多因素失败归因与证据不足。
- old ExecutionResult hash 兼容。
- DeepEval 依赖缺失隔离、真实包 Tool Correctness 和 Judge 错误语义。
- Agent 候选集规模、覆盖与隐藏预期泄漏检查。

## 4. 容器 E2E

镜像：`evalhub-phase3-test`。

Compose 服务：

```text
api
worker
dispatcher
recovery
postgres
redis
```

已验证链路：

```text
FastAPI
  -> PostgreSQL Run/Trial/Outbox
  -> Dispatcher
  -> Redis/Celery
  -> shared Runner
  -> isolated Environment
  -> Tool/LLM/Agent Step/Trace
  -> EvaluationBatch/Score
  -> Stability/Failure/Trace API
```

Agent E2E 使用每条 Case 2 次 Trial，验证：

- 12 个有效 Trial。
- 6 次业务成功、6 次业务失败。
- pass@2 宏平均 0.5。
- pass^2 宏平均 0.5。
- 每 Case 工具、Token 和延迟分布。
- Trace Tree、失败归因、Agent Report 和环境配置查询。
- 独立 rescore 追加新 Batch。

Mock Judge E2E 使用测试替身 Chat 2 次，只证明 Worker
JudgeProvider/Outbox/SecretRef 编排，不证明真实模型质量。

最新容器 Run：

- RAG：`2c4d81c1-6096-4ba8-8fbf-ff4dba59b712`
- Agent：`39a12711-c486-4c49-a83e-3063cc826aa6`
- Phase 2 BM25：`0de24e25-a892-4acd-82e4-d87ddeb91063`
- Mock Judge：`013f1386-64bb-45c7-8682-2bc0eefc6077`

## 5. 真实模型验收环境变量

### Chat / Target

```text
EVALHUB_REAL_CHAT_MODEL
EVALHUB_REAL_CHAT_BASE_URL
或 EVALHUB_REAL_MODEL_BASE_URL
EVALHUB_REAL_CHAT_SECRET_ENV
或 EVALHUB_REAL_MODEL_SECRET_ENV
```

### Judge

```text
EVALHUB_REAL_JUDGE_MODEL
EVALHUB_REAL_JUDGE_BASE_URL
或 EVALHUB_REAL_MODEL_BASE_URL
EVALHUB_REAL_JUDGE_SECRET_ENV
或 EVALHUB_REAL_MODEL_SECRET_ENV
```

### Embedding（可选）

```text
EVALHUB_REAL_EMBEDDING_MODEL
EVALHUB_REAL_EMBEDDING_BASE_URL
EVALHUB_REAL_EMBEDDING_SECRET_ENV
```

### Reranker（可选）

```text
EVALHUB_REAL_RERANKER_MODEL
EVALHUB_REAL_RERANKER_BASE_URL
EVALHUB_REAL_RERANKER_SECRET_ENV
```

SecretEnv 指向保存密钥的环境变量名，不是密钥值。私网地址还必须满足：

```text
EVALHUB_ALLOW_PRIVATE_TARGETS=true
```

且 ProviderVersion 的 `extraParams.allow_private_networks=true`。

验证：

```bash
uv run python scripts/verify_real_models.py
```

## 6. 当前阻塞

当前未配置公司模型，脚本真实返回：

```text
BLOCKED
```

因此：

- Phase 2 保持 `IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`。
- Phase 3 保持 `COMPLETED_WITH_LIMITATIONS`。
- DeepEval Judge 指标未完成真实模型能力、稳定性和成本验证。
- 真实 LLM Agent 未完成公司模型 Tool Calling 验证。
- Embedding/Reranker 缺失只跳过对应能力，不阻塞非依赖任务。

不得将 Mock Judge、脚本 Chat 或 deterministic fixture 表述为真实模型结果。
