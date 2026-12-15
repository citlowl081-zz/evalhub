# EvalHub Development Handoff

2026-12-15 合并 origin/ljc（dfb6fa0）至 codex/rag-minimal-loop：冲突按远端，保留数据集驱动创建、打分标签与独立 RAG 路由。TEST_VERIFIED：前端 typecheck、lint、build（体积警告）、中文 locale 下 83 项测试通过；Task Gate 236 passed / 36 deselected。NOT_VERIFIED：未执行数据库迁移、PostgreSQL 或 E2E；提示词排序测试依赖 locale。

<!-- harness-meta
git_head: 31f4e168561418e5327c3a9e6f258796ddd75e83
worktree_fingerprint: 905f416502cce7ea9ce8125f1d89dc56ca50809968b550d24794d8316ac50d75
db_head: c8e1a4b72d09
last_verified_at: 2026-12-15T08:33:53.392389+00:00
-->

## 1. 项目目标

建设可私有化部署的 RAG、Agent、Agentic RAG 和通用 LLM 应用统一评测中台。

## 2. 当前阶段

Phase 1A、1B、1C、Phase 2、Phase 3 和 Phase 4 工作台软件实现已完成。

- Phase 2：`IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`
- Phase 3：`COMPLETED_WITH_LIMITATIONS`
- Phase 4：`NEEDS FIX`
- P4-GOLDEN-PATH-01-BE：`APPROVED`（技术负责人复核通过）
- P4-GOLDEN-PATH-01-FE：`READY_FOR_REVIEW`
- P4-GOLDEN-PATH-01-FIX-01：`READY_FOR_REVIEW`
- P4-F02：`NEEDS FIX`（原独立复核结论，补修待独立复核）
- P4-F02-FIX-01：`READY_FOR_REVIEW`

## 3. 当前任务与验收标准

### 2026-12-15 RAG-REAL-01 电气知识库接入 · IN_PROGRESS

- 入口 /electric-review，frontend/src/App.tsx、pages/{RagQuickRunPage,ElectricPage}.tsx、lib/electricScore{,.test}.ts。TEST_VERIFIED：npm run typecheck、lint、build（体积警告）、npm test 64 通过；浏览器核对入口及规则折叠，Node 复算本机 14 题主链观测 0/14，缺失不出分。MOCK_VERIFIED：证据组、Top K 和错版本。NOT_VERIFIED：未通过浏览器导入，未取得授权主链精排/送模或审批金标，代理匿名 401，不写库。

- 本机业务审核页 scripts/electric_review.html：`uv run python -m scripts.electric_review <题集> <新HTML路径> --page`。同文争议和退回题只可保存草稿；导出后仍须以原题集校验审核 JSON 和独立登记指纹。NOT_VERIFIED：代理匿名 401，缺少授权评测身份，无公司成绩。

- 正式检索成绩准备：scripts/electric_review.py 生成逐题审核单，electric_trace --live --review --review-hash 校验冻结版本并输出待独立复核的 assessment.json；tests/contract/test_electric_review.py。当前候选未审核，身份、实际索引版本及样本代表性未验证，不能发布。仅本地文件，不写库。

- 最新增量：scripts/electric_trace.py --live 对比、scripts/electric_kb.py 可选 K 与摘录、tests/contract/test_electric_trace.py；电气后端 app/eval_retrieval.py 和 tests/test_eval_retrieval.py 支持按需截取 500 字。MOCK_VERIFIED：5 项在线对比夹具、7 项代理测试通过。NOT_VERIFIED：58120 旧进程匿名 401，当前缺少普通评测身份，需批准摘录范围与只读性后启动新版代理。未调用真实检索、未写库，未验证浏览器。复跑见 docs/23-electric-kb-retrieval.md。

- TEST_VERIFIED：uv run python scripts/quality_gate.py --level task --task-id RAG-REAL-01 PASS（210 passed / 35 deselected / 8 warnings，Ragas ID 接口弃用）。git diff --check 通过。浏览器工具不允许 file URL，未实测展开。
- 最新 TEST_VERIFIED：scripts/electric_trace.py 与 scripts/electric_kb.py 共用内存诊断，命令见 docs/23-electric-kb-retrieval.md。真实摘录 6 条（3 段不同文本），候选题 14 条；本机 Run 9123f200-f100-468d-af3d-6cd0e0f8a437，14 个 Trace，Recall@3 1、Precision@3 1/3、MRR@3 0.75、NDCG@3 0.8155。Ragas ID Recall 1、Precision 1/3。所有首条含原文，7 条为同分副本。HTML 与 JSON 重渲染一致。未经业务审核，非线上成绩。
- TEST_VERIFIED：uv run pytest -q tests/contract/test_electric_trace.py tests/contract/test_electric_kb.py tests/contract/test_http_retrieval_observation.py 27 通过（先复现模块缺失、空白证据误判）；Ruff、architecture_check 通过。NOT_VERIFIED：浏览器交互、线上 RAGFlow、语义 Judge；本轮零写库，不运行 PostgreSQL、E2E、replay。下方为此前记录。

- 补充：确认 Chrome 所用 7001 为本机 electric-kb-frontend（szm@dc69537）。新增 eval-export.html、src/evalExport.ts、src/utils/evalExport.ts、scripts/evalExport.test.mjs，未改聊天页。TEST_VERIFIED：node --test scripts/evalExport.test.mjs 2 通过；tsc --noEmit 通过；隐藏浏览器核对表单。MOCK_VERIFIED：导出夹具经 EvalHub build_cases 生成未审核候选。NOT_VERIFIED：Chrome 未连接后台浏览器工具，未导出真实文档，未发起真实检索。

- TEST_VERIFIED：uv run python scripts/quality_gate.py --level task --task-id RAG-REAL-01 通过（201 passed / 35 deselected / 1 warning）；Ruff、架构与 git diff --check 通过。
- 追加 09:48：scripts/electric_kb.py 支持授权切片制题、去文件名和重复切片、提交快照；adapters/offline.py、application/provenance.py、services/evalhub.py、worker/factory.py 复用 OfflineResultAdapter；工作台 display / RunDetailPage 标注离线来源、文档版本、相似度和仅检索语义。电气后端 app/eval_retrieval.py 新增实测 Span、普通用户限制，58120 已重启，匿名 401。参见 docs/23-electric-kb-retrieval.md、KI-025。
- TEST_VERIFIED：uv run pytest -q tests/contract/test_electric_kb.py tests/integration/test_api.py::test_electric_replay_report 10 通过（隔离 PostgreSQL，含同快照两轮回放、报告及 Trace API）；电气后端 .venv/bin/python -m unittest discover -s tests -p test_eval_retrieval.py 6 通过。frontend npm run typecheck、npm test（59 通过）、npm run lint、npm run build 通过，构建包体警告。先复现缺 Trace、重复资产名、展示及权限错误后修复。
- MOCK_VERIFIED：独立临时 Compose（本地镜像只读挂载源码、临时 PostgreSQL/Redis、API、Dispatcher、Celery Worker）使用两条 HTTP 夹具，Run ac8540f2-c180-48f8-a878-76e46e1ddfcc COMPLETED，4 指标各 2 有效，隔离环境已移除。隐藏浏览器夹具检查文档版本、相似度 0、仅检索说明及 Trace 链接。不是业务实测。
- NOT_VERIFIED：常驻 58000 栈仍为旧镜像，未重启；尚无获准业务采集身份和可导入资料，未产生电气业务分数，未进行真实问答。未部署或提交。


- 追加：见 [本地检索诊断](docs/23-electric-kb-retrieval.md)。电气后端 szm@c18bd73 新增 app/eval_retrieval.py、tests/test_eval_retrieval.py；原 app/config.py 工作区改动未编辑。EvalHub 新增 scripts/electric_kb.py、tests/contract/test_electric_kb.py。未修改公司部署。
- TEST_VERIFIED：公司树接口仍为 502；数据库 SELECT 1 通过；本机 127.0.0.1:58120/catalog 无身份 401。MOCK_VERIFIED：电气后端 unittest 5 通过；EvalHub 13 项定向测试通过，含 HTTP 到 Runner 的版本不匹配测试。NOT_VERIFIED：缺业务身份，未取真实资料，未执行生产问答、正式 PostgreSQL 任务或工作台验收。仅本地候选诊断。

- SOURCE_VERIFIED：本地电气后端的 retrieval/search、retrieval/exact 仅返回占位消息。独立检索不等于正式问答上下文。完整后端启动时会清理百科、图谱构建任务，未对共享环境执行该操作。
- TEST_VERIFIED：EvalHub HTTP Adapter 配置了检索列表路径时，缺字段、null、空对象或字符串按映射错误处理；明确空数组保留为真实空检索。tests/contract/test_http_retrieval_observation.py 修复前 8 失败 1 通过，修复后 9 通过。
- NOT_VERIFIED：尚需确认获准的业务库和普通只读访问方式；未回放业务问题、未采集原文、未产生电气评测分数。原型报告仅为内置示例。

### 2026-12-15 RAG 客户原型 · READY_FOR_REVIEW

- 2026-12-14 本机验收。入口为 Vite `127.0.0.1:5173` →「客户演示 / RAG 客户演示 · 知识库问答」→「RAG 快速评测」。API `127.0.0.1:58000`、Worker、Dispatcher、Recovery、Redis 与 PostgreSQL 使用现有 Compose 容器和数据卷。Compose Web 本轮由本机 Vite 提供页面。
- 浏览器首轮 `2722d207-4d02-4930-bbd2-6e5a500e33a2` 为 `COMPLETED`（8 完成），但刚切到样本时曾看到旧 `PENDING` 行，无法下钻。先加入 `RunDetailPage.test.tsx` 回归并复现缺少「查看 Trace」，再令 `RunDetailPage.tsx` 按 Run 状态重新读取样本，并从最新样本列表按选中 ID 取记录。`RagQuickRunPage.tsx` 标明内置示例语料、BM25 召回 5 条候选、Top 3 评分与上下文、抽取式回答。
- `TEST_VERIFIED` 本机 Chromium 连接真实 API、Worker 和 PostgreSQL，从默认 RAG 基线发起新 Run `83b9cf28-3108-4235-b41f-c03b3184bec1`，报告自动更新为 `COMPLETED`，8 个 Trial 均保存执行结果。Recall@3 / Precision@3 / MRR / NDCG@3 分别为 0.875 / 0.292 / 0.875 / 0.875。32 项有效、28 项达标、4 项未达标。`refund-1` 的 `refund#1` 第一。`account-2` 的 `privacy#2`、`payment#1`、`service#2` 均未命中，四个 0 分都来自这一条样本。打开 Trace `f03b18d0-3209-4bd8-a880-1199478b1881` 并选中 `context_selection`，时间轴包含 `bm25`。自动化从准备资产到 Trace 约 4.3 秒。
- `TEST_VERIFIED` [演示手册](docs/handoffs/2026-12-15-rag-demo/演示手册.md)附启动命令、三分钟讲稿与备用路径。[离线 HTML](docs/handoffs/2026-12-15-rag-demo/EvalHub-RAG-客户演示.html)对应原始 Run `ddda7096-cf52-40a4-8af7-025b911a3cc6`。用 Chromium 离线模式通过本地文件打开，核对 Run 编号、四项指标、两条样本与 API 的真实数据一致，零 HTTP 请求。
- `TEST_VERIFIED` 前端 `npm run typecheck`、`npm test`（18 文件、58 项通过）、`npm run lint`、`npm run build` 通过。构建保留既有 chunk 体积警告。F-02 补修原独立复核结论与范围仍按下节记录。 `uv run python scripts/quality_gate.py --level task --task-id P4-RAG-CUSTOMER-DEMO` 6 项通过，含后端 183 passed / 34 deselected。`handoff_check` 与 `git diff --check` 通过。

### 2026-12-14 P4-F02-FIX-01 · READY_FOR_REVIEW

针对独立审查记录中的两项缺陷做最小修复：Runner 保留 Adapter 显式 `tool_calls_collected=false`；旧 `configurable-http` 且 `result_schema_version < 3` 的空工具记录，在 Agent 稳定性与 Trace 读取时按未知处理，不写回或篡改历史 ExecutionResult。兼容范围由运行所用 Adapter 类型限定；其他来源及非空旧 HTTP 工具证据保持原语义。未修改迁移、历史哈希、EvaluationBatch、Result 或 Score，也未改变 pass@k/pass^k。

- `TEST_VERIFIED`：先有失败复现。Runner 回归 `test_agent_repeated_trials_report_observed_stability` 验证显式 false 不被非空列表覆盖；PostgreSQL 回归 `test_legacy_http_empty_mapping_is_unknown_and_immutable` 验证 v2 HTTP 记录经过保存/读取后稳定性与 Trace 均为未知，哈希和账本行不变。
- `TEST_VERIFIED`：`uv run pytest -q -m postgres --tb=short`：30 passed，187 deselected。
- `TEST_VERIFIED`：`uv run pytest -q -m 'not postgres and not e2e' --tb=short`：183 passed，34 deselected；1 条既有 Ragas/langchain-community 弃用警告。Task Gate 再次执行相同非 PG/E2E 范围并通过。
- `TEST_VERIFIED`：`uv run ruff check .`、`uv run python scripts/architecture_check.py`、`git diff --check` 均通过。`uv run python scripts/quality_gate.py --level task` 首次因过期 HANDOFF 指纹失败；修正文档并刷新元数据后须再运行。
- `TEST_VERIFIED`：前端 `npm run typecheck`、`npm test`（18 files / 57 tests）、`npm run lint`、`npm run build` 均通过；build 保留既有大 chunk 警告。临时 lint 产物 `frontend/test-artifacts/p4-f02/check.cjs` 已删除，截图保留在被忽略目录。
- `MOCK_VERIFIED`：本地 Chromium 确定性 API 夹具检查正常值、实测零、缺失/错误、报告与分布；截图在 `frontend/test-artifacts/p4-f02/`。该检查不等价于 Compose 全链路。
- `NOT_VERIFIED`：未运行 Compose Web（当前 compose ps 无 web 服务）、API 路由与 Worker 全链路 E2E；未调用真实收费模型。PostgreSQL 集成测试使用正式配置的 PostgreSQL 测试库。
- 变更包含旧兼容读取与 Runner 标志修复、回归测试、工作台兼容文档、KI-019、LL-036、审查交接记录。未提交、推送、合并、部署或创建 PR。工作区快照以本文件 harness-meta 与最终 Git 指纹为准。


### 2026-12-14 P4-F02 · READY_FOR_REVIEW

TEST_VERIFIED：`uv run python scripts/quality_gate.py --level task` PASS，包含 `uv run pytest -q -m 'not postgres and not e2e'` 182 passed / 33 deselected（第三方弃用警告 1 条）；`uv run python scripts/handoff_check.py` PASS。旧聚合器仅对正延迟计算平均与 P95，无观测为 null；不反推历史零延迟。Trace 和稳定性共用 `observed_usage`，仅用逐次调用补充缺失的 Token/费用。

REPORTED：用户确认已审查 `codex/rag-minimal-loop@1976df55dc67af5e1ca53b6d97e0878c8798d120`，起始工作区干净，本轮按用户明确任务书实施。`CURRENT_TASK.md` 仍是上一轮 Agent 契约，未改写负责人审查记录。当前未提交快照见顶部 harness-meta；Phase 4 仍 NEEDS FIX。

SOURCE_VERIFIED：工具仅明确采集计数；Usage 逐字段保留 null 与 0，Token 总量指标要求输入输出齐备。历史零值保守处理，旧哈希校验及不可变账本保留，规则见 `docs/22-frontend-workspace.md`。无迁移、依赖、Demo 或 Registry；Runner 仅对实测评分耗时取 max 时兼容空值，未改 Trial/评分流程或 pass 规则。

- 后端 `src/evalhub/`：`domain/models.py`、`adapters/http.py`、`models/gateway.py`、`judges/openai_compatible.py`、`demos/{llm_agent,advanced_rag}.py`、`application/{agent_stability,agent_observability,trace_records}.py`、`aggregators/default.py`、`evaluators/{common,deepeval_adapter,ragas_adapter}.py`、`runner/engine.py`、`persistence/postgres.py`、`repositories/memory.py`。
- 测试 `tests/`：`contract/test_agent_external_adapters.py`、`integration/test_{postgres_repository,runner}.py`、`unit/test_{agent_observability,agent_phase3_protocol,llm_agent_loop,model_gateway_tools,trace_records}.py`。
- 前端 `frontend/src/`：`components/{TraceExplorer,AgentTelemetry.test}.tsx`（新增测试未跟踪，请纳入审查）、`pages/{RunDetailPage,RunDetailPage.test,TraceRecordsPage}.tsx`、`traces/TraceRecordView.tsx`。文档：本文件、工作台、KI-019、LL-036。
- TEST_VERIFIED：TDD 先复现缺失工具生成 `{"0":2}`、实测 0 消失、历史零误判；真实 PostgreSQL 首轮 3 失败 1 通过。`uv run pytest -q -m postgres` 最终 29 passed / 186 deselected，含独立 Repository 回读及 Agent 报告、Trace 服务输出。`uv run ruff check .`、`uv run python scripts/architecture_check.py`、`git diff --check` 通过。
- TEST_VERIFIED：`cd frontend` 下 `npm run typecheck`、`npm test`（18 文件 57 通过）、`npm run lint`、`npm run build` 通过，保留已有分包体积警告。
- MOCK_VERIFIED：本地 Chromium 使用确定性接口夹具，正常、零、缺失与错误、报告和分布五组检查；截图位于本地 `frontend/test-artifacts/p4-f02/{normal,zero,missing,report,stability}.png`，不纳入源码快照。
- NOT_VERIFIED：未跑真实浏览器至 Compose 全链路、未调用付费模型；旧版无证据零不可恢复。待技术负责人独立复核，无提交、推送、部署或 PR。

### 历史交接（以下非本轮状态）

当前任务：2026-12-14 用户批准的 RAG 最小闭环，分支 `codex/rag-minimal-loop`，基线 `main/c5e5c06`。仅本任务 CONDITIONAL PASS，待技术负责人独立审查；不更新 Phase 4 审查结论。`CURRENT_TASK.md` 仍记录上轮 Agent 任务。

SOURCE_VERIFIED：`rag_demo` 冻结 8 条匹配语料、无外部 Provider 的 advanced-rag、四项基线及七项扩展两个 BenchmarkVersion。共用 Runner，未改历史数据或迁移。数据库 Head `d4f8a1c63b20`。Docker Compose 直接构建遇到中文路径 gRPC header 错误，使用临时 ASCII 路径复制 Dockerfile 所需构建输入并执行 docker build；API/Worker 使用新镜像，Vite 5173 代理 58000。

TEST_VERIFIED：Playwright 新建项目、准备资产、提交、等待报告、打开通过和失败样本与 Trace。下列计数按 PostgreSQL scores 行统计，FAILED 为有效数值；每次 8 Trial、8 Trace，Target 执行失败、NOT_APPLICABLE、DATA_MISSING、EVALUATOR_ERROR 均为 0。

| Run ID | 类型及状态 | 有效 | PASSED | FAILED | JUDGE_ERROR |
|---|---|---:|---:|---:|---:|
| `d25c5d06-02dc-483e-a82d-3c69eeb4b33f` | 确定性 COMPLETED | 32 | 28 | 4 | 0 |
| `bc4359d8-1529-4a77-9120-2ec8a239539a` | MOCK_VERIFIED COMPLETED | 56 | 52 | 4 | 0 |
| `51af17ac-f7e9-4e4c-b1a4-344f620ce956` | MOCK_VERIFIED 非法 JSON，COMPLETED_WITH_ERRORS，8 Trial INCOMPLETE | 48 | 44 | 4 | 8 |

基线 DatasetVersion `28360e4a-14f2-4b91-943b-47b3de58f7ca`、TargetVersion `a2c1a9a1-f7a4-4cc1-b96a-1c8436a5fe8e`、BenchmarkVersion `a22b5185-63c9-4ff7-b571-24c37729aa96`。Recall@3/MRR/NDCG@3 均 0.875，Precision@3 约 0.292。refund-1 命中 refund#1；account-2 未命中，4 个真实零分。示例 Trace `105a7419-c15f-4bf8-8356-c18587e45f7a`。

MOCK_VERIFIED：3 个原生 Ragas 经平台 JudgeProvider 执行，正常 24 个有效结果。非法 JSON 仅影响 Context Precision，8 个 numeric_value 均 NULL，基线 32 个有效结果保留。临时私网与 Mock 环境仅供测试，结束后恢复。真实模型 BLOCKED，未调用收费模型。旧候选集限制见 KI-024。

TEST_VERIFIED：`npm run typecheck`、`npm test`（47）、`npm run lint`、`npm run build` 通过，Vite 大包警告。`uv run pytest -q -m 'not postgres and not e2e'` 161 通过、`-m postgres` 25 通过、`-m ragas tests/unit/test_ragas_native.py` 9 通过、`-m deepeval tests/unit/test_deepeval_adapter.py` 2 通过。单独运行 E2E Phase 1B、Phase 2、Worker Judge 共 3 通过；可选组计数不累加。`uv run ruff check .`、architecture_check、security_check、`uv lock --check`、`uv build` 通过。任务门禁命令 `uv run python scripts/quality_gate.py --level task`，结果见本地 quality-gate 报告。

以下为上一轮交接：`P4-GOLDEN-PATH-01-FE`，在空项目总览提供确定性 Agent Golden Path 前端入口。

本轮 follow-up：`P4-GOLDEN-PATH-01-FIX-01`，修正运行中报告请求时序、Agent
报告入口参数和项目切换竞态。只修改前端与相关文档，不修改后端协议、Runner、
Domain、Repository 或 API Route。

验收标准：

- Agent 协议、Tool Calling Agent Loop、外部 Target、DeepEval、
  确定性指标、故障注入、稳定性、数据集、失败归因和 API 完成。
- 历史 RAG/Agent 回归、PostgreSQL、Ragas、DeepEval 契约和容器 E2E 通过。
- 真实模型不可用时不伪造结果。
- 文档、Known Issues、Lessons Learned、HANDOFF 和 CURRENT_TASK 同步。

## 4. 已完成任务

- Agent 多轮消息、LLM/Tool/Step/Handoff/Trace/环境前后状态协议。
- Phase 2 ExecutionResult 哈希向后兼容。
- OpenAI-compatible Tool Calling Agent Loop 和工具 Schema 校验。
- 配置化步数、工具调用数、Token 预算、超时和结束原因。
- HTTP 黑盒/白盒、Python Function、Offline Execution 接入。
- DeepEval 4.3.7 可选插件：Task Completion、Tool Correctness、
  Argument Correctness、Step Efficiency、GEval。
- Goal、Policy、Tool/Step/Efficiency/Recovery 等确定性指标。
- Mock Tool 故障注入、响应丢失幂等和恢复测试。
- 多 Trial、pass@k、pass^k、工具/Token/延迟分布。
- 40 条 `UNREVIEWED_SYNTHETIC` Agent 候选集。
- Agent Trace Tree、稳定性、失败归因、兼容性、环境配置和报告 API。
- 无数据库结构变化，未覆盖历史评分数据。
- Phase 4 工作台、评测查看接口、分页修正和 Cursor 项目规则。
- 工作台导航、总览和 Trace Explorer 已按参考布局调整；示例轨迹与真实执行分开标记。
- 轨迹页改为任务、回复、步骤、时间轴和终态差异。未选择真实执行时，轨迹按测评任务所选流程展开。
- 测评流程目前有两套，都来自海关测评 demo：可比分析七步、附件解析对比。任务可以改选流程，轨迹跟着变。没有评分。
- 本地工作台改为用户名和密码登录。默认账号 admin，密码 admin。登录后直接进入默认项目，有名为「海关」的项目时优先进入它，右上角下拉框再切换。这不是企业 SSO。
- 工作台外壳改成深色侧栏和浅色内容区。登录、项目分类、会话和轨迹沿用同一套颜色。窄屏导航改成一行横滑，不再占满首屏。
- 进入项目后的首页是项目总览。标题和右上角项目下拉在同一行。上半是评估能力效果图，标明不是本次评分。左下是数据集预览，有条目时显示输入问题。右下是当前测评流程的全部步骤。完整轨迹在 Trace 分析。创建评测在左侧工作台。原先的「会话记录」就是已保存的评测任务，已从导航去掉，列表仍在「评测任务」。
- 模型配置页只按被测、评分两张管理表展示，没配过的表也会留着。向量和重排不再作为工作台分类。添加时在悬浮框里选择 OpenAI、Claude、智谱 GLM、通义 Qwen，并填写环境变量名、最大输出和温度。评分模型可以选择综合符合度、答案正确性、回答完整性或自定义提示词。提示词占位符只有 input、expected、output，返回字段是 score 和 reason。上下文窗口只显示为目录参考。明文密钥仍然拒绝。网关协议没有改。
- 创建评测先按智能体输入输出建任务。输入可以是一个问题、多轮消息或业务字段；评分可以看最终回复、工具与终态或结构化字段。样本对不上时不提交。示例流程默认不套用。Runner 没有改。
- 外部项目按同一条五步接入：选择接法、接口地址、鉴权、字段对照、登记。HTTP 会保存字段对照和 `env://` 密钥引用；本机地址改写为 `host.docker.internal`；登录页不能登记。OpenAI 兼容接法只绑定已有被测模型。换项目时复用这五步。Runner 没有改。
- 数据集页上方是数据集表，并显示项目合计条数。点开后，下方管理目录、解冻、添加和删除，右侧预览选中的一条。已发布版本可以解冻后再加数据；被评测基准引用时不能解冻或删除。普通预览仍不返回参考答案。
- 评测资产增加 Trace 记录。列表和详情读取已经保存的执行轨迹，按时间、输入、输出、观测和时间轴展示。未采集的 Token 保持为空。没有并入 Langfuse Runner 或上游。
- 用例预览展开输入字段、附件和评测字段名。字段名来自已保存的预期结果，数值仍只在评测查看侧。导入继续用固定规则，不交给模型改写。
- 转让定价测试集可以按文件夹或 ZIP 导入。manifest 指向的 case.json 和审计报告 PDF 会收成用例；预期结果不进入 Target 输入。
- `agent_demo` Workspace Bootstrap 使用 `create_agent_cases()` 的 6 条匹配脚本 Agent 用例，每 Case 1 Trial，复用 DatasetVersion、TargetVersion、BenchmarkVersion、Run、Worker、Outbox、Report 和 Trace。重复 Bootstrap 复用同名父资产并生成新冻结版本，不覆盖旧版本。
- 空项目总览新增“运行确定性 Agent 示例”入口。前端调用 `agent_demo` Bootstrap，使用返回的冻结版本 ID 和幂等键创建 Run，成功后跳转 Run 详情；按钮加载期间锁定，失败显示 Bootstrap、Run 或超时错误。

## 5. 正在进行

P4-GOLDEN-PATH-01-FE 实现完成，状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

P4-GOLDEN-PATH-01-FIX-01 实现完成，状态 `READY_FOR_REVIEW`。Run 详情只在
`COMPLETED` / `COMPLETED_WITH_ERRORS` 后请求报告，`QUEUED` / `RUNNING` 显示
“报告将在运行完成后生成”；Golden Path 通过通用 `?tab=agent` 参数首次打开 Agent
报告。Overview 的 Bootstrap 和 Run 创建返回后都会检查组件与项目是否仍有效，避免
旧流程导航。F-02 至 F-05 未开始。Phase 4 总体仍是 `NEEDS FIX`。

2026-12-14 模型配置页改成厂商预设。调用仍是现有 OpenAI-compatible Gateway，没有新增协议，也没有把 API Key 写入数据库或浏览器。

2026-12-14 数据集页改为分类卡片和悬停导入配置。随后导入解析增加了转让定价用例夹：ZIP 或多文件里的 manifest、case.json 和审计报告 PDF。预期结果只进评测上下文。没有把 Phase 4 写成已通过审查。

2026-12-14 Trace 记录。评测资产可以浏览已保存轨迹。现有项目还没有 ExecutionResult，列表显示「没有数据」。

## 6. 下一步

1. 等待技术负责人复核 `P4-GOLDEN-PATH-01-FE` 和 `P4-GOLDEN-PATH-01-FIX-01`。
2. 复核通过后再处理 F-02 至 F-05。
3. 提供公司 Chat、Judge、Embedding 和可选 Reranker 配置。
4. 2026-12-14 已在本机重建 Compose 镜像并启动服务。容器 E2E 尚未运行。
5. 不要自动进入 Phase 5。
6. EvalHub 自己的 Trace 记录已经接到已保存的 ExecutionResult。`langfusehub` 的用例接入、轨迹导入和失败回流仍未批准。不要把那边的 Runner、布尔分或 Langfuse 上游并进来。

## 7. 重要架构约束

- RAG、Agent 和 Agentic RAG 共用 Runner、Trial、ExecutionResult、
  EvaluationBatch、EvaluationResult 和 Score。
- TargetAdapter 不接收黄金答案、标准上下文和预期终态。
- ExecutionResult 提交后不可变；重新评分不调用 Target。
- Runner 独立读取环境终态，Target 自报终态不可信。
- 缺失可观测数据使用 `None`/`DATA_MISSING`，空列表表示已采集为空。
- DeepEval/Ragas 都是可选 Evaluator 插件，不进入 Domain/Runner 核心依赖。
- DeepEval Judge 调用必须经过平台 JudgeProvider 和 SecretRef。
- PostgreSQL 是事实源，Redis/Celery 不是账本。
- 同一 Trial 使用 PostgreSQL Advisory Slot，不使用进程内锁。

## 8. 环境与服务状态

2026-12-14 本机环境已拉起。本地 `main` 已跟踪 `origin/main`。工作台提交是 `7ea1f4f`。下面的运行状态仍不是 Quality Gate 结果。

- Python：`uv sync --group ragas --group deepeval` 已完成，虚拟环境在 `.venv`。`uv run evalhub --help` 可执行。
- 前端：`frontend` 下 `npm ci` 已完成。
- API：`http://127.0.0.1:58000`，`/api/v1/health` 返回 `{"status":"ok"}`；2026-12-14 已用当前源码重建 API/Worker/Dispatcher/Recovery 镜像。
- OpenAPI：`http://127.0.0.1:58000/docs`
- 工作台：`http://127.0.0.1:58080/` 返回 HTTP 200，当前包是 `index-LCnqeReY.js`。提示词页恢复原来的分表，每条标明所属项目。创建评测时，如果该项目这一类已有提示词和正在使用的打分模型，会自动带上。评测指标按 RAG、Agent 和通用分表，并有中文说明。Vite `http://127.0.0.1:5173` 仍是同一套源码。
- Compose：api、worker、dispatcher、recovery、postgres、redis 为 healthy；web 在运行。
- PostgreSQL：`127.0.0.1:55432`，库内 Alembic 版本 `c8e1a4b72d09`。
- Redis：容器内 `6379`。宿主机端口是 `127.0.0.1:56521`。Windows 保留 TCP `56321–56420`，默认宿主机端口 `56379` 无法绑定。本地未纳入版本库的 `compose.override.yaml` 只改宿主机端口。
- 本机另有 `python3.cmd`，供 Windows 上的项目 Hook 调用 `python3`。它不是产品代码。
- 未开启私网放行，未设置 Mock Judge Secret，未启动本地 Mock OpenAI。
- 本轮 `P4-GOLDEN-PATH-01-FIX-01` Task Gate 为 PASS，6 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED。容器 E2E 与真实模型验收没有重跑。

## 9. 数据库迁移版本

```text
c8e1a4b72d09
```

`c8e1a4b72d09` 给评分模型增加类别和正在使用标记，并增加项目级评测标准表。`d4f8a1c63b20` 为项目增加分类和本地登录会话。Phase 3 的评测负载仍使用既有 JSONB。

## 10. 启动命令

```bash
docker compose up -d --wait --no-build
```

本机若存在 `compose.override.yaml`，`docker compose` 会自动合并。当前覆盖只把 Redis 宿主机端口改为 `56521`。

构建：

```bash
docker build --progress=plain -t evalhub-phase3-test .
docker tag evalhub-phase3-test evalhub-api:latest
docker tag evalhub-phase3-test evalhub-worker:latest
docker tag evalhub-phase3-test evalhub-dispatcher:latest
docker tag evalhub-phase3-test evalhub-recovery:latest
docker compose up -d --wait --no-build --force-recreate api worker dispatcher recovery
```

## 11. 测试命令

```bash
uv sync --group ragas --group deepeval
uv run ruff check .
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
uv run pytest -q -m ragas tests/unit/test_ragas_native.py
uv run pytest -q -m deepeval tests/unit/test_deepeval_adapter.py
uv lock --check
uv build
```

容器 E2E：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e \
  tests/e2e/test_phase1b_e2e.py \
  tests/e2e/test_phase2_rag.py
```

Mock Judge E2E 需要临时开启私网和测试 Secret，测试后必须恢复默认：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
EVALHUB_MOCK_OPENAI_URL=http://127.0.0.1:59090 \
EVALHUB_PROVIDER_MOCK_URL=http://host.docker.internal:59090 \
  uv run pytest -q -m e2e tests/e2e/test_worker_judge_e2e.py
```

## 12. 最近验证结果

2026-12-11 工作区冻结轮次，只记录本轮实际执行的命令：

```text
cd frontend && npm run typecheck   passed
cd frontend && npm test            3 files, 11 passed
cd frontend && npm run lint        passed
cd frontend && npm run build       passed
生产包告警：dist/assets/index-DxrC6Z-M.js 2,298.02 kB，gzip 741.30 kB
```

本轮没有运行容器 E2E、真实模型验证、Phase Gate 或浏览器验收。

2026-12-11 P4-FIX-01 实际执行：

```text
uv run pytest -q tests/unit/test_security_policy.py
  9 passed
uv run pytest -q -m 'not postgres and not e2e'
  141 passed, 25 deselected, 1 warning
uv run pytest -q -m postgres
  22 passed, 144 deselected
```

```text
uv run ruff check .                              passed
uv run python scripts/architecture_check.py      PASS
uv run python scripts/security_check.py          PASS
uv run python scripts/quality_gate.py --level task
  2026-12-11T08:53:56Z PASS
  6 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED
  task_tests: 141 passed, 25 deselected, 1 warning
```

这不是 Phase Gate，也不是 Codex 对 F-01 的审查通过。
冻结轮次的前端检查和当时的 Task Gate 记录留在提交 `0e0b7e1`，不作为本次复跑。

2026-12-14 环境拉起，只记录本轮实际执行的命令：

```text
uv sync --group ragas --group deepeval          completed
cd frontend && npm ci                           completed
docker compose up -d --build --wait             failed
  Redis 宿主机端口 56379 落在 Windows 保留范围 56321-56420
docker compose up -d --wait                     completed after compose.override.yaml
curl http://127.0.0.1:58000/api/v1/health       {"status":"ok"}
curl http://127.0.0.1:58080/                    HTTP 200
uv run evalhub --help                           completed
uv run python scripts/handoff_check.py --update-meta
  git_head=unavailable
  db_head=a9d2e4f6b801
uv run python scripts/handoff_check.py          FAIL
  HANDOFF_GIT_BASE_INVALID
  currentHead empty
```

本轮没有运行 `scripts/quality_gate.py`、pytest、容器 E2E 或真实模型验证。
`handoff_check.py` 是手工执行，只核对交接元数据。它不是 Quality Gate，也不是 Hook 自动通过。

2026-12-14 交接刷新。这一会话只有问答和 `langfusehub` 阅读，没有源码改动，没有 Quality Gate。实际执行：

```text
uv run python scripts/handoff_check.py --update-meta
  git_head=unavailable
  worktree_fingerprint=09f92f510837ec9f7b91470d4c7faf79a9038369dc889294c7c011bc981cd608
  db_head=a9d2e4f6b801
  last_verified_at=2026-12-14T03:45:45.752370+00:00
uv run python scripts/handoff_check.py
  FAIL
  HANDOFF_GIT_BASE_INVALID
  currentHead empty
```

`git_head=unavailable` 时祖先校验仍然失败。这不是审查通过，也不是 Phase 5 的入口。

2026-12-14 接上已有远程之后：

```text
git fetch origin
  HEAD=58a620663d870e265b5d6c81f2056bf63cbee603
  main tracks origin/main
uv run python scripts/handoff_check.py --update-meta
uv run python scripts/handoff_check.py
  PASS
  git_head=58a620663d870e265b5d6c81f2056bf63cbee603
  db_head=a9d2e4f6b801
  last_verified_at=2026-12-14T04:41:28.739142+00:00
```

没有新提交，没有推送，没有运行 Quality Gate。

2026-12-14 轨迹页前端。没有改 Runner，没有进入 Phase 5。实际执行：

```text
cd frontend && npm test          4 files, 13 passed
cd frontend && npm run typecheck passed
cd frontend && npm run lint      passed
```

浏览器打开 Vite `http://127.0.0.1:5173/traces`，海关示例能切换失败步骤和重试步骤。随后 `docker compose up -d --build web` 重建了 web，并连带重建了 api。`http://127.0.0.1:58080/` 在重建完成后提供新页面。没有运行 `scripts/quality_gate.py`。

2026-12-14 测评流程。海关 demo 的七步可比分析和附件解析对比做成可选流程。创建任务时写入 `workflowId`，轨迹在没有真实执行时按该流程生成。实际执行：

```text
uv run pytest -q tests/unit/test_task_flows.py   3 passed
uv run ruff check 相关 Python 文件                 passed
cd frontend && npm test                           5 files, 14 passed
cd frontend && npm run typecheck                  passed
cd frontend && npm run lint                       passed
```

没有调用海关服务，没有真实模型，没有 Quality Gate。示例标题已改成「流程示例」，不再写成报关单。`docker compose up -d --build api web` 在构建后退出码为 0；随后本机 Docker 引擎停止，`http://127.0.0.1:58080` 暂时连不上。流程切换是在 Vite `http://127.0.0.1:5173/traces` 上核对的：可比分析七步与附件解析四步会互换，创建页任务名和步骤条跟着变。

2026-12-14 本地登录。入口改为用户名和密码，默认 admin / admin。登录会话存在 `operator_sessions`，项目增加 `category`。迁移 `d4f8a1c63b20`。已有项目令牌接口保持可用。实际执行：

```text
uv run ruff check 相关 Python 文件                         passed
uv run pytest -q tests/integration/test_api.py::test_workbench_login_opens_projects_by_category tests/integration/test_api.py::test_api_project_auth_pagination_and_hidden_context
                                                         2 passed
cd frontend && npm test                                 6 files, 15 passed
cd frontend && npm run typecheck                        passed
cd frontend && npm run lint                             passed
```

没有 Quality Gate，没有把这次登录写成企业 SSO。

2026-12-14 界面。对照 langfusehub 的工作台结构，把外壳改成深色侧栏、浅色纸面内容。登录页、项目分类、会话页和轨迹页在 Vite `http://127.0.0.1:5173` 上看过；窄屏 390px 下导航是一行，轨迹内容仍在首屏内。`cd frontend && npm run lint` passed。没有 Quality Gate。

2026-12-14 Qwen。项目「海关」登记了 OpenAI 兼容模型 `Qwen3.6-35B`，地址是公网 `http://113.128.201.101:8001/v1`，密钥引用 `env://EVALHUB_QWEN_API_KEY`。主机允许列表只加在未纳入版本库的 `compose.override.yaml`。内网 `172.16.0.61` 没有打开，平台私网开关仍是关闭。连接测试返回 `MODEL_HTTP_401`。公网模型和聊天接口都是 401，内网聊天接口是 502。这不是真实模型验收通过。

2026-12-14 总览收成一屏。标题与项目下拉对齐。上半是评估能力效果图，图上标明不是本次评分。左下是数据集预览，有用例时只显示输入问题。右下是当前流程的全部步骤。完整轨迹仍在 Trace 分析。在 Vite `http://127.0.0.1:5173` 上看过，总览本身不滚动。`cd frontend && npm run lint` passed。随后 `docker compose build web` 与 `docker compose up -d web` 退出码为 0。`curl.exe -s http://127.0.0.1:58080/` 返回 `index-COL3d7RM.js`。没有 Quality Gate，没有进入 Phase 5。

2026-12-14 管理表。数据集和模型配置从卡片改成表。数据集表可以点行预览、点导入打开抽屉。模型按被测、评分两张表排列，Qwen3.6-35B 在被测表。在 Vite `http://127.0.0.1:5173/datasets` 和 `/models` 上看过。`cd frontend && npx tsc -b --pretty false` 与 `npm run lint` passed。没有 Quality Gate，没有进入 Phase 5。

2026-12-14 登录后不再停留在项目选择页。有名为「海关」的项目时直接进入它，否则进入列表里的第一个。切换仍用右上角下拉框。`cd frontend && npm test -- src/projects/groupProjects.test.ts` 为 2 passed，`npm run lint` passed。打包页 `http://127.0.0.1:58080/` 登录后打开的是项目总览，项目是「海关 / 海关」。没有 Quality Gate，没有进入 Phase 5。

2026-12-14 数据集页去掉右侧管理栏。点一行打开「评测查看侧 · 参考答案与预期终态」，展示用例名、审核状态和参考内容，并标明不会发给被测系统。`cd frontend && npx tsc -b --pretty false` 与 `npm run lint` passed。打包页 `http://127.0.0.1:58080/datasets` 点「报关问答」打开的是这张评测查看。没有 Quality Gate，没有进入 Phase 5。

2026-12-15 项目「海关」的打分模型补上 Qwen3.6-27B。公网 `http://113.128.201.101:8000/v1`，模型名必须是 `Qwen3.6-27B`。RAG 与通用 LLM 新建并标为使用中，并发 8；Agent 沿用已有的「Qwen3.6-27B 评分」，同一公网地址，并发 4。密钥只在未跟踪的 `compose.override.yaml` 里，变量名 `EVALHUB_QWEN27_API_KEY`。内网 `172.16.0.61` 没有启用。三类提示词都写入「海关可比分析」。RAG 连接测试返回 `MODEL_STRUCTURED_OUTPUT_INVALID`：评分连接测试要求 32 token 内返回 `{"ok":true}`，这个模型会先消耗推理 token，不能当成真实模型验收。没有 Quality Gate，没有进入 Phase 5。

2026-12-15 「海关可比分析」改回上一版，仍只在 Agent。上一版按画像、财务、关联交易、行业分类、可比公司和报告打分。按收集五项重写的那一版已撤回。`cd frontend && npm test -- src/models/scorePrompts.test.ts` 为 3 passed。项目「海关」的 Agent 标准已写回这份提示词。没有 Quality Gate，没有进入 Phase 5。

2026-12-14 数据集页。列表按数据类别分组，类别可以沿用黄金集、候选集，也可以自己写。悬停卡片选择 RAG、Agent 或通用 LLM，并填写要接收的文件格式。JSON、JSONL、CSV 会导入；其他格式会标明暂不能解析。普通预览只显示输入，参考答案仍在评测查看侧。核对时在项目「海关」创建了「候选问答」和「报关问答」，并为前者导入了一条草稿样本。实际执行：

```text
cd frontend && npm test          8 files, 22 passed
cd frontend && npm run typecheck passed
cd frontend && npm run lint      passed
```

浏览器在 Vite `http://127.0.0.1:5173/datasets` 上看过分组、悬停配置、版本预览和评测查看侧。窄屏 390px 下卡片仍是两列。没有 Quality Gate，没有真实模型验收。

2026-12-14 转让定价测试集导入。`D:\工作\workspace\agent评测\dataset\datasets` 的 5 个用例可以按文件夹或 ZIP 导入。审计报告 PDF 放在 Target 输入里，财务报表等预期结果只留在评测上下文。虚构用例标成 `UNREVIEWED_SYNTHETIC`。实际执行：

```text
uv run ruff check 相关 Python 文件                         passed
uv run pytest -q tests/unit/test_dataset_files.py tests/unit/test_workspace_contracts.py
                                                         7 passed
cd frontend && npm run typecheck                        passed
cd frontend && npm run lint                             passed
```

用本地解释器读了真实目录，5 条用例都带上审计报告，黄金数字没有进入 Target 输入。当时 API 在 Docker 里，工作台要等 API 镜像重建后才能从页面导入。没有 Quality Gate。

2026-12-14 数据集展示。不使用智能体改写导入。预览列出查询、输入字段和附件文件名，评测字段只给名称。列表接口去掉审计报告正文。实际执行：

```text
uv run ruff check 相关 Python 文件                         passed
uv run pytest -q tests/unit/test_dataset_files.py tests/unit/test_workspace_contracts.py
                                                         8 passed
cd frontend && npm test                                 11 files, 27 passed
cd frontend && npm run typecheck                        passed
cd frontend && npm run lint                             passed
```

没有 Quality Gate。API 镜像是否已经带上这次列表改动，要看中断前的 Compose 构建有没有完成。

2026-12-14 交接元数据。工作区指纹与记录不一致，已按当前 Git 基线和工作区重新写入 harness-meta。没有运行 `scripts/quality_gate.py`。这次刷新不代替手工 Quality Gate，也不进入 Phase 5。

2026-12-14 交接指纹。过期提示来自 Stop Hook：它比对整份未提交改动。原先先问数据库再算指纹，慢查询期间文件一变，刚写上的指纹就过期。现在先问数据库，再算指纹。只有指纹过期时，Cursor Stop Hook 自己重写那四行元数据，不再为此再开一轮对话。缺章节或 Git 基线无效仍会提示。实际执行：

```text
uv run ruff check scripts/handoff_check.py .cursor/hooks/stop.py tests/harness/test_harness.py
                                                         passed
uv run pytest -q tests/harness/test_harness.py --basetemp .pytest-tmp
                                                         7 passed
```

没有 Quality Gate，没有进入 Phase 5。

2026-12-14 模型配置悬浮框。开发服务器已换成管理页，但 Compose web 仍是旧包，所以 `58080` 上看不到。实际执行：

```text
docker compose build web          exit 0
docker compose up -d web          web 容器已重建并启动
http://127.0.0.1:58080/assets/index-DyZX0glx.js
  含「添加模型」和「这里只管理已经配好的模型」
```

浏览器打开 `http://127.0.0.1:58080/models`，页面只列出已配置模型，名称和厂商参数在「添加模型」悬浮框里。同一会话较早的前端检查是 `cd frontend && npm test`（7 files, 19 passed）、`npm run typecheck` 与 `npm run lint`，均 passed。没有运行 `scripts/quality_gate.py`。这次只刷新交接记录，不代替手工 Quality Gate，也不进入 Phase 5。

2026-12-14 评分提示词。评分模型在悬浮框里选择综合符合度、答案正确性、回答完整性或自定义提示词。占位符只有 `{input}`、`{expected}`、`{output}`，返回字段是 `score` 和 `reason`。被测、向量和重排模型不显示提示词。评分配置列表返回 `promptTemplate`。实际执行：

```text
cd frontend && npm test          9 files, 25 passed
cd frontend && npm run typecheck passed
cd frontend && npm run lint      passed
```

在 Vite `http://127.0.0.1:5173/models` 打开添加框，默认提示词是综合符合度；改成答案正确性后正文跟着变；改成被测模型后提示词字段消失。随后重建 web，`http://127.0.0.1:58080/assets/index-COL3d7RM.js` 含「评分提示词」和「综合符合度」。`docker compose up -d web` 曾报容器名冲突，当前运行的 web 镜像已是这次构建。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 Trace 记录。评测资产新增列表和详情，读取 `traces` 与 ExecutionResult。没有新表，没有把 Langfuse 上游并进来。实际执行：

```text
uv run pytest -q tests/unit/test_trace_records.py
  2 passed
uv run pytest -q -m postgres tests/integration/test_postgres_repository.py::test_execution_commit_and_batch_append
  1 passed
uv run ruff check .
  passed
  先把 tests/unit/test_task_flows.py 里超长断言折行
uv run pytest -q -m "not postgres and not e2e" --basetemp tmp/pytest-basetemp
  153 passed, 26 deselected, 1 warning
cd frontend && npm test
  11 files, 27 passed
cd frontend && npm run typecheck
  passed
cd frontend && npm run lint
  passed
```

`scripts/quality_gate.py --level task` 第一次是 FAIL。原因有三项：那条超长断言、用户临时目录 `pytest-of-icej` 拒绝访问、以及门禁运行时工作区指纹变了。语法、安全和架构检查是 PASS。折行并改用仓库内 `tmp/pytest-basetemp` 之后，Ruff 和上述 pytest 通过。这不是 Phase Gate，也没有进入 Phase 5。

`docker compose up -d --build api` 完成后，`GET /api/v1/projects/{id}/traces` 对三个现有项目都返回 `total=0`。数据库里 `traces` 和 `execution_results` 都是 0。浏览器在 Vite `http://127.0.0.1:5173/trace-records` 看过：登录后进入「海关」，侧栏「Trace 记录」打开空列表；不存在的轨迹显示「资源不存在」；返回记录回到列表。窄屏 390px 下搜索框独占一行，导航仍是横滑。Compose 的 web 包还是旧页面，`58080` 上看不到这次列表。

2026-12-14 创建评测按智能体输入输出。默认不套用海关示例流程。样本输入和评分字段对不上时不提交。实际执行：

```text
cd frontend && npm test          12 files, 30 passed
cd frontend && npm run typecheck passed
cd frontend && npm run lint      passed
```

浏览器打开 Vite `http://127.0.0.1:5173/runs/new`，能看到发给智能体的三种输入和用来评分的三种输出。切换到多轮消息后说明改为 `targetInput.messages`；切换到最终回复后说明改为评分看最终文字。随后 `docker compose build web` 与 `docker compose up -d --no-deps web` 成功，`http://127.0.0.1:58080/assets/index-CcGoKIUk.js` 含「智能体接口」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 外部接入做成同一条五步，换项目只改地址和字段对照。登录页不能进入下一步。本机地址在确认页改写为 `host.docker.internal`，并带上私网开关和字段对照。没有点击登记，所以没有新建被测系统。实际执行：

```text
cd frontend && npm test -- --pool=forks --maxWorkers=1
  14 files, 40 passed
cd frontend && npm run typecheck
  passed
cd frontend && npx eslint src/targets/connectFlow.ts src/targets/ConnectWizard.tsx src/pages/TargetsPage.tsx src/pages/RunCreatePage.tsx
  passed
```

浏览器在 Vite `http://127.0.0.1:5173/targets` 走完五步。`http://localhost:3000/login` 停在接口地址并提示这是登录页。改成 `http://localhost:3000/api/chat` 后，套用业务字段，确认页预览含 `host.docker.internal`、`options.companyName` 和 `data.reply`。创建评测页有「接入流程」链接。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。Compose 的 `58080` 仍是旧包。

2026-12-14 创建评测在「一个问题」且 RAG 模式留空时，兼容性检查仍提交 `ragMode: null`，智能体检查接口拒绝多余字段，页面显示 request validation failed。现已改为只有检索评测才提交 `ragMode`。没有运行 `scripts/quality_gate.py`。

2026-12-14 新增 `customs-gateway` 被测系统（`src/evalhub/adapters/customs.py`）。Worker 每条用例按海关现有接口登录、建会话、读 SSE，回答写入输出，`agent_log` 写成 Trace、步骤和工具记录，海关会话编号写入 `external_trace_id`。账号和密码只收 `env://`/`secret://`。新增 `POST /dataset-executions`，整份数据集各跑一次，不挂指标。前端加了被测系统的「连接海关后台」和数据集的「送到海关」。`uv run pytest -q tests/unit/test_customs_gateway.py tests/unit/test_workspace_contracts.py` 为 7 passed，ruff 和 `npm run typecheck` 通过。本机直连 Gateway 跑一条，状态 SUCCEEDED，带 9 个步骤，属于 EXTERNAL_UNVALIDATED。api、worker、web 没有用新代码重建，Worker 里也还没有 `CUSTOMS_USERNAME`/`CUSTOMS_PASSWORD`，任务页整批没有跑过。没有运行 `scripts/quality_gate.py`。

同日补了「从海关导入」：Trace 记录页按钮，`GET /target-versions/{id}/customs-cases` 列出海关最近会话，`POST /customs-imports` 把一条会话放进「海关会话导入」数据集（AGENT，无参考答案），建一条单 Trial 任务。Worker 用同一个适配器读 `GET /api/agent/cases/{id}/messages`，不重新提问，输出带 `source: customs-import`。批量和导入都做了外层幂等。api 也要有 `CUSTOMS_USERNAME`/`CUSTOMS_PASSWORD`，未提交的 `compose.override.yaml` 已为 api 和 worker 透传这两个变量。`pytest` 11 passed，ruff、`architecture_check.py`、`npm run typecheck`、eslint 通过。重建时 Docker Desktop 崩溃（containerd SIGBUS）：Docker 数据盘 `D:\Docker\wsl\disk\docker_data.vhdx` 约 63 GB，D 盘剩余 0 GB。API 58000 当前不可用，新代码没有部署，页面没有在浏览器里验证。

同日 Docker 重建：旧数据盘已被替换，原镜像和 Postgres 卷（项目「海关」、数据集、运行记录）全部丢失。已停 Docker 和 WSL，把 `D:\Docker\wsl\disk` 移到 `E:\Docker\wsl\disk`，`%LOCALAPPDATA%\Docker\wsl\disk` 目录链接改指 E 盘。`docker compose up -d --build` 成功，7 个服务运行，`/api/v1/health` 返回 ok，admin/admin 能登录，58080 前端包含「从海关导入」「送到海关」「连接海关后台」「评测模块」（SOURCE_VERIFIED，按包内容检查，未在浏览器点击）。新库是空库，需重新建项目和海关连接。容器启动时 shell 里没有 `CUSTOMS_USERNAME`/`CUSTOMS_PASSWORD`，海关批量和导入尚不能跑。Quality Gate 未运行。

同日打通海关数据传输（真实海关本地后台 8888，非模型验收）：用本地 admin 账号重建 api/worker 后，经 EvalHub 接口新建项目「海关」（`ee2ce9fa-1553-40d7-bfca-63eaf2efa82c`）、连接「海关智能体」（target version `ccaa0526-…`）、数据集「海关批量冒烟」两条用例。批量 run `c77bb8b6-…` 两条 Trial 都 SUCCEEDED，海关会话 5852/5851，trace 17/9 个 span，`source: customs-run`。导入会话 5852 先后暴露两个缺陷并已修：一是 span 主键直接用海关日志 id，同一会话第二次入库主键冲突，改为平台生成 span id、日志 id 放 `attributes.logId`；二是同名「·执行记录」benchmark 第二次创建违反唯一约束返回 500，改为复用同名 benchmark 只加新版本。修后导入 run `26464d02-…` SUCCEEDED，17 个 span，`source: customs-import`，没有调用 `/chat`。这类 run 不配指标，summary `incompleteCount` 等于 Trial 数，所以状态是 `COMPLETED_WITH_ERRORS`（评测不完整，按约束不当成完成）。新增单测 `test_the_same_case_can_be_traced_twice`、Postgres 集成测试 `test_the_same_dataset_can_be_sent_to_customs_twice`；customs 相关单测 12 passed，`-m postgres tests/integration/test_api.py` 9 passed，ruff 通过。在新库里建了 `evalhub_test` 测试库。浏览器自动登录两次 401，页面没有在浏览器里验证。Quality Gate 未运行。

同日加了「点一下用 Qwen 打分」。重新评分可以带 `judgeConfigVersionId`：outbox payload、dispatcher、`rescore_execution_task`、`create_worker_runner` 和 `EvaluationRunner.rescore_execution` 都透传这一项，批次和每条结果记录实际使用的 Judge；不带时仍用运行配置里的 Judge。运行配置本身不改，不重新调用 Target，旧批次不覆盖。新增 `POST /runs/{id}/judge-scores`：按用例类型找使用中的打分模型和该类评测标准（可传 `standardId`），按模型版本加提示词复用或新建 Judge 配置，给每条已有执行结果排一个 `rubric_judge` 重新评分；`GET /runs/{id}/judge-scores` 返回每个 Trial 最新一个带 Judge 的批次的分数和理由。运行详情页新增「打分」页签，可选评测标准，点击后轮询到出分。评分提示词预设新增「回答质量（无标准答案）」。海关项目新库里登记了打分模型 Qwen3.6-27B（`http://113.128.201.101:8000/v1`，Agent 类，使用中），连接测试 PASSED；评测标准「回答质量（无标准答案）」。批量 run `c77bb8b6-…` 实测出分：q1 0.1（海关回了资料收集表，答非所问），q2 1.0。在 58080 浏览器里点「用打分模型评分」，导入 run `26464d02-…` 出分 0.1，理由显示正常。这是真实调用 Qwen 打分，不是对海关智能体的模型验收。测试：新增 `test_rescore_with_a_judge_records_that_judge_without_rerunning_target`，API 集成测试补了没配打分模型时的 422 提示；`tests/unit` 128 passed，`tests/integration/test_runner.py` 18 passed，`-m postgres tests/integration/test_api.py` 9 passed，ruff 通过，前端 typecheck、eslint、`scorePrompts`/`client` 测试 7 passed。之后把未评分的分数栏从「不适用」改成「—」，重建 web 时 `tsc` 报错，报错文件是 09:45 被其他人改动的 `frontend/src/pages/EvaluatorsPage.tsx`（不是本次改动），所以 web 镜像停在改「—」之前那版。Quality Gate 未运行。

2026-12-14 创建评测先选 RAG、通用 LLM 或 Agent。只把该模块的指标送去检查和提交。不兼容时写明指标名、缺少的能力和结果字段。校验错误会带上被拒绝的字段。`cd frontend && npx vitest run src/flows/runModules.test.ts src/api/client.test.ts` 为 7 passed，`npm run typecheck` passed。随后 `docker compose up -d --build web` 成功，`http://127.0.0.1:58080/assets/index-DtzTF-AJ.js` 含「评测模块」和「通用 LLM」。没有运行 `scripts/quality_gate.py`。

2026-12-14 模型分类。工作台模型配置去掉向量和重排，只留被测模型和评分模型。厂商目录里的向量模型预设一并去掉。已保存的被测模型仍在被测栏。网关里的向量和重排调用没有改。实际执行：

```text
cd frontend && npm test -- src/models/vendors.test.ts
                                                         5 passed
cd frontend && npm run lint                             passed
```

在 Vite `http://127.0.0.1:5173/models` 上看过：页面只有被测、评分两栏，项目「海关」的 Qwen3.6-35B 在被测栏。添加框的用途只有这两项；选被测模型时不出现评分提示词。没有重建 Compose web，没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 数据集管理。点开数据集后，下方管理目录、解冻、添加和删除，右侧预览选中的一条。已发布版本可以解冻后再加数据；被评测基准引用时拒绝解冻和删除。列表显示每一集的条数，页头显示项目合计。普通预览不返回参考答案。实际执行：

```text
uv run ruff check 相关 Python 文件                         passed
uv run pytest -q tests/unit/test_dataset_files.py
                                                         7 passed
uv run pytest -q tests/integration/test_api.py::test_dataset_unfreeze_adds_cases_and_reports_the_total
                                                         1 passed
cd frontend && npm test -- src/datasets/catalog.test.ts
                                                         3 passed
cd frontend && npx eslint src/pages/DatasetsPage.tsx     passed
docker compose up -d --build api                         exit 0
```

在 Vite `http://127.0.0.1:5173/datasets` 上看过：海关项目合计 6 条。报关问答这一版 5 条，版本上有「解冻」。点 ny-terminal 后右侧是该公司字段和审计报告文件名，没有金额。再点 hy-brake-hose，预览换成宁波海岳。随后 `docker compose up -d --build --no-deps web` 退出码为 0。`http://127.0.0.1:58080/` 现在返回 `index-Civl7vHp.js`，包内有「管理数据」「解冻」「目前共」，没有「向量模型」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 打分模型与评测标准分开。模型配置不再放被测模型，只留 RAG、LLM、Agent 三类打分模型。可以查看、修改、删除，并指定正在使用的一条，使用中的带标签。提示词和给分标准改到项目自己的「评测标准」。海关项目的 Agent 打分模型是 Qwen3.6-27B，当前为使用中；「海关可比分析」写在评测标准里，不写在模型上。实际执行：

```text
uv run pytest -q tests/unit/test_scoring_standards.py tests/unit/test_judge_errors.py tests/integration/test_api.py::test_scoring_models_can_be_selected_and_standards_stay_separate
                                                         9 passed
cd frontend && npm test -- src/models/scoringLanes.test.ts src/models/scorePrompts.test.ts src/models/vendors.test.ts
                                                         10 passed
cd frontend && npm run typecheck                        passed
docker compose up -d --build api worker web             exit 0
```

库内 Alembic 版本是 `c8e1a4b72d09`。打包页是 `index-75qDaG2V.js`，含「评测标准」和「使用中」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 新建数据集改为悬浮框。可以勾选 RAG、Agent、通用 LLM，以及 JSON、JSONL、CSV、ZIP，再选一个文件或整个文件夹。文件夹里的多个表格会合并导入，单独的 PDF 不会当成用例；PDF 仍要和 case.json 或 manifest.json 放在一起。表里的「导入」打开同一个框。导入失败时，刚创建的空数据集会删掉。右侧预览和下方的解冻、添加、删除仍在。实际执行：

```text
uv run pytest -q tests/unit/test_dataset_files.py --basetemp .pytest-tmp
                                                         8 passed
cd frontend && npx eslint src/pages/DatasetsPage.tsx src/datasets/DatasetSetupModal.tsx src/datasets/catalog.ts
                                                         passed
cd frontend && npx tsc --noEmit                          passed
cd frontend && npm test -- src/datasets/catalog.test.ts
                                                         4 passed
```

对运行中的 API 用一个 CSV、一个 JSON 和一个 PDF 做了导入，得到 2 条用例后删除了这次临时数据集，没有改报关问答和候选问答。在 Vite `http://127.0.0.1:5173/datasets` 打开了新建框和报关问答的导入框。随后 `docker compose up -d --build web` 退出码为 0。中间有一次 Docker 内存不足，重启 web 后页面恢复。`http://127.0.0.1:58080/` 现在返回 `index-C57CzuZx.js`，包内有「选择文件夹」和「解冻」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 数据集文件格式改为单选。单个文件必须是所选的 JSON、JSONL、CSV 或 ZIP。选择文件夹时，悬浮框会写出里面是 JSON、CSV 还是海关用例。列表增加「数据类型」，来自最新一版用例上的来源格式；空数据集是「未导入」，旧数据没有记录时是「未记录」。实际执行：

```text
uv run pytest -q tests/unit/test_dataset_files.py --basetemp .pytest-tmp
                                                         8 passed
cd frontend && npm test -- src/datasets/catalog.test.ts
                                                         5 passed
cd frontend && npx eslint 相关前端文件                    passed
cd frontend && npx tsc --noEmit                          passed
docker compose up -d --build api web                 exit 0
```

`http://127.0.0.1:58080/` 现在返回 `index-DsdqSX86.js`，包内有「数据类型」和「选择文件夹」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 点数据集后从右侧弹出参考答案和预期终态，页面不再预留预览栏。在 Vite `http://127.0.0.1:5173/datasets` 点开报关问答，弹出的是 `expected` 内容。随后 `docker compose up -d --build web` 退出码为 0。`http://127.0.0.1:58080/` 现在返回 `index-CnpHJ0VC.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-14 侧栏和页面「评测标准」改成「提示词管理」。评分模型仍在模型配置。在 Vite `http://127.0.0.1:5173/standards` 上看过：侧栏是提示词管理，Agent 下仍是「海关可比分析」，修改框标题是「修改提示词」。模型配置页指向「提示词管理」。第一次 `docker compose up -d --build web` 因 Docker EOF 失败，重试退出码为 0。`http://127.0.0.1:58080/` 现在返回 `index-B56rJooZ.js`，包内有「提示词管理」，没有「评测标准」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 评测指标按 RAG、Agent 和通用分表，每条有中文名称、分类和说明。没有中文说明的仍显示原名。在 Vite `http://127.0.0.1:5173/evaluators` 上看过海关项目：RAG 有召回率等，Agent 有任务完成、工具选择，通用有评分模型、精确匹配和 JSON 结构。实际执行：

```text
cd frontend && npm test -- src/evaluators/catalog.test.ts
                                                         3 passed
cd frontend && npm run typecheck                        passed
cd frontend && npx eslint src/evaluators/catalog.ts src/evaluators/catalog.test.ts src/pages/EvaluatorsPage.tsx
                                                         passed
```

前两次 `docker compose up -d --build web` 因页面类型错误失败。类型收紧后重试退出码为 0。`http://127.0.0.1:58080/` 现在返回 `index-Bryo5UoL.js`，包内有「召回率」和「任务完成」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 提示词管理改成一个系统一条。列表最前面是项目主键和打分时调用的模型。同一类再添加会返回 409。打分不再另选标准，发给模型的提示词最前面写项目主键、系统和打分模型。在 Vite `http://127.0.0.1:5173/standards` 上看过海关项目：Agent 一行是项目主键、Qwen3.6-27B 评分和「海关可比分析」。修改框最前面也是项目主键和打分模型。实际执行：

```text
uv run pytest -q tests/unit/test_scoring_standards.py tests/integration/test_api.py::test_scoring_models_can_be_selected_and_standards_stay_separate --basetemp .pytest-tmp
                                                         4 passed
cd frontend && npm test -- src/models/promptStandards.test.ts
                                                         1 passed
cd frontend && npm run typecheck                        passed
```

第一次 `docker compose up -d --build api web` 因 Docker EOF 失败，重试退出码为 0。`http://127.0.0.1:58080/` 现在返回 `index-BwW-dDfM.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 提示词页改回原来的 RAG、LLM、Agent 分表，只在每条前面加上所属项目。发给模型的提示词正文不再加项目主键。创建评测时，如果这一类已有一条提示词和正在使用的打分模型，任务会自动带上它们。在 Vite `http://127.0.0.1:5173/standards` 上看过：Agent 提示词第一列是「海关」，名称仍是「海关可比分析」。实际执行：

```text
uv run pytest -q tests/unit/test_scoring_standards.py --basetemp .pytest-tmp
                                                         3 passed
cd frontend && npm run typecheck                        passed
```

Postgres 集成测试当时连不上 55432，跳过了。`docker compose up -d --build api web` 退出码为 0。`http://127.0.0.1:58080/` 现在返回 `index-LCnqeReY.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 海关专用接口去掉，测评统一从「创建测评」开始。删掉 `POST /dataset-executions`、`GET /target-versions/{id}/customs-cases`、`POST /customs-imports` 及对应服务方法、Schema、前端 client 函数、「送到海关」「从海关导入」弹窗。`customs-gateway` 适配器保留，只是被测系统的一种。`POST /runs` 现在 `datasetVersionId` 与 `benchmarkVersionId` 二选一：只给数据集时，`start_run` 复用或新建「数据集 {id8}·自动」Benchmark（无指标，每条一次），再走原 `create_run`；打分沿用 `create_run` 里已有的自动挂载（该类有提示词和使用中的打分模型时带上 `rubric_judge` 和 Judge）。创建页主路径只有任务名称、数据集、被测系统，并提示跑完用哪个模型和提示词打分；Benchmark、评测模块、接口契约、并发、超时收进「高级选项」。数据集表的按钮改成「去测评」，跳到创建页并预选数据集。详情页「打分」页签在运行中每 3 秒刷新。浏览器 58080 实测：从「去测评」进入，选海关智能体，run `1c51068f-…` COMPLETED 2/2，Qwen3.6-27B 自动给出 q1、q2 分数和理由（都是 0，提示词「海关可比分析」按转让定价六环节评分，与这两条问题不对题）。这是真实调用 Qwen 打分，不是海关智能体的模型验收。`test_api.py` 的海关用例改为 `test_a_run_can_start_from_a_dataset_without_a_benchmark`（含二者都不给 422、同数据集复用 Benchmark、配好模型后自动挂 Judge）。`-m postgres tests/integration/test_api.py` 9 passed，`tests/unit`+`test_runner.py` 147 passed，ruff、前端 typecheck、eslint、vitest 49 passed。宿主机连 55432 一度被断开，`docker restart evalhub-postgres-1` 后恢复。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

同日「评测任务」改名「测评流水线」，挪到侧栏「工作台」，单独的「创建评测」页去掉。流水线页右上角「创建测评」打开悬浮框（`RunCreateForm`，数据集和被测系统左右两栏，取消/开始测评在底部）。`/runs/new` 跳到 `/runs?create=1`，数据集页「去测评」带 `datasetId` 打开同一个悬浮框。详情页标题改为「测评详情」。前端 typecheck、eslint 通过，`docker compose up -d --build --no-deps web` 后在 58080 看过悬浮框。没有运行 `scripts/quality_gate.py`。

同日测评流水线管理。新增只读 `GET /runs/board`（`EvalHubService.run_board`）：每条测评带类别（按用例类型 AGENT/RAG/LLM）、数据集名与版本、被测系统名、是否挂 Judge、平均分与已评分条数、创建/结束时间和用时；支持 `lane`、`status`（可逗号多选）、`q`、`order=asc|desc`，并返回各类别和各状态计数。平均分只算有分数的 Trial，没有分数为 null。`evaluation_runs.started_at` 从未写入，用时按创建到结束计算（含排队）。前端流水线页：状态计数卡、类别页签、搜索、最新/最早排序、取消、再跑一次（按原 spec 新建 run，会重新调用被测系统）、重新打分。board 断言加在 `test_a_run_can_start_from_a_dataset_without_a_benchmark`，1 passed；ruff、typecheck、eslint 通过。部署时 Docker 引擎崩溃重启，构建缓存里的 evalhub wheel 损坏（`Invalid Wheel-Version`），`docker builder prune --filter type=exec.cachemount` 后重建成功，58080 返回 200。没有运行 `scripts/quality_gate.py`。

同日测评流水线管理。新增只读 `GET /runs/board`（`EvalHubService.run_board`）：每条测评带类别（按用例类型 AGENT/RAG/LLM）、数据集名与版本、被测系统名、是否挂 Judge、平均分与已评分条数、创建/结束时间和用时；支持 `lane`、`status`（可逗号多选）、`q`、`order=asc|desc`，并返回各类别和各状态计数。平均分只算有分数的 Trial，没有分数为 null。`evaluation_runs.started_at` 从未写入，用时按创建到结束计算（含排队）。前端流水线页：状态计数卡（全部/进行中/已完成/需要关注/已取消，可点选筛选）、类别页签、搜索、最新/最早排序、取消、再跑一次（按原 spec 重新建 run，会重新调用被测系统）、重新打分。`test_a_run_can_start_from_a_dataset_without_a_benchmark` 补了 board 断言，1 passed；ruff、typecheck、eslint 通过。部署时 Docker 引擎崩溃重启，构建缓存里的 evalhub wheel 损坏（`Invalid Wheel-Version`），已 `docker builder prune --filter type=exec.cachemount` 后重建。没有运行 `scripts/quality_gate.py`。

## 13. 当前已知问题

- 公司真实 Chat/Judge/Embedding/Reranker 凭据缺失。
- 真实 LLM Agent Tool Calling 未完成公司模型验收。
- DeepEval Judge 指标未完成真实模型稳定性/成本验证。
- 40 条 Agent 用例是合成候选，不是公司业务黄金集。
- 真实 RAG 黄金集仍待业务专家审核。
- DNS pinning、SSO/RBAC/RLS、对象存储和正式前端未实现。

详见 `docs/engineering/KNOWN_ISSUES.md`。

## 14. 阻塞项

真实模型验收 BLOCKED。当前缺少：

```text
EVALHUB_REAL_CHAT_MODEL
EVALHUB_REAL_JUDGE_MODEL
EVALHUB_REAL_MODEL_BASE_URL
EVALHUB_REAL_MODEL_API_KEY
```

Embedding 和 Reranker 配置是可选项，缺失只跳过对应能力，不阻塞非依赖任务。

真实模型验收仍然 BLOCKED。2026-12-14 工作台已提交到本地 `main`：`7ea1f4f`，交接记录是 `ecd75e5`。推送到 `https://github.com/citlowl081-zz/evalhub` 时被项目 Hook 拦住，远程 `main` 仍停在 `58a6206`。

## 15. 最近 Git 基线

当前开发分支为 `wz`，Golden Path 前端实现提交：

```text
1348e12
feat(web): add deterministic agent golden-path entry
```

`P4-GOLDEN-PATH-01-FIX-01` 前端修复提交：

```text
657d7dd
fix(web): gate reports until run completion
```

合并前复审修复提交：

```text
54a7271
fix(web): prevent stale golden-path bootstrap reuse
```

`wz` 从本地 `main` 的 `44187b4` 创建；第一个任务契约提交为 `6b560ac`。本地
`main` 仍停留在 `44187b4`，比 `origin/main` 多 6 个提交。`wz` 未推送远程。
`compose.override.yaml`、`python3.cmd` 和 `qwen27-chat.json` 只留在本机，没有
提交。没有进入 Phase 5。

## 16. 重要变更文件

- `src/evalhub/domain/models.py`
- `src/evalhub/runner/engine.py`
- `src/evalhub/demos/llm_agent.py`
- `src/evalhub/demos/agent.py`
- `src/evalhub/environments/mock.py`
- `src/evalhub/evaluators/agent.py`
- `src/evalhub/evaluators/deepeval_adapter.py`
- `src/evalhub/application/agent_stability.py`
- `src/evalhub/application/agent_attribution.py`
- `src/evalhub/application/agent_observability.py`
- `src/evalhub/adapters/http.py`
- `src/evalhub/adapters/offline.py`
- `src/evalhub/api/routes.py`
- `src/evalhub/services/evalhub.py`
- `src/evalhub/worker/factory.py`
- `data/agent_candidate.jsonl`
- `scripts/generate_agent_candidate_dataset.py`
- `scripts/verify_real_models.py`
- `docs/20-agent-evaluation-implementation.md`
- `docs/21-agent-experiment-and-validation.md`
- `docs/adr/ADR-008-agent-observability-and-evidence-first-failure-attribution.md`

## 17. 下一会话恢复说明

先读取：

1. `AGENTS.md`
2. `GOALS.md`
3. `CURRENT_TASK.md`
4. `HANDOFF.md`
5. `docs/engineering/KNOWN_ISSUES.md`
6. `docs/engineering/LESSONS_LEARNED.md`
7. `docs/20-agent-evaluation-implementation.md`
8. `docs/21-agent-experiment-and-validation.md`

然后执行：

```bash
docker compose ps
uv run python scripts/quality_gate.py --level task
```

不得把 Mock Judge、脚本 Agent 或 deterministic fixture 表述为真实模型结果。
Phase 4 工作台已经实现。不要自动进入 Phase 5。
本地 `main` 跟踪 `origin/main`，HEAD 从 `7ea1f4f` 起包含这次工作台。后续提交推到 `https://github.com/citlowl081-zz/evalhub`。不要提交 `compose.override.yaml`、`python3.cmd` 和 `qwen27-chat.json`。
手工 Quality Gate 仍需单独运行；Stop Hook 不能代替它。
`langfusehub` 的上游导入仍未开始。EvalHub 自己的 Trace 记录目录已经可以浏览已保存轨迹。当前审查任务为 `P4-GOLDEN-PATH-01-FE`，状态 `READY_FOR_REVIEW`；随后修复任务 `P4-GOLDEN-PATH-01-FIX-01` 同样为 `READY_FOR_REVIEW`。
## P4-RAG-REAL-02 · 2026-12-15 · IN_PROGRESS

兼容性复核：保留分阶段上下文映射；仅检索 HTTP Run 需要排名路径。SecretRef 不预填。验证：前端 typecheck/test/lint/build，后端 Task Gate（不含 PostgreSQL/E2E）。

复核增量：独立检索探针登记；显式选择仅检索；缺失 items 映射不记零分。GET 只检查 HTTP，不代表 POST 已验证。单题、正式报告导出、隔离 PostgreSQL 和浏览器彩排尚未验收。

基线 main 31f4e16。数据集直建检索方案、分页完整性保护。仅隔离测试，未授权真实回放入库，未获审核题库。尚无 A/B 级 Run，不能作为业务成绩。见 docs/23-electric-kb-retrieval.md。

### 2026-12-15 电气 Top 3 实施（main 31f4e16 工作区）

SOURCE_VERIFIED：复用知识库登记、数据集直建、HTTP Adapter 与 RAG 评分匹配，增加试检索与报告核对。TEST_VERIFIED：tests/unit/test_kb_review.py 两项通过。NOT_VERIFIED：运行中 API 未包含新路由，需在允许的窗口更新 API 和 Worker；缺少业务授权、获批留存项目和逐条确认的标准，本机三份 trace 均为 local.bm25。未签发成绩。参见 docs/23-electric-kb-retrieval.md。

MOCK_VERIFIED：Chromium 用拦截测试响应验证已登记知识库试检索、报告展开第二名命中、有效分母与异常排除，截图 `.evalhub/electric/mock-preview.png`、`mock-report.png`。未执行真实创建任务、账本回放或 Trace 原文核验。TEST_VERIFIED：Task Gate 通过；前端首次运行 87/88，promptStandards 排序受 locale 影响，复测见 `.evalhub/electric/kb-ui2.log`。

2026-12-15 连接器：SOURCE_VERIFIED 7001 使用 chat/completions/stream，独立代理使用 catalog、retrieve。TEST_VERIFIED 宿主机与 API/Worker 均可达目录，未授权 HTTP 401；项目限制和目录单测通过。NOT_VERIFIED 缺普通用户授权、明确的独立项目绑定和人工批准题目；未产生真实 Run，禁止展示模拟分数。

2026-12-15 Chrome 5173：SOURCE_VERIFIED 原选中海关项目。增加项目和知识库名称搜索、电气项目试检索入口，切换项目重置详情。5186 单题已核对两条切片；正式批量仍待人工审核。

2026-12-15 TEST_VERIFIED：独立电气项目 WPS-14 本地诊断，Run d6fa3424-da34-4bc2-8a6b-0fca82791c2c，服务层建单，真实 Worker + PostgreSQL 14/14 有效，14 Trace、56 项数值；严格 0/14，副本候选 6/14，不作正式验收。原始检索与报告逐条核对通过。报告增加分母、结论、未命中过滤。本地资料仅保存在忽略目录。

2026-12-15 电气项目联动：SOURCE_VERIFIED 两条 WPS-14 均为检索模式，14 条有效、严格命中 0；流水线与报告复用项目内报告，区分缺采和真实零分。TEST_VERIFIED 命中率分母测试通过。NOT_VERIFIED 电气项目 Provider 数 0，无内部模型地址、白名单与授权原文；未启用语义打分。

### 2026-12-15 电气检索 V2

TEST_VERIFIED：真实独立检索 a133a255-b2a8-4005-8859-982939253a64，逐题比对原始排序与报告，9/21，2 个副本待核。浏览器报告 → Trace → Q01 450 ms。NOT_VERIFIED：证据未审，Q15 摘录仅见封面，非聊天主链或正式验收。

### 2026-12-15 V3 场景诊断

34 题 8 场景，候选未审，排除 V2 封面题。场景只从冻结数据集读取，报告按问题和证据联合匹配，失败与未采集不计入有效分母。

### 2026-12-15 轨迹与页面布局

SOURCE_VERIFIED：以轨迹返回的 runId 关联项目报告，唯一 traceId 匹配后展示标准和召回，原始轨迹独立展开。去除固定高度并重置跨页滚动。历史未采集内容不可恢复。

### 电气检索诊断与步骤 IO

单步 ragflow.retrieval 在缺失原始载荷时按同一轨迹显示报告来源。仅检索报告增加未命中分类、指标与适用性。独立复算不覆盖历史评分。

TEST_VERIFIED：V4 独立 Ragas ID 上下文精确率 0.216667、召回率 0.48（50 题）；页面按相同 ID 集合定义动态复算，独立于历史评分记录。

### 2026-12-15 检索审查整改（main 31f4e16，未提交）
TEST_VERIFIED：旧代码新增六例失败，修复后检索专项 14 通过；后端单元/契约/harness 233 通过，独立临时 PostgreSQL 集成 54 通过。评分按连续名次、去重证据及可判定定位计算。报告批量读取、稳定 ID 关联，去掉前端 ID 复算；固定提示词排序，前端四项纳入 task 及以上门禁。NOT_VERIFIED：KI-026 历史重评、业务黄金集、公司模型、完整 E2E 和规模验收。保留原有工作区改动与独立审核结论。
