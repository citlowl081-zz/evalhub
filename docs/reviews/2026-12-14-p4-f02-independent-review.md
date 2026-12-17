# P4-F02 独立复核

- 日期 2026-12-14（Asia/Shanghai）。结论 `NEEDS FIX`，签发 `P4-F02-FIX-01`，P4-F04 待本补修复核通过后签发。
- 受审分支 `codex/rag-minimal-loop`，HEAD `1976df55dc67af5e1ca53b6d97e0878c8798d120`，审查前 `handoff_check` PASS，指纹 `3f8a396f6c0e5b424cd482b66a0c9ee39eb0e837ad18174022d4eadb0855d17d`，数据库迁移头 `d4f8a1c63b20`。
- 审查范围为该 HEAD 上的 34 项工作区改动及相关存量调用链。纳入未跟踪的 `frontend/src/components/AgentTelemetry.test.tsx`（SHA-256 `e7113d8dc71dcd34c32f1afcd280bbf841720be01fdc17f561b2a9109c682133`）。登记审查文档前的 `git diff --binary HEAD` SHA-256 为 `aa2834bf696e0b13270a6c6b28c47fec16f8ba8c2890437cde58460bb53b5b46`。审查后登记的文档与 Handoff 元数据属于行政变更，以上指纹仍绑定实际受审快照。
- `CURRENT_TASK.md` 仍为 `P4-GOLDEN-PATH-01-FE`；本次实际审查范围由本轮用户任务书、`AGENTS.md`、`GOALS.md`、`HANDOFF.md` 的 P4-F02 小节、KI-019 和 Phase 4 审查记录确定。

## 阻塞发现

### 1. 旧 HTTP 数据凭配置生成的采集标志仍被当成实测零

- 触发点为基线 `src/evalhub/adapters/http.py:223–233`。旧 `configurable-http` 只要配置 `toolCalls` 路径就写 `toolCallsCollected=true`。返回缺字段、`null` 或确实返回 `[]` 时都可能落成相同的 `toolCalls=[]` 与 `true`。
- 当前 `src/evalhub/domain/models.py:895` 将其计为 0。`application/agent_observability.py:104` 原样返回采集标志，`application/agent_stability.py:165` 计入零桶。`RunSummary.from_storage()` 清除旧缓存零桶后，`services/evalhub.py:979` 仍会从原始记录重新得到零桶。
- `TEST_VERIFIED` 独立复现使用隔离的 PostgreSQL 测试库和冻结的旧 HTTP 映射，植入计算了旧哈希的 v2 JSONB fixture。读出后历史哈希、`null/5/null` 的 Usage 和 JSONB 原样断言通过。最终 `(collection.toolCalls, toolCallCountDistribution)` 实际是 `(true, {"0": 1})`，期望未知和空分布。单个独立复现失败。
- 最小永久回归应覆盖真实 PostgreSQL 历史 v2、旧 HTTP 目标和配置有路径但响应字段缺失的 fixture。在 Agent Trace 和实时稳定性断言未知及无零桶，验证老哈希与行数据原样保留。补新 v3 显式空列表可读成 0 的对照。旧 HTTP 真空和漏采集无法区分时，使用冻结来源或可信证据限定降级范围，保留有独立采集证据的旧记录。

### 2. Runner 会覆盖采集方显式的 `false`

- `src/evalhub/runner/engine.py:188–189` 中只要列表非空就把 `tool_calls_collected` 设为 `True`。若 Adapter 或离线重放提供部分记录并明确标记 `False`，最终使用部分数量冒充完整观测。
- `TEST_VERIFIED` 从现有 `test_agent_repeated_trials_report_observed_stability` 派生定向复现。Adapter 每次返回一条记录和 `false`，固定有效试验三次。回读实际得到 `(True, {"1": 3})`，期望 `(False, {})`。单个独立复现失败。
- 最小永久回归使用现有 Runner 测试夹具，断言最终 ExecutionResult、Agent Trace 和分布尊重 `false`，并确认 `true + []`、正常非空调用与已有有效 Trial 的 pass 指标。

## 证据与边界

| 标签 | 来源与结果 |
| --- | --- |
| `REPORTED` | 实施交接记录 Task Gate PASS、PostgreSQL 29 项、非 PostgreSQL/非 E2E 182 项、前端 57 项及 typecheck/lint/build PASS。 |
| `SOURCE_VERIFIED` | 新 HTTP 的工具字段按实际响应判断，Collector 和 JSONB 保存链路透传。Usage 逐字段优先用顶层值，逐次调用只补缺失 Token/费用，显式 0 不被覆盖，目标延迟不由 LLM 调用相加。稳定性只统计有效 Trial 的非空观测，pass@k/pass^k 公式和 Runner 重试流程在该 diff 内未变。没有历史账本更新或迁移。 |
| `TEST_VERIFIED` | 独立运行 `uv run pytest -q -m postgres --tb=short`，29 passed / 186 deselected。现有遥测回读覆盖新数据，独立旧 HTTP fixture 见发现 1。 |
| `TEST_VERIFIED` | 独立运行 `uv run pytest -q -m 'not postgres and not e2e' --tb=short`，182 passed / 33 deselected，含旧 v1 哈希、有效试验与评分重试、确定性 RAG/Agent 回归。定向附加的显式 `false` 复现见发现 2。 |
| `MOCK_VERIFIED` | 独立运行 `cd frontend && npm test -- --run src/components/AgentTelemetry.test.tsx src/pages/RunDetailPage.test.tsx`，2 文件 13 passed，覆盖零值、缺失、不适用与执行错误。实施方 Chromium 正常、零值、缺失、报告、分布截图使用接口夹具，为 `REPORTED` 的浏览器夹具证据。 |
| `NOT_VERIFIED` | 本轮独立审查未跑 Compose Web→API→Worker→PostgreSQL 全链路，未测真实模型。 |
