# 15 Phase 1B 后端实现说明

> 状态：已实现并通过真实 PostgreSQL/Redis/Celery E2E  
> 数据库事实源：PostgreSQL  
> 消息传输：Redis + Celery  
> 核心约束：Evaluation Runner 不依赖 FastAPI、SQLAlchemy、Celery 或 Redis

## 1. 模块边界

```text
domain
  ↑
protocols
  ↑
adapters/evaluators/judges/environments
  ↑
runner
  ↑
persistence + services + api + worker
```

实际目录：

- `src/evalhub/domain/`：DTO、状态、哈希和 Seed 派生。
- `src/evalhub/protocols/`：Adapter、Evaluator、Judge、Environment、Repository、Runtime 协议。
- `src/evalhub/runner/`：统一执行/评分/聚合引擎。
- `src/evalhub/persistence/`：SQLAlchemy 模型、数据库连接和 PostgreSQL Repository。
- `src/evalhub/services/`：API 与引擎之间的应用服务。
- `src/evalhub/api/`：认证、Schema、路由和错误映射。
- `src/evalhub/worker/`：Celery Task、Outbox Dispatcher、Recovery Scanner、Worker Runner 工厂。

API Route 不包含认领、执行、评分或 Outbox 算法。

## 2. PostgreSQL Schema

当前共有 27 张业务/基础设施表，加上 `alembic_version` 共 28 张表。

### 2.1 资产与冻结

- `projects`
- `datasets`
- `dataset_versions`
- `test_cases`
- `benchmarks`
- `benchmark_versions`
- `targets`
- `target_versions`
- `evaluators`
- `evaluator_versions`
- `judge_configs`

关键约束：

- 父资源与版本号唯一。
- 已存在资产版本不能被不同内容覆盖。
- DatasetVersion、BenchmarkVersion、TargetVersion 保存内容哈希。
- EvaluatorVersion 保存 `applies_to`、`required_capabilities`、`required_fields` 和配置。
- TargetVersion 凭据只允许 SecretRef。

### 2.2 Run 与执行

- `evaluation_runs`
- `run_spec_snapshots`
- `run_summaries`
- `trials`
- `attempts`
- `execution_results`
- `traces`
- `spans`
- `artifacts`
- `run_events`

关键约束：

- Trial 唯一键约束 Run + Case + Trial Index。
- Attempt 唯一键约束 Trial + Attempt Number。
- Attempt 同时保存 LeaseToken、过期时间和单调 FencingToken。
- ExecutionResult 每个 Trial 只允许一个内容版本。
- Trace/Span/Artifact 通过 ExecutionResult 关联。

### 2.3 评分

- `evaluation_batches`
- `evaluation_attempts`
- `evaluation_results`
- `scores`

关键约束：

- ExecutionResult 与评分结果独立存储。
- 每个 Trial 只有一个 MAIN batch。
- RESCORE batch 可多次追加，不覆盖 MAIN 或历史 RESCORE。
- 每个 EvaluationResult 对每个 Metric 只有一个 Score。

### 2.4 事务与消息

- `idempotency_keys`
- `outbox_events`

Run、Trial、RunSpecSnapshot、RunEvent、首批 OutboxEvent 和幂等记录在同一数据库事务内创建。

## 3. 数据库迁移

迁移链：

```text
b43ff59f2ba5  initial_phase1b_schema
  -> e5bf25ad8347  add_evaluation_batch_kind
  -> b78914a9568f  add_test_case_ordinal
  -> c4a1d2e8f903  add_evaluator_required_fields
```

当前 Head：

```text
c4a1d2e8f903
```

执行：

```bash
export EVALHUB_DATABASE_URL='postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub'
uv run alembic upgrade head
uv run alembic current
```

`tests/integration/test_migrations.py` 会删除测试库 public schema，并从空库迁移到 Head。

## 4. 事务边界

### 4.1 创建 Run

单事务内完成：

1. 校验 BenchmarkVersion 属于当前项目。
2. 读取冻结的 DatasetVersion/TestCase ID。
3. 写入 EvaluationRun 与 RunSpecSnapshot。
4. 写入全部 Trial。
5. 为每个 Trial 写入 EXECUTE_TRIAL OutboxEvent。
6. 写入 RunEvent 和幂等记录。

任一步失败都会整体回滚。

### 4.2 Claim

`claim_trial`/`claim_next_trial` 使用：

```sql
SELECT ... FROM trials JOIN evaluation_runs ...
FOR UPDATE OF trials SKIP LOCKED
```

并在同一事务内：

1. 将 Trial 从 `PENDING` 改为 `RUNNING`。
2. 计算 `attempt_no = max + 1`。
3. 计算 `fencing_token = max + 1`。
4. 写入唯一 Attempt 和 Lease。
5. 设置 `active_attempt_id`。

两个 Worker 同时认领同一 Trial 时，只有一个可以获得有效 Attempt。
不同 Trial 可以并发认领，共享 Run 行不会被错误纳入锁范围。

### 4.3 心跳与提交

心跳使用条件 UPDATE：

- Attempt ID 匹配。
- LeaseToken 匹配。
- FencingToken 匹配。
- Attempt 仍为 `RUNNING`。
- Lease 尚未过期。

ExecutionResult 提交再次校验相同条件。旧 Worker 即使恢复，也无法提交过期结果。

### 4.4 评分

MAIN batch 创建前锁定 Trial，并检查是否已有 MAIN batch。数据库部分唯一索引作为最终约束。

EvaluationResult 和 Score 在同一事务提交；禁止重复写入已有结果的 Batch。

Run Summary 使用 PostgreSQL `INSERT ... ON CONFLICT DO UPDATE` 原子 Upsert，多个 Worker 同时 finalize 最后一个 Trial 不会发生主键竞态。

## 5. Outbox 状态机

| 状态 | 含义 | 后续动作 |
|---|---|---|
| `READY` | 可投递 | Dispatcher 原子认领 |
| `PROCESSING` | Dispatcher 持有租约 | 成功改 `DISPATCHED`，失败退回 `READY` 或 `DEAD` |
| `DISPATCHED` | Celery 已接收 | Worker 仍必须通过 Trial Claim 保证唯一有效执行 |
| `DEAD` | 达到最大投递次数 | 人工排查/重新入队 |

关键机制：

- Dispatcher 使用 `FOR UPDATE SKIP LOCKED` 认领。
- 每个事件有独立 LeaseToken/过期时间。
- Dispatcher 在发送后、更新前崩溃，事件会在租约过期后重新投递。
- Redis 不可用时，已提交 Outbox 不丢失。
- 重复消息由 Trial 状态和 fencing 收敛，不产生第二个有效 Attempt/Score。

## 6. Worker 流程

### 6.1 EXECUTE_TRIAL

```text
Celery
  -> claim Trial
  -> 创建 Attempt/Lease/Fencing
  -> 初始化 Agent Environment
  -> 执行 Target
  -> 采集 ExecutionResult
  -> 原子提交 ExecutionResult
  -> Evaluator + Judge
  -> 原子提交 EvaluationBatch/Result/Score
  -> complete Claim
  -> finalize Run
```

### 6.2 SCORE_EXISTING

用于 Worker 已提交 ExecutionResult、但评分未完成的恢复：

- 不调用 Target。
- 查找或续用 MAIN batch。
- 执行 Evaluator。
- 提交 Score。
- 重新聚合 Run。

### 6.3 RESCORE_EXECUTION

- 只接收 Run ID、ExecutionResult ID 和 EvaluatorVersion ID。
- 不向 Redis 传黄金集或明文凭据。
- 追加 RESCORE batch。
- 不覆盖历史评分。

## 7. Recovery Scanner

`evalhub.worker.recovery` 周期扫描每个项目：

1. `recover_expired_attempts()`：Lease 过期 Attempt 标为 `LOST`，按是否存在 ExecutionResult 投递执行或评分补偿。
2. `recover_unscored_trials()`：已执行但无 MAIN batch 的 Trial 投递 `SCORE_EXISTING`。
3. `recover_orphan_pending_trials()`：无未完成 Outbox 的陈旧 PENDING Trial 重新投递。
4. `recover_expired_outbox()`：释放 Dispatcher 过期租约。

## 8. FastAPI API

统一前缀：`/api/v1`。

### Project

- `POST /projects`：Admin Token 创建项目并返回一次性 Project Token。
- `GET /projects/{project_id}`：项目信息。

### Dataset

- `POST /datasets`
- `GET /datasets`
- `POST /datasets/{dataset_id}/versions/import`：JSON、JSONL、CSV，或转让定价用例夹（ZIP / 多文件，含 manifest、case.json 和审计报告 PDF）。预期结果只写入评测上下文。
- `GET /datasets/{dataset_id}/versions`
- `POST /datasets/{dataset_id}/versions/{version_id}/publish`
- `GET /dataset-versions/{version_id}`
- `GET /dataset-versions/{version_id}/cases`

### Target

- `POST /targets`
- `GET /targets`
- `POST /targets/{target_id}/versions`
- `GET /targets/{target_id}/versions`
- `POST /targets/{target_id}/versions/{version_id}/publish`
- `POST /targets/{target_id}/versions/{version_id}/connection-tests`

### Benchmark / Evaluator / Judge

- `POST /benchmarks`
- `GET /benchmarks`
- `POST /benchmarks/{benchmark_id}/versions`
- `GET /benchmarks/{benchmark_id}/versions`
- `GET /evaluators`
- `POST /judge-configs`
- `POST /judge-configs/{config_id}/connection-tests`

### Run / Trial / Execution

- `POST /runs`
- `GET /runs`
- `GET /runs/{run_id}`
- `GET /runs/{run_id}/progress`
- `POST /runs/{run_id}/cancel`
- `GET /runs/{run_id}/trials`
- `GET /runs/{run_id}/trials/{trial_id}`
- `GET /runs/{run_id}/report`
- `POST /runs/{run_id}/rescore`
- `GET /execution-results/{execution_id}`
- `GET /execution-results/{execution_id}/trace`
- `GET /execution-results/{execution_id}/batches`
- `GET /evaluation-batches/{batch_id}`

### Experiment

- `GET /experiments/compare-runs`
- `GET /experiments/compare-batches`
- `GET /experiments/sample-diff`

OpenAPI：`http://127.0.0.1:58000/docs`

## 9. 认证与数据隔离

- 创建项目：`X-Admin-Token`。
- 项目接口：`Authorization: Bearer <project-token>`。
- 数据库只保存 Project Token 的 SHA-256，不保存明文。
- Repository 构造时绑定 `project_id`，资源读取和写入必须匹配项目。
- 项目 Token 与路径 Project ID 不一致返回 403。
- 隐藏的 `evaluationContext` 不通过 Dataset/TestCase 普通查询接口返回。
- 凭据只能通过 `env://` 或 `secret://` SecretRef 解析。

## 10. API 与核心引擎关系

- API 创建 Run 后只写数据库和 Outbox，不等待执行。
- Celery 消息只传 Project ID、Run ID、Trial ID、ExecutionResult ID、EvaluatorVersion ID。
- Worker 从 PostgreSQL 重建冻结 Runner。
- Celery Result Backend 被禁用，Redis 不承担正式账本。
- 最终状态、原始结果、评分和聚合报告都以 PostgreSQL 为准。

## 11. 取消语义

- QUEUED/RUNNING：允许取消。
- PENDING Trial：原子改为 `CANCELLED`。
- 已执行 Target 的 Worker：在提交结果前后检查 Run 状态，改为取消状态，不伪造业务成功。
- 外部 HTTP Target 若已发出请求，系统不能保证远端立即停止；API 不宣称外部调用被物理中断。
- 终止 Run：拒绝取消，返回 409。

## 12. 当前实现边界

- 模块化单体 API + 独立 Worker/Dispatcher/Recovery，不是微服务集群。
- PostgreSQL RLS、OIDC、SSO、审批流、人工标注队列未实现。
- 未实现 DNS pinning；依赖全局 Host Allowlist 和受控网络。
- Worker 尚未构造 JudgeProvider。
- 未实现按 Run 的严格并发配额；Celery 全局并发是当前主要限流。
- Agent Mock Environment 不是不可信代码沙箱。
