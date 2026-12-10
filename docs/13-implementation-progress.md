# 13 实施进度

> 状态：Phase 1A 与 Phase 1B 后端闭环完成  
> 日期：2026-12-10  
> 下一入口：先做 Phase 1B 二次评审，再进入真实 RAG/Agent 与专项评测框架接入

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

## 3. 当前目录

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

## 4. 验证结果

| 项目 | 结果 |
|---|---|
| 非 E2E 全量 Pytest | 58 passed, 1 deselected |
| PostgreSQL Pytest | 12 passed, 47 deselected |
| 容器化 RAG + Agent E2E | 1 passed |
| Ruff | passed |
| uv lock | passed |
| uv build | passed |
| 原生 Docker build | passed |
| Compose `--wait` 全服务 | passed |

FastAPI TestClient 有一条 `httpx2` 迁移提示，不影响当前测试。

## 5. 真实 E2E 证据

最终容器化 E2E 耗时 `3.46s`，使用 FastAPI -> PostgreSQL Outbox -> Redis -> Celery -> 共享 Runner：

- RAG Run `563fd9e1-bd7d-46b5-b08b-9ab900c8c2c2`：4 Trial / 4 Attempt / 0 orphan。
- Agent Run `886b8e64-c3db-41c0-a551-f7e293aaa423`：6 Trial / 6 Attempt / 0 orphan。
- Agent 包含 3 个业务成功、3 个业务失败，Task Completion 不依赖最终文字。
- Rescore 只追加新 Batch，不重新调用 Target。

指标与完整证据见 docs/16。

## 6. 当前未实现

- 正式 React/Ant Design/ECharts 前端。
- OIDC/SSO、RBAC、RLS、组织和团队权限。
- 完整 Ragas/DeepEval/EvalScope/Inspect AI 插件。
- 真实公司模型、真实 LLM Agent 和真实人工评测。
- Worker JudgeProvider 编排。
- DNS pinning、对象存储 Artifact、速率限制、SSE。
- Kubernetes、公开 Benchmark、审批流和 Coding Agent 沙箱。

## 7. 技术债与风险

1. 开发期 Token 认证不可直接用于生产。
2. DNS rebinding TOCTOU 仍依赖受控网络和全局 Host Allowlist。
3. Celery 全局并发已限制，但未实现按 Run 的严格并发配额。
4. Recovery orphan 判定默认 30 秒，恢复正确但延迟偏高。
5. Judge 连接测试已具备，Worker 还未装配 JudgeProvider。
6. Compose Bake 在当前 Docker Desktop 客户端存在环境级 Header 错误；原生 Docker build 可用。
7. Project/Token 生命周期管理、轮换和吊销尚未实现。

## 8. 下一阶段入口条件

1. 完成 Phase 1B 二次代码评审。
2. 提供公司 OpenAI-compatible Target/Judge/Embedding 配置。
3. 确定真实 RAG 检索上下文格式和 Agent Tool/Trace 协议。
4. 明确 Ragas、DeepEval、Inspect AI 的指标兼容矩阵。
5. 再启动 React 工作台和正式 Benchmark 开发。
