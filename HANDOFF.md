# EvalHub Development Handoff

2026-12-17 `ljc`：先把本地未提交改动备份到分支 `backup/ljc-local-20261217` 和 stash，再提交为 `6a8a5f7`，然后合并 `origin/ljc` 的 41 个提交（到 `1c971f7`）。12 个冲突文件逐个处理。Agent 评测相关文件本地没有改动，按远端原样合入，解决冲突时没有改动。前端保留本地按项目类型分流：Agent 项目保留「评测报告」导航、`/reports` 和 Trace「记录 / 分析」切换，RAG 项目跳到测评流水线；远端删除的 `ReportsPage.tsx` 已从本地恢复。同时保留远端的页面懒加载、移动端导航抽屉、项目搜索和「知识库」叫法。评分车道函数统一用远端的 `scoringLanesForPlatform`。后端保留本地的打分修复（执行失败不评分、提示词大括号校验）。电气适配器以远端为准（`kb_ids` 绑定、独占会话确认、`local_doc_id` 和 `document_version` 对齐证据），并把本地的分步 Trace 移进去：登录、新建会话、绑定知识库、知识问答各自计时，失败时保留已走步骤和 ERROR。本地 `tests/unit/test_electric_kb.py` 随远端删除，相关断言并入 `tests/unit/test_electric_adapter.py`。TEST_VERIFIED：前端 typecheck、lint、build 通过（包体警告），vitest 175 项中 173 项通过；另 2 项是 `session.test.tsx`，Node 26 自带 `localStorage` 遮住了 jsdom，用 `--no-experimental-webstorage` 单独运行通过，和合并无关。离线 pytest（排除 postgres、e2e）343 项通过（需 `PYTHONUTF8=1`，basetemp 放在仓库外），ruff 通过。worker 内用合并后代码真实问「出差住宿标准是多少？」：现有 dianqi 被测系统 `1400a7e2` 缺 `kb_ids`，报 ELECTRIC_CONFIG；临时补上三个本地库 ID 后，四步 Trace 都有记录，但知识问答报 ELECTRIC_RETRIEVAL_SHAPE（片段没有文档版本）。dianqi 被测系统要发布新版本，补 `kb_ids` 和 `document_version` 才能继续跑。还没有重启 api/worker，也没有重新构建 58080 前端，没有推送。没有运行 PostgreSQL、E2E 或 `scripts/quality_gate.py`。

2026-12-16 `codex/rag-evaluation`：合并 `origin/ljc` 最新提交 `c39b6de`（Benchmark 总览、用例网格、Trace 整批分析、Run 进度和实验对比通用化），冲突已解决并保留我们的项目分类、按钮反馈、知识库检索报告和完整诊断能力；状态 `READY_FOR_REVIEW`。未新增迁移、依赖或数据库表，未改写历史数据。

2026-12-16 `codex/rag-evaluation`：完成当前项目类型全页统一作用域：知识库项目只显示 RAG/知识库数据与配置，Agent 项目只显示 Agent 数据与配置，通用 LLM 同理；Trace 分页接口增加 `lane` 过滤，历史 `Agent Demo` 归一为 `AGENT`；修复取消运行、模型连接测试、候选集/兼容性结果等按钮无可见反馈的问题；状态 `READY_FOR_REVIEW`。未新增迁移、依赖或数据库表，未改写历史数据。

2026-12-16 `codex/rag-evaluation`：修复 `PL-0009` 66 题复检概览漏显示指标的问题；通用 Run 报告补回逐题 `metricResults`，页面恢复 KPI、热力图、各指标总体/状态、综合分析和分析助手；状态 `READY_FOR_REVIEW`。未新增迁移、依赖或数据库表，未改写历史评分数据。

2026-12-16 `codex/rag-evaluation`：完成被测系统规范命名与同一系统多版本发布、类型化版本对比、自动完整诊断报告和可复用诊断 Skill；状态 `READY_FOR_REVIEW`。实现提交 `c3b6ade`、`2fa586f`、`4e01813`、`6c0d125`；主库迁移 `c8e1a4b72d09`，无新增迁移、依赖或数据库表。

2026-12-16 `codex/rag-evaluation`：恢复“评测指标”独立页面和导航项（`/evaluators`），保留“评测方案”命名与旧“评测报告 / Trace 分析”重定向，并重构“实验对比”的 A/B 自动配对、固定条件摘要、中文不可比原因、指标差异和逐题对比；状态 `READY_FOR_REVIEW`。实现提交 `2bd2b5f`，主库迁移 `c8e1a4b72d09`，无新增迁移、依赖或后端变更。

2026-12-16 `codex/rag-evaluation`：完成工作台导航收敛、全局项目顶栏、移动端导航抽屉和评测方案双栏布局，删除重复的“评测报告 / 评测指标 / Trace 分析”页面并保留旧 URL 重定向；状态 `READY_FOR_REVIEW`。实现提交 `415074e`，主库迁移 `c8e1a4b72d09`，无新增迁移。

2026-12-16 `codex/rag-evaluation`：完成 Modular RAG 本地桥接、三个 MCP Skill 与原生阶段 Trace 接入，修复通用评测 Trace/用例输入输出和检索证据展示，以及历史 EvaluatorVersion 集合顺序兼容。状态 `READY_FOR_REVIEW`。实现提交 `194940f`、`d42e416`、`328cd9e`；主库迁移 `c8e1a4b72d09`，无新增迁移。

2026-12-16 `codex/rag-evaluation`：完成 Qwen3.6-27B 三类打分模型配置、电气知识库 `electric-kb` 真实接入、共享知识库报告展示，以及截图项目的历史 Phase 4 数据兼容修复；状态 `READY_FOR_REVIEW`。代码提交 `0ffecf6`、`47bed8c`、`70002a0`，主库迁移 `c8e1a4b72d09`，无新增迁移。

2026-12-15 合并 origin/ljc（dfb6fa0）至 codex/rag-minimal-loop：冲突按远端，保留数据集驱动创建、打分标签与独立 RAG 路由。TEST_VERIFIED：前端 typecheck、lint、build（体积警告）、中文 locale 下 83 项测试通过；Task Gate 236 passed / 36 deselected。NOT_VERIFIED：未执行数据库迁移、PostgreSQL 或 E2E；提示词排序测试依赖 locale。

<!-- harness-meta
git_head: 6a8a5f74d6cd2f6db63a3633538501195629a5e1
worktree_fingerprint: 9d5cfeb73d4d7f1fde300e208b28c9b74fa7c404940740682f4e9dd688fe93d3
db_head: c8e1a4b72d09
last_verified_at: 2026-12-17T03:37:17.521563+00:00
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
- 2026-12-16 模型配置与电气知识库 RAG 接入：`READY_FOR_REVIEW`
- 2026-12-16 Modular RAG Skill Trace 与通用评测证据展示：`READY_FOR_REVIEW`
- 2026-12-16 工作台界面收敛与交互优化：`READY_FOR_REVIEW`
- 2026-12-16 评测指标恢复与实验对比重构：`READY_FOR_REVIEW`
- 2026-12-16 系统版本对比与完整诊断报告：`READY_FOR_REVIEW`
- 2026-12-16 项目类型统一作用域与按钮交互修复：`READY_FOR_REVIEW`

## 3. 当前任务与验收标准

### 2026-12-16 合并 ljc 最新提交 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`：先在提交 `5ff7a54` 保存我们的最新代码，再合并 `origin/ljc` 的 `c39b6de`；未推送、未创建 PR，未新增数据库迁移、依赖或表。
- `SOURCE_VERIFIED` 冲突处理：合并冲突集中在 `HANDOFF.md`、`App.tsx`、`evaluators/catalog.ts`、`BenchmarksPage.tsx`、`ExperimentsPage.tsx/test`、`OverviewPage.tsx`、`RunDetailPage.tsx`、`RunsPage.tsx`、`LaneReport.tsx`、`styles.css` 和 `evalhub.py`；删除的旧 `ReportsPage/TracePage` 冲突按新路由决策处理，保留我们的 `ReportsPage` 删除，并将 `ljc` 的新 Trace 整批分析保留在 `/trace-records/analysis`。
- `SOURCE_VERIFIED` 新能力接入：`BenchmarksPage` 使用新的 Benchmark 总览/版本/成绩单/创建弹窗，并重新套用当前项目类型过滤、评测方案中文命名、指标版本去重、共享指标和已发布被测版本选择；`ExperimentsPage` 使用 `ljc` 的因素表、指标名单和逐用例对比，同时保留自动配对、规范标题、旧 URL 参数兼容、Trace 和完整诊断入口；`LaneReport/RunDetailPage` 接入 `CaseGrid` 与 `RunProgress` 同时保留我们的 `KnowledgeReview`。
- `SOURCE_VERIFIED` 后端合并：保留类型化 `compare_runs`、诊断报告、逐题 `metricResults`、最新评分和 Run 详情，并补入 `ljc` 的 `benchmark_overview`、`comparison_factors`、`leftMetrics/rightMetrics`、`run_trace_analysis`、`GET /benchmarks/overview`、`GET /runs/{id}/trace-analysis` 和海关阶段表。
- `SOURCE_VERIFIED` 路由兼容：`/reports` 仍重定向 `/runs`，`/reports/:runId` 复用现有 Run 详情，`/traces` 重定向 `/trace-records`，Trace 记录页提供 `/trace-records/analysis` 的“整批分析”入口；旧 `/runs/new/rag` 的非知识库项目保护保持不变。
- `SOURCE_VERIFIED` 集成修复：`trace_analysis.py` 在 Usage 可空时不再加总 `None`；实验对比自动配对只使用已完成运行，排除 `CANCELLED`；Benchmark 创建页按当前项目锁定类型并只列适用的数据集、指标和被测版本；所有合入页面继续只展示当前项目类型。
- `TEST_VERIFIED`：`npm run typecheck`、`npm run lint`、`npm test -- --run`（54 个测试文件 / 170 项）、`npm run build` 通过（保留既有大包体积警告）；`uv run pytest -q -m 'not postgres and not e2e'` 通过 `335 passed / 38 deselected`；`uv run pytest -q -m postgres` 通过 `34 passed / 339 deselected`；`uv run ruff check .` 通过。
- `SOURCE_VERIFIED` 真实 API/浏览器：`benchmarks/overview` 返回 6 个方案，`runs/{id}/trace-analysis` 返回 66 个用例结果，`compare-runs` 同时返回完整判定与 `factors/leftMetrics/rightMetrics`；评测方案、实验对比、Trace 整批分析、Run 报告和 `/reports/:runId` 兼容路径均已在知识库项目浏览器核对，Agent 项目的评测方案/实验对比/Trace 整批分析也保持 Agent-only。
- `NOT_VERIFIED`：未执行独立屏幕阅读器 / axe 自动化，未推送远端；无交付阻塞，等待技术负责人独立复核。

### 2026-12-16 项目类型统一作用域与按钮交互修复 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`；未新增迁移、依赖或数据库表，未改写历史 Dataset、Run、Trace 或评分数据；未推送、未创建 PR。
- `SOURCE_VERIFIED`：统一以 `projectPlatform(session.category)` 为唯一项目作用域，归一为 `RAG`、`AGENT`、`LLM`；修正 `Agent Demo` 历史分类返回 `AGENT DEMO` 导致接口 `query.lane` 校验失败的问题。未分类项目保留跨类型入口，已分类项目在总览、流水线、数据集、被测系统、评测方案、评测指标、模型配置、提示词管理、Trace 记录、实验对比和创建表单中只显示当前类型。
- `SOURCE_VERIFIED`：数据集、目标、方案、指标、模型、提示词与创建表单按当前类型过滤；共享指标仍纳入当前类型；评测方案、被测系统接入向导、内置示例和评估器创建只允许当前类型；旧 `/runs/new/rag` 在非知识库项目下重定向到流水线。
- `SOURCE_VERIFIED`：`GET /projects/{projectId}/traces` 增加可选 `lane=RAG|AGENT|LLM|OTHER`，服务端先按项目内 Run 的实际数据集类型过滤，再分组与分页；不会因先分页再过滤造成总数错误。真实知识库项目返回 9 个 RAG Trace 分组、0 个 Agent 分组。
- `SOURCE_VERIFIED` 按钮反馈：Run 详情“取消未完成任务”增加 loading、成功 toast 和查询刷新；模型配置“连接测试”成功改用弹窗、失败显示通知；创建测评的候选集/兼容性结果改用“操作结果”弹窗；流水线确认按钮、数据集行/新建、被测系统接入/发布/连接测试、评测方案校验/重置、模型添加/查看、提示词添加、Trace 开关/查看/返回、实验对比交换、Run 页签与重新打分弹窗均在真实浏览器逐项点验。
- `TEST_VERIFIED`：`uv run pytest -q -m 'not postgres and not e2e'` 通过 `320 passed / 38 deselected`；`uv run pytest -q -m postgres` 通过 `34 passed / 324 deselected`；`uv run ruff check .` 通过。前端 `npm run typecheck`、`npm run lint`、`npm test -- --run`（52 个测试文件 / 161 项）和 `npm run build` 通过（保留既有大包体积警告）。
- `SOURCE_VERIFIED` 浏览器核对：知识库项目 10 个工作台页面均无 Agent/通用 LLM 内容；Agent 项目 10 个工作台页面均无知识库/通用 LLM 内容，Agent 创建表单与接入向导只展示 Agent 选项；知识库项目中创建测评、流水线确认、数据集抽屉/新建、被测系统接入/发布/连接测试、方案校验/重置、模型添加/查看/连接测试反馈、提示词添加、Trace 开关/查看/返回、实验对比交换与 Run 页签/重新打分均有响应。
- `NOT_VERIFIED`：未执行独立屏幕阅读器 / axe 自动化；无交付阻塞，等待技术负责人独立复核。

### 2026-12-16 PL-0009 概览指标区恢复 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`；未新增迁移、依赖或数据库表，未重打分、未改写历史 `EvaluationBatch`、`Score`、`Trial` 或数据库数据；未推送、未创建 PR。
- `SOURCE_VERIFIED`：根因是 `EvalHubService.run_report()` 只返回 `metrics` 汇总，漏掉前端共享 `LaneReport` 所需的逐题 `metricResults`；`run_agent_report()` 已有该字段。修复后通用报告直接复用现有 `_latest_metric_results(run_id)`，不改变评分语义。
- `SOURCE_VERIFIED` 真实 API 核对：项目 `电气知识库检索评测` 的 `PL-0009`（`6f8977df-dc6e-474b-8351-580b0531d33e`）报告返回 264 条 `metricResults`，其中 Recall@3、Precision@3、MRR、NDCG@3 各 66 条；汇总值保持 Recall@3 0.682（45/66）、Precision@3 0.227、MRR 0.614、NDCG@3 0.631。
- `SOURCE_VERIFIED` 浏览器核对：在 `http://127.0.0.1:5175` 打开 `PL-0009`，页面显示 66 个用例的 KPI 卡、用例 × 指标热力图、各指标总体/状态、综合分析和可用的分析助手；默认桌面宽度及 768px、390px 检查无页面横向溢出，指标区标题不再竖排，浏览器控制台无错误。
- `TEST_VERIFIED`：`uv run pytest -q -m 'not postgres and not e2e'` 通过 `320 passed / 38 deselected`；`uv run ruff check .` 通过；前端 `npm run typecheck`、`npm run lint`、`npm test -- --run`（50 个测试文件 / 152 项）、`npm run build` 均通过（保留既有大包体积警告）。
- `NOT_VERIFIED`：未执行独立屏幕阅读器 / axe 自动化；无交付阻塞，等待技术负责人独立复核。

### 2026-12-16 系统版本对比与完整诊断报告 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`；实现 HEAD `6c0d125`（Skill 和文档提交位于其后）。提交 `c3b6ade`（规范命名与版本发布）、`2fa586f`（类型化版本对比）、`4e01813`（完整诊断报告）、`6c0d125`（真实 Trace/不适用口径修复）。未新增迁移、依赖或数据库表；未修改技术负责人维护的 ADR、任务书、审查结论和门禁脚本；未推送、未创建 PR、未进入 Phase 5。
- `SOURCE_VERIFIED`：用户可见系统类型统一为“知识库 / Agent / 通用 LLM”，新系统名称按“类型 · 业务名”生成，旧名称通过只读归一化兼容。被测系统列表增加“发布新版本”，在同一个 Target 下创建新 TargetVersion；电气知识库和海关后台带入当前配置，其它适配器克隆配置并确认，旧版本和历史运行不变。运行列表和详情采用规范标题。
- `SOURCE_VERIFIED`：`compare-runs` 升级为类型化读模型，输出比较模式、固定条件检查、指标方向/单位、A/B 数值、样本级改善/回归/缺失统计和确定性结论。实验对比页增加结论横幅、固定条件标签、关键指标标识、全部/改善/回归筛选；选择写入 URL，可比时可打开带 `baselineRunId` 的 B 运行完整诊断。样本级回归优先于总体平均分，评分/执行缺失不会被当成通过。
- `SOURCE_VERIFIED`：新增 `GET /runs/{id}/diagnosis`，只读汇总完整性、指标状态、基础发现、失败归因与证据、稳定性、延迟/Token、建议和限制，并返回 Markdown。诊断页重做后支持 JSON 和 Markdown 导出。真实 `PL-0003` 返回 5/5 完成、5/5 Trace、32 个 Span，明确写出召回率因缺少金标而 5/5 不适用，不再显示空白诊断页。
- `SOURCE_VERIFIED`：修复读取不适用任务时把 `endToEndTaskSuccessRate` 显示为 0 的问题；任务成功和失败计数均为 0 时，新聚合和历史读取都返回 null。真实 `PL-0003` 的报告接口已返回 `endToEndTaskSuccessRate=null`。
- `TEST_VERIFIED`：`uv run pytest -q -m 'not postgres and not e2e'` 317 passed / 37 deselected / 8 accepted deprecation warnings；`uv run pytest -q -m postgres --tb=short` 33 passed / 321 deselected；`uv run ruff check .` 通过。前端 `npm test -- --run` 43 文件 / 124 passed；`npm run typecheck`、`npm run lint`、`npm run build` 通过（保留既有大包警告）。
- `TEST_VERIFIED`：`uv run python scripts/quality_gate.py --level task` 为 PASS（10/10），包含 Python 语法、Ruff、安全检查、架构检查、非 PostgreSQL 测试、前端 typecheck/lint/test/build 和 handoff 检查。
- `TEST_VERIFIED`：新增 `tests/unit/test_target_naming.py`、`tests/unit/test_run_comparison.py`、`tests/unit/test_run_diagnosis.py`、`tests/unit/test_summary_rates.py`、`frontend/src/reports/DiagnosisReport.test.tsx`，并扩展 PostgreSQL API 测试覆盖规范命名、同名 v2、版本对比和诊断接口。
- `SOURCE_VERIFIED` 浏览器核对：1462×836 下被测系统显示“知识库 · MCP Skills / 查询服务 / 质量管理”和“Agent · 内置示例”，均带 `v1` 与“发布新版本”；电气知识库的版本弹窗预填当前地址、知识库 ID、文档版本和 SecretRef 变量名。实验对比显示 A/B 摘要、中文固定条件差异和不可比结论。诊断页明确显示“质量指标不足”、5/5 Trace、32 Span、不适用原因、稳定性限制和建议；Markdown 导出文件已生成。665px 下实验对比与诊断页文档宽度均等于视口，无横向溢出。
- `SOURCE_VERIFIED`：新增 `skills/evalhub-run-diagnosis/SKILL.md`，用 skill-creator 校验器验证通过。Skill 只读使用诊断接口和已保存证据，约束可比性、指标方向、样本级回归、证据充分性和输出结构，不调用 Target/Judge，不写历史结果。
- `NOT_VERIFIED`：未执行独立屏幕阅读器与 axe 自动化，也未在真实触屏设备上测试；第一版不持久化项目级批准基线，选择保存在 URL。无交付阻塞，等待技术负责人独立复核。

### 2026-12-16 评测指标恢复与实验对比重构 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`；实现 HEAD `2bd2b5f`（文档提交位于其后）。本任务只修改 `frontend/` 与工作台实现文档，不改后端、数据库、依赖、设计规格、任务书、ADR、审查结论和门禁脚本；不推送、不创建 PR、不进入 Phase 5。
- `SOURCE_VERIFIED`：保留“评测方案”命名，恢复“评测指标”独立页面和导航项，`/evaluators` 不再重定向。导航为 10 项，仍按“工作台 / 评测配置 / 评测分析”分组；旧“评测报告”和“Trace 分析”页面保持移除，`/reports` → `/runs`、`/traces` → `/trace-records` 重定向不变。
- `SOURCE_VERIFIED`：实验对比改为读取流水线看板数据。页面自动优先选择同一类别、同一配置的已完成运行对，并排列为 A 旧、B 新；提供 A/B 选择、交换和打开运行，两侧摘要卡展示流水号、名称、状态、类别、数据集版本、被测系统、执行进度、打分数量和创建时间。
- `SOURCE_VERIFIED`：不可比原因改为中文标签，包括数据集版本、评测方案、被测系统版本、指标集合、评分模型或提示词、执行条件、RAG 模式和任务流程。不可比时不显示分数差值或“提升/下降”结论；可比时并行读取两侧报告，显示指标中文名、metricKey、A/B 值、`B - A`、有效数和不适用数，并支持两侧评分批次的逐题对比，不再直接展示原始比较 JSON。
- `TEST_VERIFIED`：`cd frontend && npm test -- --run` 42 文件 / 121 passed；`npm run typecheck`、`npm run lint`、`npm run build` 通过（保留既有大包警告）。`ExperimentsPage.test.tsx` 4 项覆盖空状态、自动配对、不可比中文原因、指标差值和同配置优先；`AppShell.test.tsx` 覆盖评测指标恢复。另将 `RagQuickRunPage.test.tsx` 的按钮查询改为等待加载态结束，消除全量并发运行时的时序抖动。
- `TEST_VERIFIED`：`uv run python scripts/quality_gate.py --level task` 为 PASS（10/10），包含 Python 语法、Ruff、安全检查、架构检查、后端 `301 passed / 37 deselected`、前端 typecheck/lint/test/build 和 handoff 检查。
- `SOURCE_VERIFIED` 浏览器核对：桌面 1462×836 的 `/experiments` 自动选中 `PL-0002`（A）与 `PL-0003`（B），显示两侧运行摘要和不可比原因标签，交换 A/B 可用且页面无横向溢出；`/evaluators` 标题为“评测指标”，显示 3 个指标分组和“召回率”。665px 视口下实验对比改为单列，文档与壳层均无横向溢出。
- `MOCK_VERIFIED`：组件测试使用确定性 API 夹具验证自动配对与指标差值；浏览器核对连接当前本地 API。`NOT_VERIFIED`：未执行独立屏幕阅读器与 axe 扫描，也未在真实触屏设备上测试。无交付阻塞，等待技术负责人独立复核。

### 2026-12-16 工作台界面收敛与交互优化 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`；实现 HEAD `415074e`（文档提交位于其后）。本任务只修改 `frontend/` 与工作台实现文档，不改后端、数据库、设计规格、任务书、ADR、审查结论和门禁脚本；不推送、不创建 PR、不进入 Phase 5。
- `SOURCE_VERIFIED`：删除重复页面 `ReportsPage`、`TracePage`、`EvaluatorsPage` 和仅供旧 Trace 分析使用的 `ElectricTrace`；旧 URL 保留重定向：`/reports` → `/runs`、`/traces` → `/trace-records`、`/evaluators` → `/benchmarks`。导航收敛为 9 项，并按“工作台 / 评测配置 / 评测分析”分组。
- `SOURCE_VERIFIED`：项目切换器、项目类型和“创建项目”提升为所有项目页面共用的顶栏，不再只在总览显示；窄屏隐藏侧栏并改用抽屉导航，路由切换时内容区回到顶部。长表格在窄屏启用横向滚动，桌面端不产生页面横向溢出。
- `SOURCE_VERIFIED`：评测方案页移除 720px 固定宽度，改为左侧创建表单、右侧“当前配置 + 已有评测方案”双栏。指标选项按评测类型过滤且只保留最新版本；数据集与版本联动，切换评测类型会清空不适用选择并禁用 Agent 的 RAG 模式；兼容性检查改为选择被测版本，不再手填 TargetVersion ID。用户可见文案统一为“评测方案”。
- `TEST_VERIFIED`：`cd frontend && npm test -- --run` 42 文件 / 118 passed；`npm run typecheck`、`npm run lint`、`npm run build` 通过（保留既有大包警告）。新增 `AppShell.test.tsx` 与 `BenchmarksPage.test.tsx`，覆盖导航收敛、项目顶栏、双栏结构和指标去重。
- `SOURCE_VERIFIED` 浏览器核对：桌面 1462×836 下评测方案表单约 768px、右侧栏约 372px，无横向溢出；665px 宽度下改为单列且无横向溢出，抽屉导航可用。实际点选数据集、版本和指标后右侧摘要即时更新，重置和 Agent 类型联动正常；`/traces` 已跳转到显示 RAG 运行分组的 `/trace-records`，不再显示旧的“附件解析对比”演示轨迹。
- `MOCK_VERIFIED`：单元测试使用确定性 API 夹具验证导航和表单结构；`NOT_VERIFIED`：未执行独立屏幕阅读器与 axe 扫描，也未在真实触屏设备上测试。无交付阻塞。

### 2026-12-16 Modular RAG Skill Trace 与通用评测证据展示 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`；实现 HEAD `328cd9e`（文档提交位于其后）；提交 `194940f`（Trace/用例证据展示）、`d42e416`（Modular RAG 桥接）、`328cd9e`（历史 EvaluatorVersion 集合顺序兼容）。不推送、不创建 PR；未修改技术负责人维护的设计规格、任务书、ADR、审查结论和门禁脚本；未进入 Phase 5。
- `SOURCE_VERIFIED`：新增 `scripts/modular_rag_bridge.py`，用 Modular RAG 仓库自己的 `.venv` 执行真实 MCP 注册表 `query_knowledge_hub`、`list_collections`、`get_document_summary`，捕获 RAG 原生 `TraceContext` 阶段并转换为 EvalHub `Trace`、`RetrievalObservation`、`ToolCallRecord`。桥接只绑定 loopback，不读取或返回 RAG `settings.yaml` 凭据，不修改 RAG 仓库；RAG 请求日志已压到 WARNING，请求日志不带查询正文。调用命令：

  ```bash
  /Users/citlowl/Desktop/RAG/.venv/bin/python scripts/modular_rag_bridge.py \
    --rag-root /Users/citlowl/Desktop/RAG --host 127.0.0.1 --port 59091
  ```

- `SOURCE_VERIFIED`：通用 Trace 读模型新增 `input/output/messages/retrieval/error`；Run 详情的 Trace 页统一读取已保存的 TraceRecord，默认展示本次执行的输入、输出、检索证据和时间轴；用例展开直接展示目标输入、输出、消息、错误、检索证据以及工具/Skill 调用。`TraceRecordView` 与 `CasesPanel` 复用同一个 `RetrievalView` 和 `PayloadView`。
- `REAL_MODEL_VERIFIED`：截图项目 `d59a8560-ed94-4600-9757-3280e817505b` 登记 `Modular RAG · 知识库查询`（version `1281a1cb-18b4-4b0e-b171-2750be31809a`）和 `Modular RAG · MCP Skills`（version `8b304004-0971-4d18-adf0-a80dbbf49ce9`），两者连接测试均 `PASSED`。真实运行使用本地 `BAAI/bge-small-zh-v1.5`、`cross-encoder/ms-marco-MiniLM-L-6-v2` 和已配置的 `Qwen3.6-27B` Judge，未使用 Mock 结果。
- 真实联调 Run `95104ed1-5948-44bd-8881-399fdc6d5370`（PL-0003，5 题检索 Trace）：`COMPLETED`，5/5 Trial、5 个 Trace、0 失败；每条都保存 `query_knowledge_hub` 根 Span、初始化/查询处理/关键词检索/向量检索/RRF 融合/重排序阶段（部分查询因真实无关键词或融合跳过而少一个阶段），所有观测均有显式输入输出。保存的检索延迟为 `[178, 37, 34, 50, 34] ms`（中位数 37 ms），Span 数 `[7, 6, 7, 6, 6]`；首次冷加载模型的桥接查询耗时约 12.3 秒。该题集没有金标切片/来源，故 `recall_at_k` 5 条均如实为 `NOT_APPLICABLE`，不显示 0 分；见 KI-027。
- 真实联调 Run `242691d3-6786-47b6-9a0e-5fa2ca0c2618`（PL-0002，三技能 Trace）：`COMPLETED`，3/3 Trial、3 个 Trace；`list_collections`、`get_document_summary` 各 1 个 Tool Span，`query_knowledge_hub` 含 7 个原生阶段，均有输入输出；Qwen `rubric_judge` 3/3 为 1.000。延迟 `[13, 11, 79] ms`，Span 数 `[1, 1, 7]`。
- `TEST_VERIFIED`：`uv run pytest -q -m 'not postgres and not e2e' --tb=short` 301 passed / 37 deselected / 8 accepted deprecation warnings；`uv run pytest -q -m postgres --tb=short` 33 passed / 305 deselected；`uv run ruff check .` 通过；`uv lock --check`、`uv build`、`architecture_check.py`、`security_check.py` 通过；`uv run alembic current && uv run alembic heads` 均为 `c8e1a4b72d09 (head)`；容器 E2E `tests/e2e/test_phase1b_e2e.py tests/e2e/test_phase2_rag.py` 2 passed。
- `TEST_VERIFIED` 前端：`npm test -- --run` 40 文件 / 114 passed；`npm run typecheck`、`npm run lint`、`npm run build` 通过（保留既有大包警告）。浏览器核对：截图项目 `/runs` 显示 `RAG 2`、`需要关注 0`；检索 Run 展开可见输入、输出、`检索结果`（初检/融合/重排/最终上下文）和 `工具 / Skill 调用`；Trace 页显示 `本次执行`、输入输出、检索证据及 7 个阶段；三技能运行三条用例均可见输入、输出和 Skill 调用。665px 视口无横向溢出；控制台仅有既有 antd v5 / React 19 兼容性告警。
- `SOURCE_VERIFIED`：本轮发现并修复两个真实问题：桥接 Span ID 曾超过 PostgreSQL `spans.id varchar(36)` 导致 HTTP 200 后持久化失败（LL-038）；截图项目历史 EvaluatorVersion 将集合字段按旧顺序存储，导致 `/evaluators` 500 和 BenchmarkVersion 422，现已按集合语义只读兼容（LL-039）。
- `NOT_VERIFIED`：RAG 仓库 `tests/fixtures/golden_test_set.json` 仍没有 `expected_chunk_ids` / `expected_sources` 金标，不能计算正式 retrieval 指标；`query_knowledge_hub` 只返回检索片段，不生成最终回答，已写入 KI-027。正式成绩需人工补金标后再发布；这不是本轮接入阻塞。
- 本轮无交付阻塞；真实模型与 PostgreSQL 环境均可用。等待技术负责人独立复核。

### 2026-12-16 当前项目 RAG 连接与历史数据兼容 · READY_FOR_REVIEW

- 用户截图所在项目 `phase1b-e2e-1796901975`（`d59a8560-ed94-4600-9757-3280e817505b`）原先只有内置 `rag-target` 和脚本 Agent，没有电气知识库目标。现已登记 `电气知识库 · 质量管理`（target `7a3c2b25-c91e-473a-aada-e9021e6e5d58`，version `52c60f3e-a6a4-40c1-9730-19309f8444bf`，`adapterName=electric-kb`），真实连接测试 `PASSED`，界面显示“账号已登录，HTTP 200”。
- 截图中 `PL-0001` 的内部错误根因是：此前 Phase 4 分支写入了 16 个带 `implementation_version=evalhub-v1` 哈希的 TargetVersion 和 195 条带 `evidenceCoverage/evidenceProvenance` 的 schema v4 ExecutionResult；切回 `main/ljc` 后旧哈希与 `extra=forbid` 导致 500。没有改写数据库历史行。
- 修复提交 `70002a0`：TargetVersion 同时接受当前哈希和 Phase 4 的 `evalhub-v1` 精确历史变体；ExecutionResult 增加可选只读证据字段并按原 Phase 4 哈希规则验证，v1/v2/v3 旧哈希规则保持不变。当前库只读校验 172/172 TargetVersion、195/195 schema v4 ExecutionResult 全部通过。
- `TEST_VERIFIED`：`uv run ruff check .` 通过；`uv run pytest -q -m 'not postgres and not e2e' --tb=short` 295 passed / 36 deselected；PostgreSQL `32 passed / 299 deselected`；架构检查、安全检查、`uv lock --check` 通过。修复后 `/agent-report`、`/report`、`/agent-stability` 均返回 200；浏览器打开 `PL-0001?tab=trace` 无内部错误并显示 `scripted-agent` 及工具时间轴。
- `SOURCE_VERIFIED`：当前项目原先生效的是截图项目而不是“电气知识库检索评测”；两个项目现在都登记了电气目标。完整 50 题真实 RAG Run 仍在项目 `94f813f7-aa37-470c-8713-9dcd443a3226`，Run `52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71` 保持 `COMPLETED`。
- 本轮无交付阻塞。50 题数据集仍为未审诊断集，不作正式业务验收成绩。

### 2026-12-16 模型配置与电气知识库 RAG 接入 · READY_FOR_REVIEW

- 分支 `codex/rag-evaluation`，基线 `c3a73c86f8e3e89847827c40437c00ad068a91d8`（包含 `ljc` 最新提交）；实现提交 `0ffecf6`、`47bed8c`。不推送、不创建 PR。
- 在项目“phase1b-e2e-1796901975”和“电气知识库检索评测”分别配置并激活 RAG、LLM、Agent 三类 `Qwen3.6-27B` 评分模型；均使用 `env://EVALHUB_QWEN_API_KEY`、`allowedHosts=["113.128.201.101"]`、`capabilities=["CHAT","STRUCTURED_OUTPUT","USAGE"]`、`maxConcurrency=8`、`extraParams={"chat_template_kwargs":{"enable_thinking":false},"max_response_bytes":2000000}`。两个项目均建立三类“综合符合度”提示词标准。`REAL_MODEL_VERIFIED`：6 个 Provider 真实连接测试和真实 Judge 结构化输出测试均为 `PASSED`。
- 电气知识库接入已改为真实 HTTP API：登录、新建会话、绑定知识库、验证独占会话、知识问答。目标 `电气知识库 · 质量管理` 的版本 `8ab4160a-1586-4df7-a674-fe9991c4ca41` 连接测试 `PASSED`。配置只引用 `env://ELECTRIC_KB_USERNAME`、`env://ELECTRIC_KB_PASSWORD`。`SOURCE_VERIFIED`：电气后端会复用默认标题空会话，适配器通过唯一标题和搜索确认取得独占会话，最多重试 3 次，冲突时失败关闭，记录见 LL-036。
- 检索字段按真实响应映射：优先 `local_doc_id`、切片 `id`、`similarity`、`document_name`、`local_kb_id`、`positions`；空 `chunks=[]` 保留为已采集空检索，缺版本/坏结构失败关闭。`knowledgeReview` 已接入 `LaneReport`，电气检索与既有知识库展示共用同一组件。
- `TEST_VERIFIED`：`uv run pytest -q -m 'not postgres and not e2e' --tb=short` 293 passed / 36 deselected；`uv run pytest -q -m postgres --tb=short`（清空本地环境变量后）32 passed / 297 deselected；`uv run ruff check .`、架构检查、安全检查、`uv lock --check`、`uv build` 通过。前端 `npm test` 40 文件 / 111 项通过，`npm run lint`、`npm run build` 通过（保留既有大包警告）。
- `TEST_VERIFIED` 真实 RAG 联调：质量管理 50 题未审诊断集，Run `52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71` `COMPLETED`；50/50 Trial、50 ExecutionResult、50 Trace、50 个不同 conversation id。Recall@3=0.740、Precision@3=0.247、MRR=0.673、NDCG@3=0.690；`knowledgeReview` 37 命中 / 13 未命中，50 条均有 Trace。运行墙钟 6 分 15.16 秒（并发 2），50 条 Worker Trial 用时均值 14.961 秒、P95 21.918 秒、最大 25.398 秒。
- 浏览器实测：`/models` 显示三类 Qwen 模型、使用中标签、`extraParams.enable_thinking=false`，编辑表单“关闭思考模式”已勾选；`/targets` 显示新目标；`/runs/{runId}?tab=overview` 显示共享知识库检索报告、37/50 命中与 13 未命中、四项冻结指标；`/traces?runId=...` 和 Trace 详情可打开。
- `NOT_VERIFIED`：50 题仍是 `UNREVIEWED` 诊断集，数值只证明真实链路可用，不是业务正式验收成绩；没有进行 32 并发的压力测试。无交付阻塞。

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
- 电气知识库单独接入，适配器 `electric-kb`。登录走 `/application/knowledge/api/v1/auth/login`，令牌在 `data.token.access_token`。账号只保存 `env://` 变量名。
- 用例预览展开输入字段、附件和评测字段名。字段名来自已保存的预期结果，数值仍只在评测查看侧。导入继续用固定规则，不交给模型改写。
- 转让定价测试集可以按文件夹或 ZIP 导入。manifest 指向的 case.json 和审计报告 PDF 会收成用例；预期结果不进入 Target 输入。
- `agent_demo` Workspace Bootstrap 使用 `create_agent_cases()` 的 6 条匹配脚本 Agent 用例，每 Case 1 Trial，复用 DatasetVersion、TargetVersion、BenchmarkVersion、Run、Worker、Outbox、Report 和 Trace。重复 Bootstrap 复用同名父资产并生成新冻结版本，不覆盖旧版本。
- 空项目总览新增“运行确定性 Agent 示例”入口。前端调用 `agent_demo` Bootstrap，使用返回的冻结版本 ID 和幂等键创建 Run，成功后跳转 Run 详情；按钮加载期间锁定，失败显示 Bootstrap、Run 或超时错误。

## 5. 正在进行

2026-12-16 当前项目 RAG 连接与历史 Phase 4 数据兼容修复已完成，状态 `READY_FOR_REVIEW`；截图中 `PL-0001` 的 500 已消除，当前项目 `/targets` 已显示电气知识库连接测试通过。

2026-12-16 `codex/rag-evaluation` 已完成模型配置、`electric-kb` 真实接入、共享知识库报告与真实 50 题联调，状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

2026-12-16 Modular RAG 本地桥接、三技能 Trace、通用 Trace/用例输入输出与检索证据展示已完成，状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

2026-12-16 工作台导航收敛、全局项目栏、移动端导航抽屉和评测方案双栏布局已完成，状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

P4-GOLDEN-PATH-01-FE 实现完成，状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

P4-GOLDEN-PATH-01-FIX-01 实现完成，状态 `READY_FOR_REVIEW`。Run 详情只在
`COMPLETED` / `COMPLETED_WITH_ERRORS` 后请求报告，`QUEUED` / `RUNNING` 显示
“报告将在运行完成后生成”；Golden Path 通过通用 `?tab=agent` 参数首次打开 Agent
报告。Overview 的 Bootstrap 和 Run 创建返回后都会检查组件与项目是否仍有效，避免
旧流程导航。F-02 至 F-05 未开始。Phase 4 总体仍是 `NEEDS FIX`。

2026-12-14 模型配置页改成厂商预设。调用仍是现有 OpenAI-compatible Gateway，没有新增协议，也没有把 API Key 写入数据库或浏览器。

2026-12-14 数据集页改为分类卡片和悬停导入配置。随后导入解析增加了转让定价用例夹：ZIP 或多文件里的 manifest、case.json 和审计报告 PDF。预期结果只进评测上下文。没有把 Phase 4 写成已通过审查。

2026-12-14 Trace 记录。评测资产可以浏览已保存轨迹。现有项目还没有 ExecutionResult，列表显示「没有数据」。

2026-12-16 电气知识库已按自己的登录接口接入。项目「dianqi」里的「电气知识库」连接测试为 PASSED，HTTP 200，「账号已登录」。

2026-12-17 电气问答已跑通 EvalHub → 电气后端（admin）→ RAGFlow `10.10.201.67:8080`。电气后端连的 RAGFlow 只有「项目管理」「规章制度」「公司介绍」三个库（索引已重新解析，能检索到片段），没有电气安全和质量管理资料，所以这类题仍会回答「未找到相关内容」，检索指标是 DATA_MISSING。要得到有意义的分数，需要把电气资料放进这个 RAGFlow，或者把电气后端指向有资料的 RAGFlow。

## 6. 下一步

1. 等待技术负责人复核工作台界面收敛与交互优化交付。
2. 等待技术负责人复核 Modular RAG Skill Trace 与通用评测证据展示交付。
3. 人工补齐 Modular RAG 题集的 `expected_chunk_ids` / `expected_sources` 后，再发布正式 retrieval 成绩。
4. 等待技术负责人复核 `P4-GOLDEN-PATH-01-FE` 和 `P4-GOLDEN-PATH-01-FIX-01`。
5. 复核通过后再处理 F-02 至 F-05。
6. 提供公司 Chat、Judge、Embedding 和可选 Reranker 配置。
7. 不要自动进入 Phase 5。
8. EvalHub 自己的 Trace 记录已经接到已保存的 ExecutionResult。`langfusehub` 的用例接入、轨迹导入和失败回流仍未批准。不要把那边的 Runner、布尔分或 Langfuse 上游并进来。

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

2026-12-16 当前运行状态：

- API `127.0.0.1:58000` `/api/v1/health` 返回 `{"status":"ok"}`；Worker、Dispatcher、Recovery 均为 healthy；PostgreSQL `127.0.0.1:55432`、Redis `127.0.0.1:56379` healthy。
- 工作台由宿主机 Vite `http://127.0.0.1:58080/` 提供当前源码；Compose `web` 容器因 58080 被该 Vite 占用保持 Created，不影响页面验证。
- 本机电气知识库后端运行在 `127.0.0.1:9000`（Worker 通过 `host.docker.internal:9000` 访问）。Qwen 兼容接口为 `http://113.128.201.101:8000/v1`，模型 `Qwen3.6-27B`；API 与 Worker 均已加载当前源码镜像。
- 本地运行配置保存在仓库外 `~/.config/evalhub/local.env`，只包含变量名与本地占位/默认值；不得提交到仓库。Compose 需使用 `docker compose --env-file ~/.config/evalhub/local.env ...`。
- 当前数据库主库 Alembic `c8e1a4b72d09`，与当前分支 head 一致。
- 2026-12-16 追加：API/Worker 已重建并加载 `70002a0` 兼容修复；`d59a...` 项目目标 `电气知识库 · 质量管理` 连接测试通过；主库未修改历史账本。
- 2026-12-16 追加：API、Worker、Dispatcher、Recovery 已用 `COMPOSE_BAKE=false docker build` 重建并重启，加载 `194940f`、`d42e416`、`328cd9e`；本地 Modular RAG 桥接监听 `127.0.0.1:59091`，Worker 可通过 `host.docker.internal:59091` 访问；截图项目当前流水线为 ALL 3 / Agent 1 / RAG 2。
- 2026-12-16 界面优化由宿主机 Vite `127.0.0.1:58080` 直接加载 `415074e` 的 `frontend/` 源码与 `frontend/dist`，未重建 Python 镜像；`/reports`、`/traces`、`/evaluators` 已由应用内重定向接管。

2026-12-14 本机环境已拉起。本地 `main` 已跟踪 `origin/main`。工作台提交是 `7ea1f4f`。下面的运行状态仍不是 Quality Gate 结果。

- Python：`uv sync --group ragas --group deepeval` 已完成，虚拟环境在 `.venv`。`uv run evalhub --help` 可执行。
- 前端：`frontend` 下 `npm ci` 已完成。
- API：`http://127.0.0.1:58000`，`/api/v1/health` 返回 `{"status":"ok"}`；2026-12-14 已用当前源码重建 API/Worker/Dispatcher/Recovery 镜像。
- OpenAPI：`http://127.0.0.1:58000/docs`
- 工作台：`http://127.0.0.1:58080/` 返回 HTTP 200。页面来自宿主机 `frontend/dist`，当前包是 `index-BFiAGAck.js`。创建测评可以勾选指标。打分页打开是指标表。报告上方是折线和柱状图，末尾是综合分析。项目下拉和创建项目只在项目总览。
- Compose：api、worker、dispatcher、recovery、postgres、redis 为 healthy；web 在运行。
- PostgreSQL：`127.0.0.1:55432`，库内 Alembic 版本 `c8e1a4b72d09`。
- Redis：容器内 `6379`。宿主机端口是 `127.0.0.1:56521`。Windows 保留 TCP `56321–56420`，默认宿主机端口 `56379` 无法绑定。本地未纳入版本库的 `compose.override.yaml` 改宿主机端口，并把 `frontend/dist` 只读挂进 web 容器。
- 本机另有 `python3.cmd`，供 Windows 上的项目 Hook 调用 `python3`。它不是产品代码。
- 未开启私网放行，未设置 Mock Judge Secret，未启动本地 Mock OpenAI。
- 本轮 `P4-GOLDEN-PATH-01-FIX-01` Task Gate 为 PASS，6 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED。容器 E2E 与真实模型验收没有重跑。

## 9. 数据库迁移版本

```text
c8e1a4b72d09
```

`c8e1a4b72d09` 给评分模型增加类别和正在使用标记，并增加项目级评测标准表。`d4f8a1c63b20` 为项目增加分类和本地登录会话。Phase 3 的评测负载仍使用既有 JSONB。

2026-12-16 未新增迁移；`uv run alembic current` 与 `uv run alembic heads` 均为 `c8e1a4b72d09`。

2026-12-16 Modular RAG 本轮同样未新增迁移；Alembic current/head 均为 `c8e1a4b72d09`。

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

2026-12-16 `codex/rag-evaluation` 工作台界面收敛实际执行：

```text
cd frontend && npm test -- --run                    42 files / 118 passed
cd frontend && npm run typecheck                    passed
cd frontend && npm run lint                         passed
cd frontend && npm run build                        passed (existing chunk warning)
git diff --check                                    passed
uv run python scripts/quality_gate.py --level task  PASS 10/10
```

```text
浏览器桌面 1462×836：评测方案页双栏 768px + 372px，无横向溢出；
  实际点选数据集、v1 版本、精确率指标后右侧摘要更新，重置恢复初始值；
  Agent 类型切换后 RAG 模式禁用且摘要显示不适用。
浏览器移动 665px：侧栏隐藏，顶栏“打开导航”可打开抽屉；评测方案单列；
  shell 和 document 均无横向溢出。
旧路由：/reports -> /runs（测评流水线）
        /traces -> /trace-records（Trace 记录，显示 RAG 分组）
        /evaluators -> /benchmarks（评测方案）
```

2026-12-16 `codex/rag-evaluation` Modular RAG 本轮实际执行：

```text
/Users/citlowl/Desktop/RAG/.venv/bin/python scripts/modular_rag_bridge.py \
  --rag-root /Users/citlowl/Desktop/RAG --host 127.0.0.1 --port 59091
curl http://127.0.0.1:59091/health
curl http://127.0.0.1:59091/skills
docker compose --env-file ~/.config/evalhub/local.env exec -T worker \
  python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:59091/health', timeout=10).status)"
COMPOSE_BAKE=false docker build --progress=plain -t evalhub-phase3-test .
docker tag evalhub-phase3-test evalhub-{api,worker,dispatcher,recovery}:latest
COMPOSE_BAKE=false docker compose --env-file ~/.config/evalhub/local.env \
  up -d --wait --no-build --force-recreate api worker dispatcher recovery
uv run pytest -q -m 'not postgres and not e2e' --tb=short  301 passed / 37 deselected
uv run pytest -q -m postgres --tb=short                    33 passed / 305 deselected
uv run ruff check .                                        All checks passed
cd frontend && npm test -- --run                           40 files / 114 passed
cd frontend && npm run typecheck                           passed
cd frontend && npm run lint                                passed
cd frontend && npm run build                               passed (existing chunk warning)
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e tests/e2e/test_phase1b_e2e.py tests/e2e/test_phase2_rag.py
                                                            2 passed
uv run alembic current && uv run alembic heads             c8e1a4b72d09 (head)
uv lock --check                                            resolved 163 packages
uv build                                                   wheel + sdist built
uv run python scripts/architecture_check.py                PASS
uv run python scripts/security_check.py                    PASS
uv run python scripts/quality_gate.py --level task         PASS 10/10
```

2026-12-16 `codex/rag-evaluation` 本轮实际执行：

```text
uv run ruff check .                                      All checks passed
uv run pytest -q -m 'not postgres and not e2e' --tb=short
  293 passed, 36 deselected, 8 warnings
EVALHUB_ALLOWED_TARGET_HOSTS= EVALHUB_ALLOWED_MODEL_HOSTS= \
EVALHUB_ALLOW_PRIVATE_TARGETS=false EVALHUB_QWEN_API_KEY= \
ELECTRIC_KB_USERNAME= ELECTRIC_KB_PASSWORD= \
  uv run pytest -q -m postgres --tb=short
  32 passed, 297 deselected
uv run python scripts/architecture_check.py              PASS
uv run python scripts/security_check.py                  PASS
uv lock --check                                          resolved 163 packages
uv build                                                 wheel + sdist built
uv run alembic current && uv run alembic heads            c8e1a4b72d09 (head)
cd frontend && npm test                                  40 files, 111 passed
cd frontend && npm run lint                              passed
cd frontend && npm run build                             passed (existing chunk warning)
uv run python scripts/quality_gate.py --level task       PASS 10/10 (0 FAIL/SKIP/BLOCKED)
```

真实联调：

```text
Qwen3.6-27B Provider/RAG、LLM、AGENT 两类项目连接测试      6/6 PASSED
Qwen3.6-27B JudgeConfig 真实结构化输出测试                 PASSED (675ms)
electric-kb /conversations 3 路并发验证                     3/3 SUCCEEDED, 3 unique conversation ids
Run 52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71                   COMPLETED, 50/50 trials
  Recall@3=0.740  Precision@3=0.247  MRR=0.673  NDCG@3=0.690（均 50 valid）
  knowledgeReview: 37 hit / 13 miss, 50 traces
  wall time: 00:06:15.159; trial mean=14.961s, p95=21.918s, max=25.398s
```

浏览器核对：`/models` 显示三类 Qwen 模型与使用中标签、扩展参数 `enable_thinking=false`、编辑表单关闭思考模式已勾选；`/targets` 显示“电气知识库 · 质量管理”；`/runs/52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71?tab=overview` 显示共享知识库报告；`/traces?runId=...` 和 Trace 详情显示登录/新建会话/绑定知识库/知识问答。50 题仍是未审诊断集，未作为正式业务成绩发布。

2026-12-16 截图项目修复复验：

```text
uv run pytest -q -m 'not postgres and not e2e' --tb=short   295 passed / 36 deselected
uv run pytest -q -m postgres --tb=short                      32 passed / 299 deselected
uv run ruff check .                                          All checks passed
uv run python scripts/architecture_check.py                  PASS
uv run python scripts/security_check.py                      PASS
uv lock --check                                              resolved 163 packages
POST /projects/d59a.../targets/.../connection-tests           PASSED (账号已登录, HTTP 200)
GET  /projects/d59a.../runs/5d2bec.../agent-report             200
GET  /projects/d59a.../runs/5d2bec.../report                   200
GET  /projects/d59a.../runs/5d2bec.../agent-stability          200
浏览器 /targets: 电气知识库 · 质量管理                        账号已登录，HTTP 200
浏览器 /runs/5d2bec...?tab=trace                              无 Internal Server Error，显示 scripted-agent 与工具时间轴
uv run python scripts/quality_gate.py --level task            PASS 10/10
```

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

2026-12-15 Agent 测评详情标题改为测评名称，不再用运行编号。Trace 页默认打开第一个样本，可以切换样本，并按保存的阶段展示全链路。没有 Trace 时不补造。`cd frontend && npm test -- src/traces/runTrace.test.ts` 为 3 passed，随后 `npx tsc -b --pretty false` 和 `npm run lint` 通过。没有 Quality Gate，没有进入 Phase 5。

2026-12-15 测评流水线和评测报告增加流水号。同名测评按项目内创建顺序编成 PL-0001，筛选和翻页不改号。详情标题是流水号加测评名称。`uv run pytest -q tests/unit/test_pipeline_codes.py` 为 1 passed，`uv run ruff check` 针对这三处通过，前端 `npx tsc -b --pretty false` 通过。没有 Quality Gate，没有进入 Phase 5。

2026-12-15 项目总览上半改为已保存测评的最近分数、状态和类别。没有提示词分数的不画进图，也不当成 0。左下的数据集卡片换成最近测评表，点一条打开该次测评。`cd frontend && npm test -- src/overview/boardCharts.test.ts` 为 2 passed，随后 `npx tsc -b --pretty false` 和 `npm run lint` 通过。没有 Quality Gate，没有进入 Phase 5。

2026-12-15 测评详情里的 Trace 改为撑满标题和页签下面的剩余高度，时间轴和右侧内容一起到底。没有 Quality Gate，没有进入 Phase 5。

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

2026-12-15 评测报告按 Agent、RAG、通用 LLM 分表。点开一条后，指标按这一类分节并画柱状图；缺失和不适用不画成 0，也不合成总分。分析助手调用这一类正在使用的打分模型（海关 Agent 是已配置的 Qwen），只解释已经算出的数字，不打新的分数，不重新调用被测系统。模型没配好或调用失败时页面显示失败，不编一段分析。说明不入库。`tests/unit/test_report_analysis.py` 2 项通过，`sections.test.ts` 通过，ruff 和前端 typecheck、eslint 通过。`http://127.0.0.1:58080/reports` 上 Agent 17 条，点开最新一条能看到工具成功率 1.000、重复调用 0、恢复成功率不适用，以及提示词分数 0.650；点「生成分析」后 Qwen3.6-27B 评分写出说明。当前项目没有 RAG 和通用 LLM 运行，这两栏是空的。Trace 记录详情和测评详情里的 Trace 改成卡片内部滚动，时间轴和右侧内容不再把整页撑长。评测报告列表里点「查看」会打开这条测评的报告页，不再把报告接在表格最下面。柱状图曾把 1.000 画成铺满的绿条、纵轴名字被裁掉；已改成细柱，纵轴只写指标名，0 到 1 的数值固定刻度。质量门禁没有运行。

2026-12-15 Trace 记录、测评流水线和评测报告共用同一个流水号。Trace 列表按运行分组时不再展开下面的会话，点「查看」打开该运行的第一条轨迹。三个列表按一屏高度分页，满一屏后换页。时间轴行距拉开，横条占满卡片剩余宽度，滚动仍在卡片内部。质量门禁没有运行。

2026-12-15 海关用例的业务标准答案不写进评分提示词，也不当成智能体协议。报告必须写到的部分会作为必要目标，对照已经采到的报告正文计算。工具、参数、终态、禁令和 DeepEval 这几项没有声明时记为不适用。质量门禁没有运行。

2026-12-15 被测系统、测评流水线、评测报告和 Trace 记录可以删除。查看和删除排在同一行。点删除后弹出确认框，要点「确认删除」才会删。删一条测评会同时去掉它的报告、分数和 Trace。正在进行的测评要先取消。已经被测评用过的被测系统会拒绝删除。质量门禁没有运行。

2026-12-15 Agent 分析自动挂上三条轨迹指标：工具成功率、重复调用、恢复成功率。报告质量仍用「海关可比分析」提示词。被测系统没有 TOOLS 能力时不挂。画像、工具选择、参数和任务完成仍不挂，因为用例期望不是平台的完成检查，参数也是空的。详情页「打分」在提示词分数下面列出这三项的状态、数值和说明；不适用显示为不适用，不显示成 0。事后只重算这三项时，提示词分数仍留在原来的批次上，不会被过程指标顶掉。会话 5884：工具成功率 1.000（7/7 通过），重复调用 0（通过），恢复成功率不适用。`test_a_run_can_start_from_a_dataset_without_a_benchmark` 通过。质量门禁没有运行。

2026-12-15 海关 Trace 不再把阶段开始时的「→ 调用 Skill」当成成功的工具调用。一个阶段只宣布一个 Skill 时，该 Skill 继承阶段结论并计入工具调用；企业画像同时宣布四个 Skill、网关没有各自结果时，记成「计划调用」，不进工具执行成功率。报告润色若报告长度与草稿相同，且没有新的文件名，记成「沿用 报告生成」，不再算第二次调用；文件名或长度变了才再计一次。`test_customs_gateway.py` 11 项通过。新跑会话 5884（run `ba89e0b9`）：计入的工具调用 7 次且都有阶段结论；企业画像四个 Skill 显示为计划调用；报告润色显示为沿用报告生成。已保存的旧 Trace 不会变。质量门禁没有运行。

2026-12-15 微调 Agent 提示词「海关可比分析」。Judge 实际只收到结论 `answer` 和去样式后的报告 `report`，提示词改为只评这两段文字：附件正文已省略；企业名单、阶段结构化结果和工具调用不在材料里，缺了不扣分；可比公司只有报告或结论点了名才核对，没有名单时写明缺失且不打 0 分；报告要点含义到了即可，不因用词不同扣分。模板在 `frontend/src/models/scorePrompts.ts`，项目「海关」的标准 `8ff0f262` 已按同一文本保存。下一次打分会据此新建 Judge 配置，已有分数仍用旧配置。`scorePrompts.test.ts` 3 项通过。质量门禁没有运行。

2026-12-15 海关 Trace 全链路。`src/evalhub/adapters/customs.py` 重写：对话改为流式读取并按到达时间打点；登录、建会话、每一轮提交/对话、读取报告都记成 HTTP 观测；阶段 `stage_start/done/error` 成为父节点，日志按 `stage_id`、当前阶段或刚结束的阶段挂到下面；工具日志按 (tool, field) 合并 before/after 两条，参数去掉 phase 等元字段，结果和耗时写回；只规划未执行的标为未执行事件；「→ 调用 Skill: X」算工具，没有名字的 tool 日志是结果行，不再算工具；嵌套 detail 递归保留（深度 6、列表 20、字符串 2000）；每个观测都有 `input`/`output` 和结束时间。用例带 `companyName`、`productDescription`（可附 `auditReport`）时，适配器走完整可比分析：`/submit` 上传表单字段和 PDF（校验 sha256，≤20MB），没有 final 时再发「开始分析」，最多两次「继续执行」；final 没带正文时读 `/report`。参考 Langfuse 的观测分类，在 span 属性里加 `observationType`（AGENT/CHAIN/TOOL/GENERATION/EVENT/SPAN）和 `level`（DEBUG/DEFAULT/WARNING/ERROR），没有改领域模型；进度行是 DEBUG，不进 AgentStep。根 span 标 `usageCollected=false`，Token 仍按未采集显示。`trace_records` 返回 `observationType`、`level`，旧数据从 span_type 推导，分类计数按 observationType。前端 Trace 详情：树按父子和开始时间排序，事件画成时间点，默认隐藏调试事件，右侧输入/输出/元数据用 `PayloadView`（字段列表、Markdown、表格、折叠、复制、原始 JSON）。实测：数据集「海关可比分析实测」（ny-terminal，虚构未审核用例），run `2f2ed192` 走完七个阶段，103 个观测：Agent 1、阶段 9、工具 12、请求 4、事件 77（调试 33），报告正文已取回；浏览器看过轨迹详情。海关后台不回传提示词、原始推理、Token 和单个 Skill 的结果，这些显示为未采集；同一时刻登记的多个 Skill 时长为 0。`tests/unit/test_customs_gateway.py` 9 passed，`test_trace_records.py` 通过；ruff、typecheck、eslint 通过。没有运行 `scripts/quality_gate.py`，未提交。

同日 Trace 时间轴分层收缩。默认收到阶段：每个阶段一行，带「N 个 Skill」「+N 条记录」，箭头逐层展开，另有「收到阶段」「全部展开」。阶段详情按 输入 → 使用的 Skill（点选跳转）→ 输出 排列，中间事件收进「过程记录」折叠列表。只改前端展示，后端仍保存全部观测。typecheck、eslint 通过，只重建 web，浏览器看过 run `2f2ed192` 的轨迹。

同日阶段输入输出改为 Agent 多步粒度。阶段输入是「上游」（前一阶段名称和结论；第一阶段取所属请求的输入）加计划 Skill、预期 MCP 工具和参数；输出是 结论、要点（该阶段的普通结果日志）、调用的工具和明细。空字段用 `_prune` 去掉，不再显示空对象和空列表。JSONB 会重排键，前端 `PayloadView` 按固定顺序显示这些键。`test_customs_gateway.py` 9 项通过，ruff、typecheck、eslint 通过。重新部署后跑了 run `ba21211b`（会话 5877，89 s 完成）：9 个阶段都有输入，浏览器看过硬性筛选的输入输出。质量门禁没有运行。

同日 Trace 记录列表按评测运行收纳。`GET /projects/{id}/traces` 新增可选参数 `groupBy=run`（按运行分页，每行带运行名称、运行状态、会话数、失败数、平均延迟、观测合计和该运行的轨迹）和 `hideLegacy`（隐藏没有 observationType 分类的早期轨迹）。轨迹摘要新增 `legacy` 字段。不带参数时返回原来的平铺列表。前端默认按运行分组、隐藏旧版，可切回「全部轨迹」，点运行行展开会话。`test_trace_records.py` 3 项通过，ruff、typecheck、eslint 通过，重建 api 和 web 后在浏览器里看过：默认 3 个运行，关闭隐藏后 9 个运行，其中 6 个标为旧版。质量门禁没有运行。

同日海关适配器补齐分析结果采集。查过海关 demo 源码和真实接口后确认：原来报告只存前 2 万字（真实报告约 30 万字，存了约 6.6%），各阶段结构化结果、企业名单和 PDF 都没取。现在分析结束后多读四个接口：`messages?limit=1` 的 `pipeline_snapshot`（9 个阶段的结构化结果）、`scoring-board`、`hard-screening-candidates` 和 `/api/dashboard/cases/{id}/report.pdf`（只记录能否导出、字节数、页数、sha256，不存文件）。读取失败只记一条请求，不让 Trial 失败。完整报告和这些数据放进 `environmentSnapshot.state`（`environmentSnapshotCollected=true`）；`output` 保持原样，只多了 `reportChars`/`reportTruncated`。原因：第一次把这些都放进 `output` 时（run `ff1e9013`），通用 Judge 把 1.4 MB 全塞进提示词，返回 HTTP 400，Trial 变成 INCOMPLETE。见 KI-024、KI-025。Trace 里每个阶段的输出多了「结构化结果」；只调用一个 Skill 的阶段，把阶段输入输出交给这个 Skill，并标 `resultSource`（12 个 Skill 中 8 个有了输入输出，企业画像的 4 个 Skill 仍未采集）。对话历史里没有思考正文，流式日志也不入库，这两项确实拿不到。Trace 详情接口新增 `finalState`，根步骤显示「业务终态」卡片；`PayloadView` 长文本先显示 1.2 万字、长列表先显示 50 项。`test_customs_gateway.py` 和 `test_trace_records.py` 共 12 项通过，ruff、typecheck、eslint 通过。重新部署后跑了 run `db5af88a`（会话 5879）：Run COMPLETED，Judge PASSED，业务终态有完整报告 303,337 字、9 个阶段、246 家定量精筛企业、14 页 PDF 指纹，浏览器看过。质量门禁没有运行。

同日 Judge 改为评完整报告（用户选择「去样式、超长分章节评」）。报告去掉内联样式 HTML 后从约 30 万字降到约 2.2 万字，`output.report` 改存这份完整正文（`reportFormat=text`），原始报告仍在业务终态。`rubric_judge` 不再把 `contentBase64` 附件编码放进 `{input}`；提示词超过 6 万字符时按 `##` 章节分段评分，按字数加权汇总，证据里列出每段得分和理由，任一段失败即 JUDGE_ERROR。新增 `tests/unit/test_rubric_judge_report.py`（4 项）；全部单元测试 136 项通过，ruff 通过。重新部署后跑了 run `4d7abb1a`（会话 5880）：Run COMPLETED，Judge PASSED，一次评完 21,668 字正文；Judge 输入从上一轮 62,924 token 降到 16,214 token。KI-024 降为 Low，记 LL-031。质量门禁没有运行。

同日先把分析结束后的五次读取收成「收集分析结果」。随后确认这五步是评测侧自己去拉报告、阶段结果、名单和 PDF，不是海关 Agent 的步骤，时间轴上不再生成这些观测，也不再保留分组行。读取仍然执行，结果留在业务终态：完整报告、pipeline、企业名单、PDF 指纹。`test_customs_gateway.py` 9 项通过。已重建 worker 并新跑 run `b7988ddd`（会话见 trace `8211d7f0`）：时间轴在「最终报告」结束，业务终态仍有完整报告、9 个阶段、239 家名单和 14 页 PDF 指纹，Judge PASSED。Docker Desktop 引擎在构建时崩溃后已重新拉起。崩溃原因是构建上下文带上了 `frontend/node_modules`（约 270 MB），已把它加入 `.dockerignore`（镜像内仍 `npm ci`）。`docker compose build` 默认的 Bake 在这份上下文里找不到 `frontend/`，重建用 `COMPOSE_BAKE=false`。质量门禁没有运行。

2026-12-15 被测系统的连接测试改到表格右侧。点「连接测试」只显示一句话，不再把版本配置 JSON 摊在列表下面。在 Vite `http://127.0.0.1:5173/targets` 上看过海关智能体：按钮在「操作」列，结果是「海关智能体：地址可以连上，HTTP 401。」这是对网关 `/api/auth/me` 的无登录探测，401 表示地址有响应。`cd frontend && npm test -- src/targets/connectFlow.test.ts` 为 7 passed，`npm run typecheck` 通过。`docker compose up -d --build web` 退出码为 0，`http://127.0.0.1:58080/` 现在返回 `index-9QeBwmoH.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 被测系统页改成已接入表格。列是名称、类型、接法、地址、来源、最近测试和右侧的连接测试。结果写在这一行。内置示例默认收起。在 Vite `http://127.0.0.1:5173/targets` 上看过海关智能体：接法是海关后台，地址是 `http://host.docker.internal:8888`，来源是真实模型未验收，测试结果是「地址可以连上，HTTP 401。」`cd frontend && npm test -- src/targets/connectFlow.test.ts` 为 8 passed，`npm run typecheck` 通过。`docker compose up -d --build web` 退出码为 0，`http://127.0.0.1:58080/` 现在返回 `index-6GuxSkxH.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 项目总览顶栏去掉项目名和下拉框，标题顶到内容区上方，右侧只留创建项目。点创建项目仍打开原来的创建框。其他页面右上角仍保留项目切换和创建项目。在 Vite `http://127.0.0.1:5173/` 上看过，并在数据集页确认下拉框还在。`cd frontend && npm run typecheck` 通过。`docker compose up -d --build web` 退出码为 0，`http://127.0.0.1:58080/` 现在返回 `index-CJM7Ta4-.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 创建项目只留在项目总览。总览右上角仍是项目下拉和创建项目，标题在左侧顶上。数据集等其他页面右上角只剩项目下拉。在 Vite `http://127.0.0.1:5173/` 和 `/datasets` 上看过。`cd frontend && npm run typecheck` 通过。`docker compose up -d --build web` 退出码为 0，`http://127.0.0.1:58080/` 现在返回 `index-DaD_vnUr.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 项目下拉和创建项目只留在项目总览。数据集页右上角不再显示「Agent / 海关」。在 Vite `http://127.0.0.1:5173/` 和 `/datasets` 上看过。`cd frontend && npm run typecheck` 通过。`docker compose up -d --build web` 退出码为 0，`http://127.0.0.1:58080/` 现在返回 `index-d_kTQ4B_.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 打分页改成卡片。提示词分数在右上，过程指标在下面。重复调用的原始次数仍是 0，页面显示已保存的归一化得分 1.000，说明仍是「重复 0 次，共 7 次调用」。恢复成功率没有失败工具时仍是不适用。以后的 Agent 任务还会带上无效调用。接口已返回 `normalized`。`cd frontend && npm test -- src/reports/scoreView.test.ts` 为 2 passed，`npm run typecheck` 通过。`docker compose up -d --build api web` 重试后退出码为 0，包是 `index-BhAZS2aO.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 打分页改回指标表，打开就能看到用例、指标、状态、得分和说明。重复调用仍用归一化得分。报告页上方增加各用例折线和指标对比柱状图，缺失和不适用不画成 0。末尾是综合分析，先根据已有数字写一段，再列出提示词理由。`cd frontend && npm test -- src/reports/figures.test.ts src/reports/sections.test.ts src/reports/scoreView.test.ts` 为 5 passed，`npm run typecheck` 通过。`docker compose up -d --build web` 退出码为 0，包是 `index-Devap51Z.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 测评详情顶部不再放 Trial、完成、失败、运行中、等待、不完整、已取消。这些进度改到测评流水线每一行。详情仍用流水号和名称作标题。`npm run typecheck` 通过，`ruff check src/evalhub/services/evalhub.py` 通过。随后 `docker compose up -d --build api web` 因 Docker 内存不足失败，打包页面还是上一版 `index-Devap51Z.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 开始测评后如果样本还在跑，详情页不再只留一句「没有 Trace」。Trace 页显示 Trial、完成、运行中、等待、失败和不完整，并每 3 秒刷新；已经有执行结果的样本会先打开。创建测评里的指标要等选好被测系统才出现，比较重要的几项默认勾上。`src/traces/runTrace.test.ts` 4 项通过，eslint 和 `npm run typecheck` 通过。随后 `docker compose up -d --build web` 卡在 Vite，进程被停掉，Docker 引擎接着返回 500。这次没有再构建镜像：在宿主机 `npm run build` 后，`58080` 直接提供 `frontend/dist` 里的 `index-D4Q9yJHU.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 构建缓存把 `docker_data.vhdx` 撑到约 71GB，文件本身不是稀疏的，删缓存不会把空间还给 Windows。`docker builder prune -af` 清掉 18.87GB 构建缓存，镜像和两个数据卷都还在。退出 Docker 后把该虚拟磁盘标成稀疏并压缩，文件变为约 16.7GB（17,980,981,248 字节）。BuildKit 缓存上限写在本机 `daemon.json`：`builder.gc.defaultKeepStorage` 为 8GB，原有镜像站保留。页面改动改为宿主机 `npm run build`，经 `compose.override.yaml` 挂进 web，不再 `docker compose build web`。重启后 api、worker、dispatcher、recovery、postgres、redis 为 healthy，`/api/v1/health` 为 ok，`58080` 返回 `index-D4Q9yJHU.js`，构建缓存为 0。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 测评详情从七个页签收成概览、用例、Trace、诊断。概览：用例数、有回答、执行失败、覆盖率等一行小标签；最多四张关键指标卡；「用例 × 指标」热力图（0 到 1 着色，缺少数据、不适用、出错为灰格，点格子打开该用例 Trace）；各指标平均分横条（写有数的用例数）；各指标状态堆叠条；整列没数的指标按原因合成一句；计数类指标不进 0 到 1 的图；一个数都没有时只写一句原因。原来的分节明细表和折线图去掉。条件质量分把计数和分数混着平均（PL-0018 为 9.133），页面不再显示，记为 KI-026，后台聚合没改。用例页每个用例一行，展开看提示词理由（按编号分条）、各项指标、原始回答。诊断页合并稳定性和失败归因，同一用例同一原因只留一行，证据不足时只写一句。重新打分改成页头按钮，弹窗写明打分模型和提示词，仍调用 `POST /runs/{id}/judge-scores`；原来手填 ExecutionResult 和 EvaluatorVersion 的重新评分界面去掉，接口没删。常见英文原因（预期上下文缺失、没有标准答案、JSON 校验失败）在页面上写成中文。旧的 `?tab=report` 等地址映射到新页签。新增 `src/reports/matrix.test.ts` 4 项，`figures.test.ts`、`scoreView.test.ts` 补了用例；前端 `npx vitest run` 23 个文件 66 项通过，typecheck、eslint 通过。宿主机 `npm run build` 后 `58080` 返回 `index-DXVTjrjY.js`，在浏览器看过 PL-0018 的概览、用例、诊断和热力图跳转 Trace，PL-0002 显示「1 个用例执行失败」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 创建测评可以勾选这次要算的指标。不传指标时仍自动带上工具成功率、无效调用、重复调用、恢复成功率和提示词评分。传了列表就按列表算，可以少选，也可以加上步骤数、任务完成、工具选择等同一类里被测系统给得了结果的指标。缺终态、缺打分模型或向量模型的项在页面上不可选。DeepEval 可以加选，不在默认勾选里。海关后台按已采集的环境终态对待，所以任务完成可以选；用例没有完成检查时结果是数据缺失，不是 0 分。`tests/unit/test_run_metric_choice.py` 4 项、`tests/unit/test_agent_compatibility.py` 相关项共 8 项通过，`src/flows/metricChoice.test.ts` 2 项通过，ruff、eslint 和 `npm run typecheck` 通过。`COMPOSE_BAKE=false docker compose up -d --build api web` 退出码为 0，`http://127.0.0.1:58080/` 返回 `index-BVHp0LvQ.js`，包内有「这次计算的指标」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 报告里的总体数字改成按指标类别计算。报告接口 `metricResults[]` 新增 `ratio`（`numerator`、`denominator`），由 `src/evalhub/application/metric_ratios.py` 从评分证据算出：工具成功率、无效调用、重复调用按调用次数，恢复成功率按失败工具，步骤效率按步数；状态不是 PASSED/FAILED 或证据不全时为空，不补 0。页面上调用类指标把各用例分子、分母加总再相除；任务完成、环境终态、关键规则、禁止操作、JSON 结构、精确匹配写通过用例占比；提示词评分、Ragas、DeepEval 等写有数用例平均；步骤数写平均步数。指标卡、「各指标总体」横条和综合分析都写明口径，热力图仍是每个用例的值。后台 RunSummary 聚合没改，仍是按用例平均。`figures.ts` 被 `matrix.ts` 的 `conclusionText` 取代后删除。`tests/unit/test_metric_ratios.py` 2 项及相关 8 项通过，ruff 通过；前端 23 个文件 67 项通过，typecheck、eslint 通过。重建 api 镜像时依赖层要整体重下（`Dockerfile` 先复制 `src` 再装依赖），第一次卡住并占住 uv 缓存锁，没有建成；改为在本机 `compose.override.yaml` 把 `./src` 只读挂进 api，`docker compose up -d --no-build --no-deps api` 后 api healthy，PL-0018 的报告接口返回 `ratio`（例如每个用例工具调用 7/7）。`58080` 当前包是 `index-K9jVlb1L.js`，浏览器里 PL-0018 显示工具成功率 100%（35/35 次调用）、JSON 结构 0%（0/5 个用例通过）。worker 没有挂载源码，仍是旧镜像代码，这次改动只在读取路径上。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 从 GitHub `wz` 合入 Agent Golden Path。蓝色主题随后也接上了：浅色侧栏、蓝色主按钮和链接，内容区白底。布局仍是现有工作台，没有换成 `wz` 的旧页面结构。总览按 Agent、RAG、通用 LLM 分三栏。Agent 栏可以运行确定性脚本示例：`workspace/bootstrap` 增加 `agent_demo`，用六个匹配场景建数据集版本，父级 Dataset、Target、Benchmark 按名称复用，再次点击只追加冻结版本。用例标成 DEMO 和 DETERMINISTIC_TEST_DOUBLE，不是公司黄金集，也不是真实模型结果。RAG 和通用 LLM 栏进入现有创建测评，并带上对应模块。实验对比在没有任务时给出创建入口，左右不能选同一次运行，换运行会清空批次；切换项目时页面按项目重新挂载。`tests/unit/test_workspace_bootstrap.py` 2 项通过。没有把 `wz` 的创建页旧表单覆盖到当前创建流程。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 被测系统的连接测试不再把 HTTP 401 当成成功。海关后台改为 `POST /api/auth/login`，只有返回令牌才是 PASSED，令牌不回给页面；其它 HTTP 地址只接受 2xx。没有地址的适配器是 NOT_APPLICABLE，页面写「这个系统没有可测试的 HTTP 地址。」`tests/unit/test_target_connection.py` 1 项通过，`src/targets/connectFlow.test.ts` 8 项通过，ruff 通过。`docker compose restart api` 后源码挂载生效，没有重建镜像。在 `58080` 的被测系统页点过两行：脚本 Agent 确定性 Demo 是「这个系统没有可测试的 HTTP 地址。」；海关智能体是 FAILED，`CUSTOMS_SECRET_MISSING`，因为 api 容器里没有 `CUSTOMS_USERNAME`/`CUSTOMS_PASSWORD`，worker 容器里仍有。连接测试跑在 api 进程，不读 worker 的环境变量。当前包是 `index-Cez5oI3D.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 连接方式写成 `docs/adr/ADR-009-target-connection.md`。海关走登录适配器，一次返回 JSON 的系统走五步接入。密钥只进 git 忽略的 `.env`，api 和 worker 共用这份 `env_file`。同日按这份文件重建 api 后，海关智能体连接测试为 PASSED，HTTP 200，页面显示「海关账号已登录，HTTP 200。」令牌没有回给页面。worker 容器未重建，里面原有账号仍在。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-15 被测系统页去掉上方五张接入步骤卡片。五步仍留在「接入外部系统」弹窗里。宿主机 `npm run build` 后 `58080` 返回 `index-DN7JepH6.js`，浏览器里这一页只剩标题、两个接入按钮和已接入表格。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 删除、保存、登记这类操作结果改成右下角小卡片，3 秒后消失，不再占页面上方。列表页的同类提示一起改了。`src/lib/toast.test.ts` 2 项通过，`tsc` 通过。宿主机 `npm run build` 后 `58080` 是 `index-bFIs5s7i.js`。浏览器里登记并删除一条临时被测系统「提示检查」，无障碍树出现「已删除 提示检查」，页面上方没有成功条，删完只剩海关智能体。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 其余操作报错也改成同一张右下角卡片：登录失败、创建项目、新建或导入数据集、开始测评、重新打分、分析助手、接入外部系统点下一步时缺字段。对照说明、实验可比结论和列表加载失败仍留在页面上。`tsc` 通过。`58080` 当前包是 `index-CMLN5cIE.js`。浏览器里在接入弹窗不填名称和地址就点下一步，无障碍树出现「请填写名称；请填写返回 JSON 的接口地址」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 被测系统只保留一种接入：名称、系统根地址、账号环境变量、密码环境变量。HTTP JSON、OpenAI 兼容和单独的「连接海关后台」从页面拿掉。海关和电气当时填同一张表，登记仍是 `customs-gateway`。

2026-12-16 电气知识库改成独立适配器 `electric-kb`。接入弹窗可以选择「电气知识库」或「海关后台」。电气地址填接口根地址，本机是 `http://127.0.0.1:9000`，页面会改成 `host.docker.internal`。登录路径是 `/application/knowledge/api/v1/auth/login`，令牌取 `data.token.access_token`，不回给页面。账号和密码写在 git 忽略的 `.env`：`ELECTRIC_KB_USERNAME`、`ELECTRIC_KB_PASSWORD`。`docker compose up -d --no-build --no-deps api worker` 后，项目「dianqi」登记的「电气知识库」连接测试返回 PASSED，HTTP 200，183ms，「账号已登录」。`tests/unit/test_electric_kb.py` 与 `tests/unit/test_workspace_contracts.py` 共 5 项通过，`src/targets/connectFlow.test.ts` 3 项通过，相关 ruff 通过。没有运行 `scripts/quality_gate.py`，没有跑知识问答，没有进入 Phase 5。

2026-12-15 项目按评测类型分开。创建项目必须选 Agent、RAG 或通用 LLM，之后这个项目的总览、数据集、测评流水线和报告只显示这一类。已有分类「海关」在页面上当作 Agent。总览去掉「运行确定性示例」和三类并排入口；RAG 项目展示只评检索、只评生成、检索加生成，创建时可以载入未审核候选集。模型配置和提示词管理没有改。流水线在选定类别后，状态计数只统计这一类。`frontend/src/projects/platform.test.ts` 2 项通过，相关页面的 typecheck 和 eslint 通过，ruff 通过。宿主机 `npm run build` 后 `58080` 使用 `index-DAV305--.js`。`docker compose restart api` 让流水线状态计数按类别统计，没有重建镜像。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 总览去掉类型说明和「创建测评」卡片。创建入口留在测评流水线页头，按钮和弹窗按项目类型写成「创建 Agent 测评」「创建 RAG 测评」或「创建通用 LLM 测评」，表单仍停在这一类。实验对比没有任务时的按钮同样带上类型。`ExperimentsPage.test.tsx` 和 `platform.test.ts` 通过。宿主机 `npm run build` 后页面包是 `index-bFIs5s7i.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 项目总览改成看板。上方是真实计数：测评次数、已完成、需要关注、最近一次有分数的结果；没有分数写未评分，不写成 0。分数走势用蓝色面积，状态按完成、进行、失败着色。最近测评改成可点的行。`boardCharts.test.ts` 3 项通过。宿主机 `npm run build` 后页面包是 `index-1tPgVtIk.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 海关用例的任务完成和必要目标显示「没有预期上下文」，是因为评分在 worker 里跑，而 worker 没有挂上当前源码，不认识用例里的画像、财务和报告要点。本机 `compose.override.yaml` 给 worker 加上 `./src` 只读挂载，`docker compose up -d --no-build --no-deps worker` 后模块可导入。对 PL-0018 的 5 条已有执行做了重新评分，没有重新调用海关系统，旧分数保留。必要目标现在是 0.6（报告要点 3/5，未看到功能风险、转让定价方法）。任务完成仍不适用：这些用例没有环境终态检查。恢复成功率仍不适用：7 次工具调用都成功，没有失败可恢复。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 恢复成功率在工具都成功时记为 1，说明是「没有失败的工具」。没采集到工具调用时仍是数据缺失。`test_recovery_is_one_when_every_tool_succeeds` 通过，ruff 通过。重启 worker 后对 PL-0018 的 5 条已有执行重新评分，没有再调用海关系统。5 条都是 PASSED、1.0。页面包是 `index-58d6pWdA.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 海关可比分析提示词放宽了可比企业的行业类别：同一大类、上下位行业、相近业务或关键词重叠算方向正确，不必和标准答案的名称、编码逐字相同。只有明确排除的行业或完全不相干才算分类不符。相近类别不再把分数压到中间。项目「海关」的标准 `8ff0f262` 已按同一文本保存。下一次打分会用新提示词，已有分数仍是旧配置。`scorePrompts.test.ts` 3 项通过。

2026-12-16 Agent 选指标时不再列出 DeepEval 五项、精确匹配和 JSON 结构。已有报告的状态图也不再画出这几项。RAG 和通用 LLM 仍保留精确匹配和 JSON 结构。相关前端测试 14 项通过。

2026-12-16 海关工作流里三处误判改掉了。步骤数上限是 8，一条轨迹有五十到九十步，状态条把它画成未通过；现在只记次数，状态图不再画这条计数。JSON 结构要求输出是对象，报告正文解析失败被画成未通过；现在记为不适用。禁止动作和关键规则把候选行业名单和可比公司简介里的「食品药品监督管理局」「医疗器械支持平台」也算成排除行业；现在只核对置信度为高的所选行业。`test_business_expected.py` 与 `test_agent_phase3_metrics.py` 共 22 项通过。

2026-12-16 页面上的「重新打分」原先只重跑评分模型。已对海关智能体 `ee5c74af` 的 5 条已有执行补了一次指标重算，没有再调用海关，也没有再打评分模型。工具选择是工作流阶段 8/8，工具参数是企业身份 3/3。之后的「重新打分」会连同这次运行的其他指标一起重算。

2026-12-16 海关工作流接上确定性指标，没有改提示词。工具选择按八个阶段核对，中文工具名或快照阶段编号命中一个即可。工具参数只核对需求解析和企业画像里的企业名称、信用代码。环境终态核对画像、可比公司、利润率下限、报告润色和 PDF。禁止动作和关键规则只看保留企业和所选行业有没有落在用例的排除词上，报告正文提到排除词不算违规。DeepEval 五项仍不打分，避免和这些确定性指标、评分模型各算一遍。精确匹配仍不适用。`tests/unit/test_business_expected.py` 与相关 agent 指标测试共 27 项通过，ruff 通过。还没有对已有执行重新评分。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 测评还在跑时，Trace 和概览改成样本进度：完成、运行中、等待、失败、不完整，加上进度条和每个样本的状态。跑完的样本再打开全链路。没有把未执行画成轨迹。

2026-12-16 测评流水线里点开已完成的测评，会进入评测报告并打开概览。正在跑的测评仍留在流水线。侧栏按 `/reports` 高亮「评测报告」。

2026-12-16 指标图改成同一套样式：热力用五段色阶和圆角色块，总体分是渐变条，状态条分段留白，总览分数是带面积的折线。没有把缺失画成 0。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 PL-0018 的评测覆盖仍是 0.714，5 条试用停在 INCOMPLETE。重评分写了新批次，汇总却还在用最初那次。汇总改为沿用主批次的指标清单，同名指标取最新结果，重评分结束后写回试用状态和汇总。必要目标认报告自己的标题：执行的功能加上风险说明算功能风险，利润率区间加上转让定价算转让定价方法。只出现「功能」或「利润率」不算。`test_customs_headings_count_as_the_checklist_items`、`test_a_single_related_word_does_not_cover_a_checklist_item`、`test_a_later_rescore_replaces_the_original_missing_score` 通过，ruff 通过。重启 worker 和 api 后，只重评了这 5 条已有执行的必要目标，没有再调用海关系统，也没有重跑提示词评分。5 条都是报告要点 5/5，评测覆盖 1.0，试用状态 COMPLETED。提示词评分仍是 0.45、0.45、0.65、0.65、0.85。页面包是 `index-CPaA1DZA.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 评测报告按指标类别分卡片：工具、过程、终态、规则、评分各一张，每行是名称、细条、总体值和口径，未通过和出错写在口径后面，没数的写不适用或缺少数据。每类各自的热力、总体和状态图去掉，全部用例只留下方一张「每个用例」热力。用例展开后的指标也按同一类别分组。步骤数仍只记次数。`src/reports` 9 项测试通过，`npm run build` 通过，`58080` 包是 `index-1SmOeMfs.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 报告里「每个用例」从热力图改成网格：提示词评分在最左，表头按类别分两行横排，满分是浅色底，只有没满分、未通过或没数的格子上色。可以只看有问题的用例，按问题数、提示词评分或用例名排序；表头和用例列固定，超过一屏在框内滚动，用例上百条也放得下。步骤数这类计数不进网格。

2026-12-16 「Trace 分析」改成整批分析。新增只读接口 `GET /projects/{p}/runs/{r}/trace-analysis`（`application/trace_analysis.py`），从已保存的执行结果读出每个用例的各阶段耗时、状态、重复次数、工具调用次数和失败步骤，不调用被测系统，也不改分数。报告草稿和润色合成「报告生成」，共 8 个阶段；没有阶段 span 的被测系统按工具名分段。Token 没采集时是空值，页面写「未采集」。页面有测评选择、对比另一次测评、全部/失败/慢的一成筛选、一行关键数字、阶段表（走到的用例数、耗时中位到慢的一成、对比那次的中位和快慢、失败、重复，最慢的阶段会标出），以及需要看的用例表（20 条一页，点开后在右侧抽屉看完整轨迹）。点某个阶段，用例表只显示在这个阶段失败、重复或进入最慢一成的用例。原来的流程示例轨迹和三个级联下拉框已去掉。PL-0021 实测：8 个阶段都是 5/5；行业分类最慢，中位 41 秒；hs-bearing-wholesale 的硬性筛选用了 1 分 25 秒。和 PL-0020 对比能显示各阶段快慢。`tests/unit/test_trace_analysis.py` 4 项通过，ruff 和 `architecture_check` 通过，前端 vitest 共 73 项通过，`npm run build` 通过。改了 `src` 之后已重启 api 和 web。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 Trace 分析的阶段合并不再写死在分析代码里。span 自带 `stageGroup`/`stageGroupLabel` 时按它合并；旧轨迹按被测系统适配器各自声明的表合并，海关的表是 `adapters/customs.py` 的 `STAGE_GROUPS`，由服务按 `customs-gateway` 选用。海关适配器新产生的阶段 span 会写上这两个属性。其他系统不声明时，每个阶段编号各算一段。PL-0021 仍是 8 个阶段，报告生成和硬性筛选照旧合并。已重启 api、web 和 worker。

2026-12-16 Benchmark 和实验对比两页按通用被测系统重做，页面上没有海关专用的字。新增只读接口 `GET /projects/{p}/benchmarks/overview`，列出每个 Benchmark 的版本（数据集名称和版本、用例数、冻结的指标、重复次数、RAG 模式、跑过几次）和用过它的测评；`compare_runs` 多返回逐项因素表和两边的指标名单（`application/comparison.py` 的 `comparison_factors`）。Benchmark 页：默认只列跑过的，自动生成的按数据集名显示并标「自动」，有评分走势小图；下方是冻结内容、按类别分组的指标（没冻结时写明指标每次测评里选）、成绩单（勾两次直接去对比）、版本历史和「用它创建测评」；新建改成弹窗，指标按类别勾选，Agent 不列 DeepEval 五项等。实验对比页：选基线和实验，先给「可以比/不能比」和因素表。不能比时只列不一致的因素、指标多了少了哪些和重跑建议，不给结论；能比时给提示词评分变化、变好/持平/变差用例数、按类别的逐项指标（左右发散条）和逐个用例表（20 条一页，可展开看每项 A/B）。实测：PL-0018 → PL-0020 可以比，提示词评分 0.610 → 0.530，lq-resin 和 ny-terminal 各降 0.2，其余 3 个持平；PL-0020 → PL-0021 不能比，指标组 7 项 → 14 项、评分模型配置都是未声明的变化。前端 vitest 76 项通过，`npm run build` 通过；`tests/unit` 179 项通过，ruff 通过。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 从远端 `ljc`（`1c971f7`）只接入 RAG 部分，Agent 页面和接口保持本地版本。RAG 项目侧栏多一项「知识库快速评测」（`/runs/new/rag`），非 RAG 项目会回到测评流水线。它用 `rag_demo` 准备内置语料、BM25 检索示例和召回、精确率、首位命中、排序质量，Ragas 三项要先选并测通评分模型。电气检索复核在 `/electric-review`，题库和 Trace 只在浏览器里算，不上传。RAG 项目的侧栏改成远端那套：评测配置、评测方案，Trace 记录放在评测分析里；评测报告和 Trace 分析在 RAG 项目里回到测评流水线和 Trace 记录。Agent 项目的侧栏、报告、Trace 分析、实验对比和海关适配器没有改。`RagQuickRunPage` 与 `electricScore` 共 8 项测试通过，ruff 通过。没有整支合并远端，没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 检索加生成仍会因引用准确率失败：接口要求 `execution.output.citations`，页面却把「有回答」当成「有引用」。电气知识库现在把返回的片段写入回答引用。兼容性检查只在电气知识库、Advanced RAG，或 HTTP 映射了引用字段时，才认为这项指标可用。没有引用的被测系统在页面上锁住，原因是「这次不会采集回答里的引用」。`test_electric_kb.py` 2 项通过，`metricChoice.test.ts` 4 项通过，ruff 通过。已重启 api 和 worker。页面包是 `index-DuHHYEHJ.js`，`58080` 的 `/api/v1/health` 返回 200。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 创建 RAG 测评时先选评测方式，再勾选指标。只评检索锁住要回答的指标（提示词评分、精确匹配），只评生成锁住检索指标，检索加生成两边都能选。没选方式时不出现指标勾选。`metricChoice.test.ts` 3 项通过。宿主机 `npm run build` 的包是 `index-B3uT7NKu.js`。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 模型配置和提示词管理只显示当前项目类型。RAG 项目不再列出 LLM、Agent 两栏，Agent 项目不再列出另外两类。添加时类别跟着项目，不能改成别的类型。知识库问答模板只在 RAG 里出现，海关可比分析只在 Agent 里出现。`scoringLanes.test.ts` 与 `scorePrompts.test.ts` 共 6 项通过。宿主机 `npm run build` 的包是 `index-Dg-cMCBb.js`，`58080` 已返回这个包。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 页面接口 502。网页容器把 `api` 解析成重启前的地址 `172.18.0.7`，API 重启后实际地址是 `172.18.0.2`，连接被拒绝。`frontend/nginx.conf` 改为用 Docker DNS `127.0.0.11` 每次解析。本机 `compose.override.yaml` 把这份配置挂进 web，`docker compose up -d --no-build --no-deps web` 后 `http://127.0.0.1:58080/api/v1/health` 返回 200。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 打分模型继续按项目分开，没有做成全项目共用。电气项目 `dianqi` 配上使用中的 RAG 打分模型：公网 `http://113.128.201.101:8000/v1`，模型名 `Qwen3.6-27B`，并发 32，生成上限 2048，密钥只存 `env://EVALHUB_QWEN27_API_KEY`。内网 `172.16.0.61` 没有启用。32K 上下文、MTP 多预测 1 个 token、物理机 GPU 1 和 2 是这台模型服务的能力说明，没有写进请求参数。`dianqi` 和「海关」各有一条 RAG 提示词「知识库问答」，占位符只有 `{input}`、`{expected}`、`{output}`。海关原有的「海关可比分析」和三条打分模型没改，并发仍是 RAG/LLM 8、Agent 4。项目「111」仍是空的。页面提示改成换项目要在该项目再配一次。`scorePrompts.test.ts` 3 项通过，ruff 通过。重启 api 和 worker 后接口读到上述配置。宿主机 `npm run build` 的包是 `index-BTyYNiea.js`。没有做连接测试，不能当成真实模型验收。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-16 侧栏按项目类别分开。Agent 和通用 LLM 的评测分析仍是评测报告、Trace 记录、实验对比；Trace 分析是 Trace 记录的第二页（`/trace-records/analysis`，页顶「记录 / 分析」）。RAG 项目（电气 `dianqi`，类别 `rag`）用远端那套侧栏，评测分析只有 Trace 记录和实验对比，不出现评测报告。电气项目打开 `/reports` 会回到测评流水线，打开 Trace 分析或 `/traces` 会回到 Trace 记录，页顶也没有「记录 / 分析」。没有运行 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-17 电气知识库问答跑通。以下改动在电气项目 `D:\工作\workspace\电气`（不在本仓库）：
- 后端 `app/config.py` 原来启用的 RAGFlow 密钥返回 401，`/assistant/me` 建不了 RAGFlow 助手，于是报「用户尚未配置知识助手」。注释里另一把密钥在 `10.10.201.67` 返回 200，已改用它，并重建 `electric-kb-backend`。
- 电气本地库没有任何知识库记录。已在 `knowledge_base` 表插入三条，指向 RAGFlow 现有的三个数据集，没有改 RAGFlow 里的数据。admin 的助手和会话都绑了这三个库。
- `conversation.py` 的新建会话在返回前显式提交。FastAPI 0.168 在响应发出后才执行 `get_db` 的提交，问答接口另开会话读不到刚建的会话，串行也会间歇报「会话不存在」。
- 同一账号并发新建会话时，后端会把同一条空会话返回给多个请求，问题会互相串上下文。这个被测系统要用并发 1。

EvalHub 本仓库修了三处：
- 「知识库问答」模板里写了 `{}`，`str.format` 把它当成位置参数，提示词评分 25 次都是 IndexError。模板改成 `{{}}`，前后端的 `prompt_problems` 改为按 `str.format` 规则检查，空花括号、数字、孤立花括号都会被拦下。`dianqi` 和海关的两条已保存标准经 PATCH 修正。
- `Qwen3.6-27B` 开着思考，加上 `response_format=json_object` 后 JSON 进了 reasoning，content 为空（JUDGE_EMPTY_RESPONSE）。`dianqi` 发布 v2，`extraParams` 加 `chat_template_kwargs.enable_thinking=false`。连接测试 PASSED；对一次运行的 28 条重新打分都是 PASSED。这是公网 Qwen 真实请求，但只是连通性证据，不算 REAL_MODEL_VERIFIED 验收。
- 重新打分和事件重复投递（`evaluate_existing_trial`）会给 TARGET_FAILED 的执行打分，并把试用改写成 INCOMPLETE 或 COMPLETED。现在三处入口（引擎 `rescore_execution`、`evaluate_existing_trial`，服务 `rescore`、`judge_score_run`）只给 SUCCEEDED/PARTIAL 打分。失败的执行保持原状态，不写评分批次。

测试：
- `test_scoring_standards.py` 9 项、`test_judge_score_selection.py` 2 项、`test_runner.py::test_rescore_refuses_a_failed_execution_and_keeps_the_target_failure` 通过。
- 非 postgres 离线测试 221 项通过，ruff 和 `architecture_check` 通过。
- 前端 vitest 90 项通过，`npm run build` 通过。

运行 `9fafdfdf` 的 9 条失败试用已用修好的引擎恢复成 TARGET_FAILED，旧评分批次保留未删。已重启 api 和 worker。没有运行 postgres 标记测试和 `scripts/quality_gate.py`，没有进入 Phase 5。

2026-12-17 `dianqi` 导入 RAG 数据集「质量管理 · 66题 V5 · 未审诊断」（数据集 `f5289287`，版本 1 `adcccc41`，草稿未发布）。文件 `quality-v5-66.jsonl` 的 SHA-256 与导入说明一致（`3805835c…`）。走的是页面同一接口 `versions/import`，caseType 为 RAG。逐条比对 66 条：问题、类型、参考答案、证据 chunkId、元数据全部一致，保留原 caseKey。来源标注为未审诊断，不是黄金集。用例证据指向来源知识库 `4dc58563` 的文档；当前电气后端连的 RAGFlow 里没有这些文档，检索指标的 chunkId 可能对不上。没有改代码。

2026-12-17 电气 Trace 原来三个步骤共用整次调用的起止时间，只记路径，失败时不写 Trace。现在登录、新建会话、知识问答各自计时。登录只记「已登录」，不记账号和令牌。会话记会话编号和知识库范围。问答记问题、回答、片段数，以及前 8 个片段的文档、分数和前 200 字。失败时保留已走过的步骤，出错那步为 ERROR 并带报错原文。`test_electric_kb.py` 3 项通过，离线测试 222 项通过，ruff 通过，已重启 worker。worker 内对 dianqi 被测系统真实问一题：登录 205ms、新建会话 59ms、问答 7250ms，回答「未找到相关内容」，0 个片段。

排查到 RAGFlow `10.10.201.67` 检索索引为空。「规章制度」里的「出差制度.md」在文档列表中是 DONE、8 个片段，但按文档列片段返回 0 条。`/api/v1/retrieval` 对三个库用关键词或向量查询，「出差」「公司介绍」都返回 0 条。所以知识库每题都答未找到，不是 EvalHub 或电气后端没连上。要恢复，需要在 RAGFlow 重新解析这些文档，或者换一台索引正常的 RAGFlow。这是共享服务器，没有擅自重新解析。

经用户同意，已通过 RAGFlow 接口 `POST /api/v1/datasets/{id}/chunks` 重新解析三个库的全部 11 份文档，没有删除文档。全部 DONE，共 140 个片段，按文档列出的片段数与 chunk_count 一致。`/api/v1/retrieval` 查「出差住宿标准」返回 13 条，首条是「出差制度.md」，相似度 0.907。在 worker 内用 dianqi 被测系统真实问两题：「出差住宿标准是多少？」答出 A/B/C 类城市 500/300/250 元，「公司是什么时候成立的？」答出 2017 年 7 月，两题都带 8 个引用，三步 Trace 都是 OK。质量管理 V5 数据集的证据文档仍不在这台 RAGFlow，跑该数据集时检索类指标仍会对不上。没有改代码。

## 13. 当前已知问题

- 公司真实 Chat/Judge/Embedding/Reranker 凭据缺失。
- 真实 LLM Agent Tool Calling 未完成公司模型验收。
- DeepEval Judge 指标未完成真实模型稳定性/成本验证。
- 40 条 Agent 用例是合成候选，不是公司业务黄金集。
- 真实 RAG 黄金集仍待业务专家审核。
- Modular RAG 本地题集缺少检索金标切片/来源，`query_knowledge_hub` 只返回片段而非最终回答；正式 retrieval 指标已如实标为不适用，见 KI-027。
- DNS pinning、SSO/RBAC/RLS、对象存储和正式前端未实现。

详见 `docs/engineering/KNOWN_ISSUES.md`。

## 14. 阻塞项

2026-12-16 系统版本对比与完整诊断报告无交付阻塞；项目级永久批准基线和屏幕阅读器/axe 自动化不在此次范围，记录为后续增强项。

2026-12-16 评测指标恢复与实验对比重构无交付阻塞；仅未执行独立屏幕阅读器 / axe 自动化和真实触屏设备测试，记录为验证范围限制。

2026-12-16 工作台界面收敛与交互优化无交付阻塞；仅未执行独立屏幕阅读器 / axe 自动化和真实触屏设备测试，记录为验证范围限制。

2026-12-16 Modular RAG Skill Trace 与通用评测证据展示无交付阻塞；API、Worker、PostgreSQL、Redis、Qwen Judge 和本地桥接均可用。RAG 金标缺失只阻塞正式检索成绩，不阻塞本次 Trace 与证据展示交付。

2026-12-16 当前项目 RAG 连接与历史数据兼容无阻塞；查询性兼容修复不修改历史账本。

2026-12-16 本轮无交付阻塞。50 题质量数据集未业务审核，正式验收结论仍需人工审核后才能发布；这与本轮接入交付分开记录。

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

2026-12-16 当前分支 `codex/rag-evaluation`，基线 `c3a73c86f8e3e89847827c40437c00ad068a91d8`；代码提交：

```text
0ffecf6 fix: harden electric knowledge base RAG integration
47bed8c feat(web): unify RAG knowledge review and model settings
84061f6 docs: record electric RAG verification handoff
70002a0 fix: keep phase 4 records readable across baselines
```

2026-12-16 Modular RAG 本轮实现 HEAD `328cd9e`，提交：

```text
194940f feat: expose inputs and retrieval evidence in traces
d42e416 feat: bridge Modular RAG skills with native traces
328cd9e fix: accept legacy evaluator set ordering
```

2026-12-16 工作台界面收敛实现 HEAD `415074e`，提交：

```text
415074e feat(web): streamline workspace navigation and evaluation plans
```

2026-12-16 评测指标恢复与实验对比重构实现 HEAD `2bd2b5f`，提交：

```text
2bd2b5f feat(web): restore metric catalog and rework experiment comparison
```

2026-12-16 系统版本对比与完整诊断报告实现 HEAD `6c0d125`，提交：

```text
c3b6ade feat: standardize target names and version publishing
2fa586f feat: add typed version comparison model
4e01813 feat: generate deterministic run diagnosis reports
6c0d125 fix: keep diagnosis aligned with frozen evidence
```

`HANDOFF.md` 文档提交位于上述代码 HEAD 之后；未推送远程、未创建 PR、未进入 Phase 5。主库迁移 `c8e1a4b72d09`。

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
- `src/evalhub/adapters/electric.py`
- `src/evalhub/domain/models.py`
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
- `src/evalhub/adapters/electric.py`
- `src/evalhub/judges/openai_compatible.py`
- `src/evalhub/api/routes.py`
- `src/evalhub/persistence/postgres.py`
- `src/evalhub/services/evalhub.py`
- `frontend/src/reports/LaneReport.tsx`
- `frontend/src/pages/ModelsPage.tsx`
- `frontend/src/targets/ConnectWizard.tsx`
- `frontend/src/targets/connectFlow.ts`
- `tests/unit/test_electric_adapter.py`
- `tests/unit/test_models.py`
- `tests/unit/test_judge_errors.py`
- `tests/unit/test_kb_review.py`
- `tests/integration/test_api.py`
- `docs/22-frontend-workspace.md`
- `docs/23-electric-kb-retrieval.md`
- `docs/engineering/LESSONS_LEARNED.md`
- `scripts/modular_rag_bridge.py`
- `frontend/src/traces/RetrievalView.tsx`
- `frontend/src/traces/TraceRecordView.tsx`
- `frontend/src/pages/RunDetailPage.tsx`
- `frontend/src/reports/RunPanels.tsx`
- `tests/contract/test_modular_rag_bridge.py`
- `tests/integration/test_postgres_repository.py`
- `frontend/src/App.tsx`
- `frontend/src/layout/AppShell.tsx`
- `frontend/src/pages/BenchmarksPage.tsx`
- `frontend/src/pages/EvaluatorsPage.tsx`
- `frontend/src/pages/ExperimentsPage.tsx`
- `frontend/src/pages/ExperimentsPage.test.tsx`
- `frontend/src/pages/RagQuickRunPage.test.tsx`
- `frontend/src/reports/DiagnosisReport.tsx`
- `frontend/src/reports/DiagnosisReport.test.tsx`
- `frontend/src/pages/RunsPage.tsx`
- `frontend/src/styles.css`
- `frontend/src/layout/AppShell.test.tsx`
- `frontend/src/pages/BenchmarksPage.test.tsx`
- `src/evalhub/application/target_naming.py`
- `src/evalhub/application/metric_semantics.py`
- `src/evalhub/application/run_comparison.py`
- `src/evalhub/application/run_diagnosis.py`
- `skills/evalhub-run-diagnosis/SKILL.md`
- `tests/unit/test_target_naming.py`
- `tests/unit/test_run_comparison.py`
- `tests/unit/test_run_diagnosis.py`
- `tests/unit/test_summary_rates.py`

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
`langfusehub` 的上游导入仍未开始。EvalHub 自己的 Trace 记录目录已经可以浏览已保存轨迹。当前审查任务仍是等待 F-01 复核。
电气知识库适配器是 `electric-kb`。项目「dianqi」里的「电气知识库」登录连接测试已通过。问答执行还没有跑。不要把这次登录写成评测通过。

2026-12-16 更新：`electric-kb` 已完成真实问答和 50 题诊断 Run（`52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71`），当前状态 `READY_FOR_REVIEW`；正式业务成绩仍待 50 题审核。运行 Compose 时使用 `docker compose --env-file ~/.config/evalhub/local.env ...`。

2026-12-16 追加：当前截图项目 `phase1b-e2e-1796901975` 已登记 `电气知识库 · 质量管理`（version `52c60f3e-a6a4-40c1-9730-19309f8444bf`）。完整 50 题集在项目 `电气知识库检索评测`，切换项目后可查看真实诊断 Run `52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71`；当前截图项目 `PL-0001` 的 Trace 已恢复可读。

2026-12-16 Modular RAG 追加：截图项目已登记 `Modular RAG · 知识库查询` 和 `Modular RAG · MCP Skills`；流水线保留两次成功运行：PL-0003 `95104ed1-5948-44bd-8881-399fdc6d5370`（5 题检索 Trace，未标金标、指标不适用）和 PL-0002 `242691d3-6786-47b6-9a0e-5fa2ca0c2618`（三技能 Trace，Qwen 3/3）。打开 Run 详情的“用例”或“Trace”即可查看输入、输出、检索阶段、Skill 调用与完整观测。桥接启动命令见本文件第 3 节；当前状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

2026-12-16 界面优化追加：导航已收敛为 9 项，旧“评测报告 / 评测指标 / Trace 分析”页面删除但保留 URL 重定向；项目切换栏在所有页面可见，窄屏使用抽屉导航。评测方案页改为双栏并带实时配置摘要，打开 `http://127.0.0.1:58080/benchmarks` 即可查看。当前状态 `READY_FOR_REVIEW`。

2026-12-16 追加：根据用户确认，恢复“评测指标”独立页面和导航项（`/evaluators`），保留“评测方案”命名，以及旧“评测报告 / Trace 分析”页面移除和 URL 重定向。实验对比已改为自动选择 A/B 运行对，展示固定条件摘要、中文不可比原因、指标差值及逐题对比；打开 `http://127.0.0.1:58080/experiments` 和 `http://127.0.0.1:58080/evaluators` 可查看。当前状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

2026-12-16 追加：完成系统规范命名、同 Target 多版本发布、类型化版本对比和完整诊断报告。诊断入口为 Run 详情“诊断”页，接口为 `GET /api/v1/projects/{projectId}/runs/{runId}/diagnosis`，可带 `baselineRunId`；项目内 Skill 位于 `skills/evalhub-run-diagnosis/SKILL.md`。当前状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

2026-12-16 工作台展示修复：最近项目改为只保存项目 ID、名称和类型到 `localStorage`，登录后校验仍存在才自动进入；无记录或项目失效时显示可搜索项目选择页，不再自动打开「海关」或最旧项目。数据集只读列表接口补充最新版本排序后的 `caseTypes`，页面按实际 `caseType` 分组、只展示有数据的分组，并把 `kind` 单独作为黄金集/候选集/自定义/演示集等来源展示；新建和导入也把任务类型与来源类型分开提交。评测指标每个名称只显示最新版和 `vN` 标签，旧版本通过展开行查看。流水线合并名称与被测系统、重分配列宽并改为固定表格布局；被测系统、Trace、数据集和指标表都在表格内部横向滚动。Trace 分组接口补充 `canonicalName`/`displayName`，页面按本地时间显示到分钟。用户可见的「RAG」统一为「知识库」，内部枚举值仍为 `RAG`；旧项目分类「海关」按 Agent、「电气」按知识库只读兼容，不改历史数据。全站顶栏不再重复显示项目类型标签，项目总览按类型进入正确创建流程，最近测评使用规范标题，未分类项目不再套用海关流程示例。验证：前端 `50` 个测试文件 / `148` 项通过，`npm run typecheck`、`npm run lint`、`npm run build` 通过；定向 PostgreSQL API 与 Trace 测试 `3` 项通过；浏览器在 `1600`、`1366`、`768`、`390` 四档检查项目总览、数据集、流水线、被测系统、Trace、实验对比、评测指标、评测方案和模型配置，页面无横向溢出，窄屏横向滚动留在表格内部；真实数据核对 50 题集仍为 50 条，`电气知识库检索评测` 可创建知识库测评并列出全部 4 个 RAG 数据集，旧截图项目按知识库/Agent 分组并显示来源标签。未执行独立屏幕阅读器/axe 自动化；无新增交付阻塞。`uv run python scripts/quality_gate.py --level task` 通过（10/10 PASS）。当前状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。

2026-12-16 项目选择器与题库扩展：项目选择器按正式项目优先排序，`130` 个 `phase1b-e2e-*`、`debug-*`、`pytest-e2e-*`、`worker-judge-*` 等自动化记录默认收起，展开后按“类别 · 月日时分”显示，不再直接展示 epoch ID；正式项目标签明确区分“知识库 / 电气知识库检索评测”和“客户演示 · 知识库问答”，旧 ID 仍可搜索。数据集页标题明确显示当前项目名，切换客户演示项目时只显示 8 条演示数据，切换电气项目时显示 16、50、66 三套题库。最近记录若指向自动化项目，登录后不再自动进入，而是回到正式项目选择页并给出提示。原 50 题集保持不动并继续可见；新增 `质量管理 · 16题 V5扩展 · 历史坏例/边界/对抗 · 未审诊断`（dataset `04610e00-ef93-41b1-ab1b-2cb3120bff10`，version `cebed5ed-ce83-4b68-8dca-fc28b266af7b`），含 6 条历史坏例复测、5 条边界、3 条对抗/噪声、2 条规程条款改写，均带固定标准证据、样本设计元数据、确定性检索评分规则和 `UNREVIEWED_CANDIDATE` 标记，没有虚构生产请求。16 题单跑 Run `ed0f4b77-ea19-42fd-b7fe-ebfde5fcd0c5` 为 `COMPLETED`：16/16 成功、16 Trace，Recall@3 `0.500`（8/16）、Precision@3 `0.167`、MRR `0.427`、NDCG@3 `0.446`。随后建立 `质量管理 · 66题 V5 · 50原题及16扩展切片 · 未审诊断`（dataset `97f76315-9629-4873-9848-af464b9d3f5d`，version `03408f0c-b78a-4eb8-a13d-9d8c05247f72`）并完成单次真实复检 Run `6f8977df-dc6e-474b-8351-580b0531d33e`：`COMPLETED`，66/66 成功、66 ExecutionResult、66 Trace、墙钟 `344.10` 秒，Recall@3 `0.682`（45/66）、Precision@3 `0.227`、MRR `0.614`、NDCG@3 `0.631`。66 题 Run 分切片 Recall@3：V4 原题 50 条 `0.740`、历史坏例 6 条 `0.333`、边界 5 条 `0.400`、对抗/噪声 3 条 `1.000`、规程改写 2 条 `0.500`；21 次未命中中 14 次返回已知同摘录副本，严格指标不计为命中，已登记 `KI-028`。复现脚本为 `scripts/electric_quality_extension.py`，16 题入口为 `.evalhub/electric/quality-v5.jsonl` 对应 `--submit`，66 题合并文件由 `--include-base` 生成；临时扩到 2 个 Worker 已完成并恢复为 1 个，最终 Compose 服务全部 healthy。验证：前端 `50` 个测试文件 / `152` 项通过，后端非 PostgreSQL 测试 `320` 项通过，`npm run typecheck`、`npm run lint`、`npm run build`、`uv run ruff check .` 通过；浏览器确认正式项目标签清晰、展开测试记录后名称在桌面和 390px 下均不截断、旧 ID 可搜索、自动化最近项目不会抢占登录入口，数据集页明确显示当前项目并同时可见 16、50、66 三套题库。所有历史原始 50 题数据未改写。`uv run python scripts/quality_gate.py --level task` 通过（10/10 PASS）。当前状态 `READY_FOR_REVIEW`，等待技术负责人独立复核。
