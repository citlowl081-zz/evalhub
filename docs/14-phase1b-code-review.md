# 14 Phase 1B 代码评审记录

> 日期：2026-12-10  
> 范围：Phase 1A 核心引擎复核、Phase 1B PostgreSQL/API/Worker/Docker Compose  
> 结论：修复阻断项后，Phase 1B 后端闭环可用于下一轮真实模型和专项评测接入评审

## 1. 评审方法

本轮评审不只依赖上一阶段总结，实际执行了以下检查：

- 阅读 `AGENTS.md`、README、docs/01-13、`src/evalhub`、`tests`、迁移、Compose 和依赖锁。
- 重新运行核心测试、PostgreSQL 测试、容器化 E2E、Ruff、`uv lock --check` 和 `uv build`。
- 对 Target 数据边界、ExecutionResult 不可变、评分分账、Outbox、Lease/Fencing、取消、认证和出站 HTTP 做了失败路径审查。
- 在真实 PostgreSQL、Redis、Celery、FastAPI 上执行故障注入，不以 Mock 结果替代基础设施验证。

## 2. 阻断问题与修复

| 严重级别 | 问题 | 影响 | 修复 |
|---|---|---|---|
| Critical | Claim 查询的 `FOR UPDATE` 同时锁住共享 Run 行 | 并发认领不同 Trial 时被 `SKIP LOCKED` 跳过，依赖 30 秒 orphan recovery 才能完成 | 改为 `FOR UPDATE OF trials SKIP LOCKED`，只锁 Trial；新增并发回归测试 |
| High | Run Summary 先查后插，并发 finalize 会主键冲突 | 最后一个 Trial 的任务可能抛 `IntegrityError` | 改为 PostgreSQL 原子 Upsert；新增并发保存测试 |
| High | TargetVersion 的 `allowed_hosts` 可覆盖全局允许清单 | 项目用户可扩大 Worker 出站目标范围，绕过环境级 SSRF 控制 | 新增 `effective_allowed_hosts()`，全局清单是上界，Target 配置只能收窄 |
| High | `adapterConfig`/Judge 参数可写入明文 `api_key`、`Authorization` 等字段 | 密钥可能进入 PostgreSQL、Run Snapshot 或 Trace | 新增递归 `reject_inline_secrets()`，只允许 `*_ref`/`*Ref` SecretRef |
| High | 已完成或失败的 Run 仍可被取消并改成 `CANCELLED` | 破坏历史账本和聚合状态 | 新增 `StateConflictError`；仅 `QUEUED`/`RUNNING` 可取消，终止状态返回 409 |
| High | EvaluatorVersion 缺少 `required_fields` | 无法冻结评测器输入契约，API 无法声明指标所需数据 | 新增领域字段、内置指标声明、PG 列和迁移 `c4a1d2e8f903` |
| Medium | `compare-batches`/`sample-diff` 对未知批次可返回 500 或空结果 | API 错误协议不一致，可能掩盖调用错误 | 统一返回 404；新增 API 回归测试 |
| Medium | 缺少 Judge 连接测试端点 | 无法在不创建 Run 的情况下验证 Judge 网络、SecretRef 和 Schema | 新增 `POST /judge-configs/{id}/connection-tests`，未配置时明确返回 `NOT_CONFIGURED` |
| Environment | `docker compose build` 在本机 Compose v5/Buildx 会话层失败 | 无法直接使用 Compose Bake | 使用同一 Dockerfile 的 `docker build` 成功；Compose 运行态用已构建镜像验证，详见 docs/16 |

## 3. Phase 1A 复核结论

以下关键契约在代码和测试中成立：

1. `TargetInput` 与 `EvaluationContext` 分离；Target 请求只接收 TargetInput 和版本化 Target 配置。
2. Runner 不向 TargetAdapter 提供黄金答案、标准上下文或预期终态。
3. Dataset/Benchmark/Target 使用内容哈希校验，篡改已存在版本会被拒绝。
4. ExecutionResult 与 EvaluationBatch/EvaluationResult/Score 独立持久化。
5. 重新评分只读取 ExecutionResult，不重新调用 Target，不覆盖 MAIN batch。
6. RAG 与 Agent 使用同一个 `EvaluationRunner`、同一 Repository 协议和同一结果模型。
7. 空检索结果与未采集检索上下文分别映射为真实零分和 `DATA_MISSING`。
8. Agent 业务失败、Target 异常、平台异常、Evaluator 错误和 Judge 错误使用不同状态。
9. Agent 环境快照以 Runner 读取的可信环境终态为准，Target 自报快照不能覆盖。
10. Lease 过期后的旧 Worker 提交会被 fencing 校验拒绝。

## 4. 核心协议变更

### 4.1 EvaluatorVersion

新增：

```python
required_fields: set[str] = Field(default_factory=set)
```

内置指标声明示例：

- RAG 检索指标：`execution.retrieval.items`、`case.evaluationContext.expected.evidence`
- Agent 终态指标：`execution.environmentSnapshot.state`、`case.evaluationContext.expected.completionChecks`
- Tool 指标：`execution.toolCalls`、`case.evaluationContext.expected.toolExpectation`
- 通用指标：`execution.output`、`case.evaluationContext.expected`

该字段随 EvaluatorVersion 持久化，既有数据库通过迁移回填内置指标。

### 4.2 取消状态

新增 `StateConflictError`。取消规则：

- `QUEUED`、`RUNNING`：允许取消。
- `CANCELLED`：幂等返回 0。
- `COMPLETED`、`COMPLETED_WITH_ERRORS`、`INCOMPLETE`、`FAILED`：HTTP 409。

### 4.3 安全辅助边界

- `effective_allowed_hosts(configured, global)`：禁止扩张全局允许清单。
- `reject_inline_secrets(value)`：拒绝常见明文凭据字段，允许 SecretRef。

## 5. 新增回归测试

- 全局 Target 允许清单不能被 TargetVersion 扩大。
- 锁住共享 Run 行时，仍可认领未锁定的 Trial；同一 Trial 并发认领仍只有一个成功。
- 多个 Worker 并发保存同一 Run Summary 时保持幂等。
- Target 配置和 Judge generationParams 中的明文密钥被拒绝，`max_tokens`、`secret_ref` 不误伤。
- Evaluator API 返回 `requiredFields`。
- 未知评分批次对比和样本差异返回统一 404。
- 完成状态 Run 取消返回 409 且状态保持不变。
- Judge 未配置时连接测试返回 `NOT_CONFIGURED`。
- Alembic 从空库迁移到 `c4a1d2e8f903`。

## 6. 验证结果

最终非 E2E 测试：

```text
58 passed, 1 deselected
```

PostgreSQL 标记测试：

```text
12 passed
```

容器化 RAG + Agent E2E：

```text
1 passed
```

Ruff、`uv lock --check`、`uv build` 均通过。

## 7. 尚未解决的风险

1. DNS 校验与实际连接之间仍有 TOCTOU 窗口；未实现 DNS pinning。生产必须依赖全局允许清单和受控网络边界。
2. 项目级隔离由 Repository 查询条件和 Token 校验实现，尚未使用 PostgreSQL RLS。
3. 认证是开发期 Admin Token + Project Bearer Token，不是 OIDC/SSO。
4. `maxConcurrency` 已冻结并受 Celery Worker 并发上限约束，但没有按 Run 实现严格配额。
5. Worker 尚未构建 JudgeProvider；Judge 连接测试和非法 JSON 错误路径已实现，完整 Judge 指标 Worker 编排在后续阶段接入。
6. 真实公司模型服务、真实 LLM Agent、Ragas/DeepEval 插件化仍未接入。
7. Recovery scanner 的 orphan 判定默认等待 30 秒；故障安全但恢复延迟偏高。
8. 未实现 Artifact 对象存储、速率限制、完整审计和密钥轮换。

## 8. 评审结论

Phase 1B 的阻断级正确性和安全问题已修复，真实 PostgreSQL/Redis/Celery E2E 与故障注入均有可复核证据。当前代码适合进入下一轮架构评审和真实 RAG/Agent 接入，不应直接作为生产多租户平台发布。
