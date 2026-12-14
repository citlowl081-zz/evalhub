# 16 部署与测试手册

> 日期：2026-12-10  
> 本地 API：`http://127.0.0.1:58000`  
> OpenAPI：`http://127.0.0.1:58000/docs`  
> 适用：Phase 2 开发/验收环境

## 1. 环境依赖

- Docker Desktop / Docker Engine
- Docker Compose v2+（本机验证版本为 v5.3.1）
- Python 3.11-3.13
- uv 0.11.28
- PostgreSQL 17.6
- Redis 7.4.5

Python 依赖已锁定在 `uv.lock`，包括：

- FastAPI
- SQLAlchemy 2.1
- Alembic
- psycopg 3
- Celery 5.7
- Redis 6.x Python client
- HTTPX
- Pytest / Ruff

## 2. Compose 拓扑

| Service | 作用 | 健康检查 | 本地端口 |
|---|---|---|---|
| `api` | FastAPI + 启动迁移 | `/api/v1/health` | `127.0.0.1:58000` |
| `worker` | Celery 执行/评分 | Celery healthcheck | 不公开 |
| `dispatcher` | Transactional Outbox 投递 | 进程 healthcheck | 不公开 |
| `recovery` | Lease/Outbox/评分恢复 | 进程 healthcheck | 不公开 |
| `postgres` | 唯一正式事实源 | `pg_isready` | `127.0.0.1:55432` |
| `redis` | Celery Broker | `redis-cli ping` | `127.0.0.1:56379` |

应用镜像以 UID `10001` 非 root 运行。PostgreSQL/Redis 仅绑定到本机回环地址，并配置内存限制和持久化卷。

## 3. 启动与停止

标准启动：

```bash
docker compose up -d --build --wait
```

检查：

```bash
docker compose ps
docker compose logs --tail=200 api worker dispatcher recovery
curl -fsS http://127.0.0.1:58000/api/v1/health
```

停止：

```bash
docker compose down
```

删除本地持久化数据：

```bash
docker compose down -v
```

`down -v` 会删除 PostgreSQL/Redis 卷，只能用于明确需要重置的开发环境。

### 3.1 本机已遇到的 Docker 环境问题

本机访问 Docker Hub Registry 出现超时。已从本机可用镜像源拉取固定基础镜像：

```bash
docker pull docker.m.daocloud.io/library/python:3.13.9-slim-bookworm
docker tag docker.m.daocloud.io/library/python:3.13.9-slim-bookworm \
  python:3.13.9-slim-bookworm
```

本机 `docker compose build` 还会在 Bake 会话层报：

```text
x-docker-expose-session-sharedkey contains value with non-printable ASCII characters
```

该错误发生在加载 Dockerfile 之前。使用同一个 Dockerfile 的原生构建可以成功：

```bash
docker build --progress=plain -t evalhub-phase1b-test .
docker tag evalhub-phase1b-test evalhub-api:latest
docker tag evalhub-phase1b-test evalhub-worker:latest
docker tag evalhub-phase1b-test evalhub-dispatcher:latest
docker tag evalhub-phase1b-test evalhub-recovery:latest
docker compose up -d --wait --no-build --force-recreate api worker dispatcher recovery
```

这是当前 Docker Desktop/Compose 客户端组合的环境问题，不是 Dockerfile 语法错误。

## 4. 数据库迁移

Compose API 启动时自动执行：

```bash
alembic upgrade head
```

手工执行：

```bash
export EVALHUB_DATABASE_URL='postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub'
uv run alembic upgrade head
uv run alembic current
```

当前 Head：

```text
d4f8a1c63b20
```

当前 public schema 共 31 张表，其中 30 张业务/基础设施表和 1 张 `alembic_version`。

## 5. 首次 API 调用

创建项目：

```bash
curl -sS -X POST http://127.0.0.1:58000/api/v1/projects \
  -H 'X-Admin-Token: dev-admin-token' \
  -H 'Content-Type: application/json' \
  -d '{"name":"demo-project"}'
```

响应中的 `token` 只返回一次，后续使用：

```bash
export PROJECT_ID='<project-id>'
export PROJECT_TOKEN='<project-token>'

curl -sS http://127.0.0.1:58000/api/v1/projects/$PROJECT_ID \
  -H "Authorization: Bearer $PROJECT_TOKEN"
```

生产必须替换 `EVALHUB_ADMIN_TOKEN`，并通过 Secret 管理系统注入 Project Token/服务凭据。

## 6. RAG + Agent E2E

脚本：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
uv run pytest -q -m e2e tests/e2e/test_phase1b_e2e.py -m e2e
```

也可以直接调用：

```bash
uv run python scripts/e2e_phase1b.py \
  --base-url http://127.0.0.1:58000 \
  --admin-token dev-admin-token
```

验收链：

```text
FastAPI
  -> PostgreSQL Run/Trial/Outbox
  -> Dispatcher
  -> Redis/Celery
  -> shared EvaluationRunner
  -> ExecutionResult
  -> EvaluationBatch/Score
  -> PostgreSQL Summary
  -> API Report
```

RAG 使用真实本地 BM25 风格检索结果；Agent 使用隔离 Mock Tool 和真实环境终态验证。两者不是独立调度器，也不是独立评分账本。

### 6.1 最终容器化 E2E 证据

Phase 2 最终容器化 E2E 为 `2 passed in 5.93s`，同时覆盖 Phase 1B RAG/Agent 和 Phase 2 40 条 BM25 RAG。

| Run | Run ID | 结果 |
|---|---|---|
| RAG | `39c3e5cd-b744-415f-917b-061ce897523c` | `COMPLETED`，4 Trial |
| Agent | `532e4108-bdff-4eee-93a9-c1fdeb04962e` | `COMPLETED`，6 Trial |
| Phase 2 BM25 RAG | `3d5f4124-d056-4195-83d5-85c3bdbdc873` | `COMPLETED`，40 Trial |

RAG 指标：

```text
Recall@K=0.875
Precision@K=0.3333333333333333
MRR=1.0
NDCG@K=0.95655866428214
```

Agent 指标：

```text
Task Success=3, Task Failure=3
Task Completion=0.5
Environment State=0.5833333333333334
Tool Selection=0.5416666666666666
Tool Argument Correctness=0.611111111111111
Critical Rule Compliance=0.8333333333333334
```

Agent 的 7 个 Batch 包含 6 个 MAIN 和 1 个 RESCORE；Rescore 未增加 Target Attempt。

## 7. 自动化测试命令

非 E2E 全量：

```bash
uv run pytest -q
```

PostgreSQL 标记：

```bash
uv run pytest -q -m postgres
```

容器 E2E：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
uv run pytest -q -m e2e tests/e2e/test_phase1b_e2e.py -m e2e
```

静态与构建：

```bash
uv run ruff check .
uv lock --check
uv build
```

## 8. 实际测试结果

### 8.1 自动化

| 命令 | 结果 |
|---|---|
| 非 PostgreSQL/非 E2E | `83 passed, 23 deselected` |
| `uv run pytest -q -m postgres` | `20 passed, 86 deselected` |
| Ragas 原生契约 | `6 passed` |
| 本地 RAG + Agent E2E | `2 passed` |
| Mock Judge E2E | `1 passed` |
| 最终容器 E2E | `2 passed` |
| `uv run ruff check .` | passed |
| `uv lock --check` | passed |
| `uv build` | passed |

FastAPI TestClient 当前有一条 Starlette 提示：建议未来迁移到 `httpx2`；测试通过，不影响 Phase 1B 功能。

### 8.2 Docker Compose

原生 `docker build` 成功。Compose `--wait` 启动成功，最终服务状态：

- API：healthy
- Worker：healthy
- Dispatcher：healthy
- Recovery：healthy
- PostgreSQL：healthy
- Redis：healthy

Compose API 启动日志显示 Alembic 成功，数据库当前 Head 为 `c4a1d2e8f903`。

## 9. 故障注入结果

| 场景 | 注入方式 | 实际结果 |
|---|---|---|
| Redis 不可用 | 停止 Redis + Dispatcher 后创建 Run | Outbox 保持 `READY:1`；恢复 Redis/Dispatcher 后 Run `COMPLETED` |
| Worker 不可用 | 暂停 Worker 后创建 Run | 消息已 `DISPATCHED`；恢复 Worker 后 Run `COMPLETED` |
| 用户取消 | Worker 暂停、消息已投递时取消 | Run/Trial `CANCELLED`，Attempt 数 0 |
| 重复消息 | 已完成 Trial 再投递两次 | Attempt 仍为 1，Score 仍为 1 |
| Dispatcher 发送后崩溃 | 发送后不更新 Outbox，模拟进程退出 | 租约过期后重新投递；Attempt/Score/Outbox 最终 `1/1/1` |
| Execution 已提交、评分前崩溃 | 手工提交 ExecutionResult，不创建 Batch | Recovery 生成 `SCORE_EXISTING`；最终 Execution/Batch/Score 为 `1/1/2`，Target 未重跑 |
| API 重启 | `docker compose restart api` | 历史 Run 仍可查询，`COMPLETED, totalTrials=1` |
| 并发 Claim | 两个 Worker 同时认领 | PostgreSQL 测试证明仅一个成功 |
| 不同 Trial 并发 Claim | 锁住共享 Run 行 | Claim 只锁 Trial；未出现 30 秒 orphan 补跑 |
| 并发 Run finalize | 多个 Worker 同时写 Summary | 原子 Upsert；任务不再因主键冲突失败 |
| Lease 过期 | 过期后旧 Worker 提交 | Fencing 拒绝旧提交 |

### 9.1 可复核 Run 记录

| 用途 | Project ID | Run ID / 结果 |
|---|---|---|
| Redis 停机恢复 | `20a3438d-a107-42c8-b0b3-887b32b2eaaf` | `c32a8fb8-0924-4568-9d83-2eab4c474a30` |
| 用户取消 | `7f2dc471-a2c2-4d89-b1d2-daef21f0fb16` | `14dabcbc-4e80-498f-8a72-b26efc165c19` |
| Worker 停机/重复投递 | `5f097f38-72bf-4f1d-996a-743c021835ba` | `6f13ffdd-0dea-482d-98a0-c38a2d7b07bf` |
| Dispatcher 崩溃窗口 | `8d2b91ec-c732-4444-8801-df6c3b20b499` | `e4f408a2-2c48-4429-a750-39f7875ac84c` |
| Execution 后评分恢复 | `f735eeff-e93d-48bb-b759-babade6a1142` | `0f79321b-a4c7-4261-b883-597f4094e8a7` |
| 实验对比 | `f735eeff-e93d-48bb-b759-babade6a1142` | 左 `0f79321b...`，右 `0651aba8-419a-40f5-ad3b-72e5d431ceb4` |
| 批次对比 | `2ad810d3-2369-4ffa-9735-51cde680a161` | Run `f41d43c8-cb86-4ed9-9890-97264fa537d8` |

## 10. 安全边界

- Project Token 只保存哈希。
- 隐藏黄金答案不通过普通 Dataset 查询返回。
- Target Host 必须同时满足全局允许清单和 Target 级允许清单。
- Target 级配置不能扩大全局允许清单。
- 明文凭据字段在 Target/Judge 配置边界被拒绝。
- Target/Judge HTTP 默认不跟随重定向，并限制响应体大小。
- Agent Mock Environment 只用于受控测试，不是生产级不可信代码沙箱。
- DNS pinning 尚未实现，生产必须使用受控网络出口和严格全局 Host Allowlist。

## 11. 已知限制

1. 无 OIDC/SSO、RBAC、RLS、组织/团队模型。
2. 无真实公司模型和真实 LLM Agent 凭据，未生成任何真实模型质量分数。
3. 未接入完整 Ragas、DeepEval、EvalScope、Inspect AI 插件。
4. Worker 尚未构建 JudgeProvider，Judge 连接测试已实现。
5. 未实现按 Run 的强并发配额、速率限制和完整审计日志。
6. 未实现 DNS pinning、对象存储 Artifact、SSE 和人工标注。
7. 本阶段不包含正式 React 前端、公开 Benchmark 和 Kubernetes。
