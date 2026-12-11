# 13 实施进度

> 状态：Phase 1A/1B/1C、Phase 2 和 Phase 3 软件实现完成；Phase 4 工作台完成但受真实模型和未重建镜像限制
> 日期：2026-12-11
> 下一入口：重建 API/Web 镜像，并在提供公司模型配置后做真实验收

## 1. Phase 1A 已完成

- Domain、Protocols、Registry 和统一 Evaluation Runner。
- TargetInput 与 EvaluationContext 隔离。
- 原子 Claim 抽象、Attempt、Lease/Fencing、超时、取消和重试。
- ExecutionResult、EvaluationBatch、EvaluationAttempt、EvaluationResult、Score 分账。
- RAG/Agent 确定性指标和 OpenAI-compatible JudgeProvider。
- File/InMemory Repository、CLI、RAG/Agent Demo。

## 2. Phase 1B 已完成

### 2.1 核心评审修复

- Target Host 不能被 TargetVersion 配置扩大全局允许清单。
- 明文 API Key/Authorization 在 Target/Judge 配置边界被拒绝。
- 完成/失败 Run 不可再被取消覆盖，API 返回 409。
- EvaluatorVersion 增加 `required_fields`。
- 未知评分批次对比返回统一 404。
- Judge 连接测试端点与 `NOT_CONFIGURED` 语义。

### 2.2 持久化

- SQLAlchemy PostgreSQL Repository。
- 27 张业务/基础设施表。
- Alembic 迁移 Head：`c4a1d2e8f903`。
- 资产版本不可变、项目隔离、RunSpec 冻结、幂等键、Run Summary。

### 2.3 并发与可靠性

- PostgreSQL `FOR UPDATE SKIP LOCKED` Claim。
- 单调 FencingToken。
- Lease Heartbeat 与过期拒绝。
- Transactional Outbox + Dispatcher Lease。
- Celery Worker、独立评分和 Recovery Scanner。
- 重复消息、Redis 中断、Dispatcher 崩溃窗口、Execution 后评分恢复均实测。

### 2.4 API 与部署

- FastAPI OpenAPI。
- Admin 创建项目；Project Bearer Token 访问项目资源。
- Dataset/Target/Benchmark/Evaluator/Judge/Run/Trial/Execution/Batch/Report/Comparison API。
- 分页、统一错误、创建 Run/Rescore 幂等。
- Dockerfile、Compose、Healthcheck、资源限制、非 root 和持久化卷。

## 3. Phase 1C 已完成

- Git baseline、AGENTS、GOALS、HANDOFF、Lessons Learned、Known Issues 和 7 份 ADR。
- Quick/Task/Phase/Release Quality Gate。
- 架构、安全和 Handoff 检查脚本。
- SessionStart、UserPromptSubmit、PostToolUse、Stop Hooks。
- 隔离测试证明语法错误、Handoff 过期、架构违规、假密钥和 Stop 无限循环可被发现。

## 4. Phase 2 已完成

### 4.1 Model Provider 与 Judge

- 新增 `ModelProviderVersion`，覆盖 Chat、Embedding、Reranker 能力、SecretRef、超时、并发和 Host 策略。
- OpenAI-compatible Chat、Embedding、Rerank Gateway。
- Worker 按冻结 JudgeConfig 注入真实 JudgeProvider。
- Trial、Run、Judge Provider 三层 PostgreSQL Advisory Slot。
- 修复跨进程 ProviderVersion 哈希不稳定和私网 Judge policy 丢失。

### 4.2 RAG

- `RETRIEVAL_ONLY`、`GENERATION_ONLY`、`END_TO_END`。
- 初始、融合、重排、最终和实际生成上下文持久化。
- BM25、In-memory Vector、Hybrid RRF、可选 Reranker。
- Ragas 0.4.4 五个指标插件。
- Citation Accuracy、Refusal Accuracy、Faithfulness。
- 40 条 `UNREVIEWED_CANDIDATE` 候选集。
- 控制变量实验、确定性失败归因和报告扩展。

### 4.3 并发与恢复

- 同一 Trial 的重复 `EXECUTE_TRIAL`/`SCORE_EXISTING` 串行化。
- MAIN EvaluationBatch 不再并发创建。
- 租约丢失后不再二次 `retry_claim`，交由 Recovery Scanner 补偿。
- Trace、Execution、Span 同事务顺序已修复。
- `NOT_APPLICABLE` 不再计入 Run incomplete。

## 5. Phase 3 已完成

- Agent 多轮消息、LLM/Tool/Step/Handoff/Trace、环境前后状态和采集完整性协议。
- Phase 2 ExecutionResult 哈希向后兼容，不重写历史结果。
- OpenAI-compatible Tool Calling Agent Loop：动态选工具、多调用、参数 Schema、
  结果回填、步数/工具数/Token/超时结束原因。
- HTTP 黑盒/白盒、Python Function、Offline Execution 接入。
- DeepEval 4.3.7 可选插件：Task Completion、Tool Correctness、
  Argument Correctness、Step Efficiency、GEval。
- Agent 过程指标、关键规则门禁、环境终态和恢复评测。
- Mock Tool 故障注入和写操作响应丢失幂等保护。
- 每 Case 多 Trial、pass@k、pass^k、分布和证据不足语义。
- 40 条 `UNREVIEWED_SYNTHETIC` Agent 候选集。
- Agent Trace、稳定性、失败归因、报告、兼容性和环境配置 API。
- 无数据库结构变化，Alembic Head 保持 `a9d2e4f6b801`。

详见 `docs/20-agent-evaluation-implementation.md` 和
`docs/21-agent-experiment-and-validation.md`。

## 6. 当前目录

```text
.
├── AGENTS.md
├── README.md
├── Dockerfile
├── compose.yaml
├── alembic.ini
├── pyproject.toml
├── uv.lock
├── .env.example
├── migrations/
├── docs/
├── examples/
├── scripts/
├── src/evalhub/
│   ├── adapters/
│   ├── aggregators/
│   ├── api/
│   ├── application/
│   ├── collectors/
│   ├── demos/
│   ├── domain/
│   ├── environments/
│   ├── evaluators/
│   ├── judges/
│   ├── persistence/
│   ├── protocols/
│   ├── repositories/
│   ├── runner/
│   ├── services/
│   ├── worker/
│   └── cli.py
└── tests/
    ├── contract/
    ├── e2e/
    ├── integration/
    └── unit/
```

## 7. 验证结果

| 项目 | 结果 |
|---|---|
| 非 PostgreSQL/非 E2E | 130 passed, 23 deselected |
| PostgreSQL Pytest | 20 passed, 133 deselected |
| 全量非 E2E | 150 passed, 3 deselected |
| Ragas 原生契约 | 6 passed |
| DeepEval 原生契约 | 3 passed |
| 容器 RAG + Agent/稳定性 E2E | 2 passed |
| 容器 Mock Judge E2E | 1 passed |
| Ruff | passed |
| uv lock | passed |
| uv build | passed |
| 原生 Docker build | passed |
| Compose `--wait` 全服务 | passed |
| Phase Gate | 13 PASS |
| Release Gate | 14 PASS / 1 BLOCKED（真实模型） |

Ragas 测试有一条 `langchain-community` 上游弃用提示，不影响当前测试。

## 8. 真实 E2E 证据

最终容器化 E2E `2 passed in 5.93s`，使用 FastAPI -> PostgreSQL Outbox -> Redis -> Celery -> 共享 Runner：

- RAG Run `39c3e5cd-b744-415f-917b-061ce897523c`：4 Trial。
- Agent Run `532e4108-bdff-4eee-93a9-c1fdeb04962e`：6 Trial。
- Phase 2 BM25 Run `3d5f4124-d056-4195-83d5-85c3bdbdc873`：40 Trial。
- Agent 包含 3 个业务成功、3 个业务失败，Task Completion 不依赖最终文字。
- Rescore 只追加新 Batch，不重新调用 Target。

Mock Judge Run `2e38aa70-a6a6-4238-bbbd-62d0dfddc8c6` 实际调用测试替身 Chat 2 次（连接测试 + 评测），结果为 `COMPLETED`。指标与完整证据见 `docs/19`。

Phase 3 最新容器 Run：

- RAG：`2c4d81c1-6096-4ba8-8fbf-ff4dba59b712`。
- Agent：`39a12711-c486-4c49-a83e-3063cc826aa6`。
- Phase 2 BM25：`0de24e25-a892-4acd-82e4-d87ddeb91063`。
- Mock Judge：`013f1386-64bb-45c7-8682-2bc0eefc6077`。

## 9. 当前未实现

- 正式 React/Ant Design/ECharts 前端。
- OIDC/SSO、RBAC、RLS、组织和团队权限。
- DeepEval/EvalScope/Inspect AI 全量插件。
- 真实公司模型、真实 LLM Agent 和真实人工评测。
- DNS pinning、对象存储 Artifact、速率限制、SSE。
- Kubernetes、公开 Benchmark、审批流和 Coding Agent 沙箱。

## 10. 技术债与风险

1. 开发期 Token 认证不可直接用于生产。
2. DNS rebinding TOCTOU 仍依赖受控网络和全局 Host Allowlist。
3. Trial/Run/Judge Provider Advisory Slot 已实现，但大规模多租户公平调度仍未实现。
4. Recovery orphan 判定默认 30 秒，恢复正确但延迟偏高。
5. Ragas 只完成 fake model 契约验证，尚未完成真实 Judge/Embedding 验证。
6. Compose Bake 在当前 Docker Desktop 客户端存在环境级 Header 错误；原生 Docker build 可用。
7. Project/Token 生命周期管理、轮换和吊销尚未实现。
8. 40 条 RAG 候选集尚未经过业务专家审核。

## 11. 下一阶段入口条件

1. 提供公司 OpenAI-compatible Chat/Judge/Embedding/Reranker 配置和 SecretRef。
2. 完成真实模型连接、Ragas 指标稳定性、成本与延迟验收。
3. 业务专家审核 40 条 RAG 和 40 条 Agent 候选集并发布正式版本。
4. 独立 Reviewer 的 Critical/Important 问题清零。
5. Phase 3 通过人工评审后再批准 Phase 4 前端工作台目标。
