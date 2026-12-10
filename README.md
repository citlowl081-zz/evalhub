# EvalHub

EvalHub 是面向 RAG、Agent、Agentic RAG 和通用 LLM 应用的可私有化评测中台。Phase 1B 已完成统一 Evaluation Runner、PostgreSQL 事实源、Transactional Outbox、Redis/Celery Worker 和 FastAPI 后端闭环。

本阶段不包含正式 React 前端、生产 SSO、真实 LLM Agent、完整 Ragas/DeepEval 插件和 Kubernetes。

## 当前能力

- RAG 与 Agent 共用同一 Runner、Trial、ExecutionResult、EvaluationBatch、Score 和 RunSummary。
- TargetInput 与 EvaluationContext 隔离，隐藏黄金答案不传给 TargetAdapter。
- DatasetVersion、BenchmarkVersion、TargetVersion、EvaluatorVersion 和 RunSpec 冻结。
- EvaluatorVersion 声明适用类型、必需能力和 `required_fields`。
- PostgreSQL 原子 Claim、Lease、Heartbeat 和 FencingToken。
- ExecutionResult 与评分独立持久化，重新评分不调用 Target、不覆盖旧 Score。
- Transactional Outbox、Dispatcher、Celery Worker 和 Recovery Scanner。
- FastAPI 项目级 Token、幂等、分页、OpenAPI 和统一错误协议。
- 非 root Docker Compose 部署。
- 真实 RAG/Agent Demo 和故障注入 E2E。

## 快速开始

要求 Python 3.11-3.13、uv、Docker 和 Docker Compose。

```bash
uv sync
uv run pytest -q
uv run ruff check .
```

启动完整后端：

```bash
docker compose up -d --build --wait
```

API：

- Swagger：`http://127.0.0.1:58000/docs`
- Health：`http://127.0.0.1:58000/api/v1/health`
- PostgreSQL：`127.0.0.1:55432`
- Redis：`127.0.0.1:56379`

开发默认 Admin Token 为 `dev-admin-token`，只用于本地环境。

## 创建项目与运行 E2E

```bash
curl -sS -X POST http://127.0.0.1:58000/api/v1/projects \
  -H 'X-Admin-Token: dev-admin-token' \
  -H 'Content-Type: application/json' \
  -d '{"name":"demo-project"}'
```

执行真实 API + PostgreSQL + Outbox + Redis + Celery + 共享 Runner：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
uv run pytest -q -m e2e tests/e2e/test_phase1b_e2e.py -m e2e
```

也可以：

```bash
uv run python scripts/e2e_phase1b.py \
  --base-url http://127.0.0.1:58000 \
  --admin-token dev-admin-token
```

## 数据库迁移

```bash
export EVALHUB_DATABASE_URL='postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub'
uv run alembic upgrade head
uv run alembic current
```

当前 Head：`c4a1d2e8f903`。

## CLI 兼容

Phase 1A 的文件状态 CLI 保留用于离线开发：

```bash
uv run evalhub run-rag --state .evalhub/state.json
uv run evalhub run-agent --state .evalhub/state.json
uv run evalhub list-runs --state .evalhub/state.json
uv run evalhub show-run --state .evalhub/state.json --run-id <run-id>
uv run evalhub rescore \
  --state .evalhub/state.json \
  --run-id <run-id> \
  --execution-id <execution-id> \
  --evaluator task_completion
```

文件 Repository 只适用于单进程开发，不提供 PostgreSQL 分布式语义。

## 架构

```text
src/evalhub/
  domain/        领域 DTO、状态、哈希
  protocols/     Adapter/Evaluator/Judge/Environment/Repository
  runner/        统一执行、评分、聚合
  adapters/      HTTP、Python、Offline
  evaluators/    确定性指标与 Judge 指标
  judges/        OpenAI-compatible Provider
  persistence/   SQLAlchemy 模型与 PostgreSQL Repository
  services/      应用服务
  api/           FastAPI
  worker/        Celery、Outbox、Recovery
  demos/         RAG/Agent Demo
  repositories/  InMemory/File
```

核心约束：

- Runner 不依赖 FastAPI、SQLAlchemy、Celery、Redis。
- Redis 只承担 Broker/短期协调，不承担正式账本。
- PostgreSQL 是唯一事实源。
- 不宣称对任意外部 Target 实现 Exactly Once。

## 验证结果

Phase 1B 当前结果：

```text
非 E2E Pytest:       58 passed, 1 deselected
PostgreSQL Pytest:   12 passed, 47 deselected
容器化 E2E:          1 passed
Ruff:                passed
uv lock --check:     passed
uv build:            passed
```

已实测 Redis 停机恢复、Worker 停机积压、Dispatcher 发送后崩溃、重复消息、Lease 过期、取消和 Execution 后评分恢复。

## 已知限制

- 无生产 SSO/RBAC/RLS。
- DNS pinning 未实现，生产必须使用全局 Host Allowlist 和受控网络。
- Worker 尚未装配 JudgeProvider。
- 未实现按 Run 的严格并发配额。
- 未接入真实公司模型、真实 LLM Agent、Ragas/DeepEval 插件和正式前端。
- Agent Mock Environment 不是不可信代码沙箱。

详细设计与实测记录：

- `docs/14-phase1b-code-review.md`
- `docs/15-backend-implementation.md`
- `docs/16-deployment-and-testing.md`
