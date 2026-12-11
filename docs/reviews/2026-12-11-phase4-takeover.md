# EvalHub 首次接管与 Phase 4 独立审查

> 审查日期：2026-12-11  
> Task ID：`TAKEOVER-2026-12-11-PHASE4`  
> 审查结论：`NEEDS FIX`

## 一、审查对象

| 项目 | 实际值 |
|---|---|
| 分支 | `main` |
| HEAD | `c9c354f86a5029ff1d3d63b60a3352a1bd6242e6` |
| 最近提交 | `docs: refresh handoff metadata after phase 4 delivery` |
| 工作区指纹 | `dc622b982f130a14e8a14f7d1b0482a286b207aa18b056ccec03e58b23431cd8` |
| 数据库 Head | `a9d2e4f6b801` |
| 工作区状态 | Dirty；Cursor 正在修改前端和 Handoff |
| 审查范围 | Phase 3 已提交实现、Phase 4 已提交实现、当前前端 dirty 快照、治理脚本和运行服务 |

当前并非稳定提交快照。`HANDOFF.md`、`docs/22-frontend-workspace.md`、7 个前端页面/
布局文件和 3 个新增前端文件处于未提交状态。结论只适用于上述指纹；Cursor 后续修改
必须重新审查。

## 二、当前真实状态

### 已实现并有源码证据

- RAG、Agent 和通用 LLM 共用 `EvaluationRunner`、`Trial`、`ExecutionResult`、
  `EvaluationBatch`、`EvaluationResult` 和 `Score`。
- `TargetInput` 与 `EvaluationContext` 分离；Generation-only Gold Context 注入需要
  TargetVersion 显式授权。
- PostgreSQL Claim、Lease、Heartbeat、Fencing、Transactional Outbox、Recovery 和
  Trial/Provider Advisory Slot。
- ExecutionResult 与评分分账；Rescore 复用 ExecutionResult。
- Ragas 0.4.4 和 DeepEval 4.3.7 可选插件、JudgeProvider 桥接和特殊错误状态。
- Agent Tool Calling Loop、隔离 Mock Environment、终态快照和写工具幂等保护。
- Phase 4 工作台通过真实 API 构建，覆盖项目、数据集、Target、Benchmark、Run、
  Report、Trace、稳定性、失败归因和 Rescore。
- 管理员令牌只保存在创建项目表单状态；项目令牌保存在 `sessionStorage`。

### 软件已实现但存在审查问题

- Phase 4 工作台可运行，但 Trace Tree 的实际层级表达和窄屏导航仍需修正。
- Ragas 依赖隔离在 Adapter 层存在，但 Worker 初始化层仍可能把缺依赖升级为平台失败。
- Phase Gate 可执行，但尚未覆盖前端工程检查、运行镜像新鲜度和 Phase 4 路由存在性。

### 尚未完成或外部阻塞

- 公司真实 Chat、Judge、Embedding 和可选 Reranker 未配置。
- 真实 LLM Agent、DeepEval Judge、Ragas 真实模型稳定性和真实 RAG 质量未验收。
- RAG/Agent 候选集未完成业务专家审核。
- Compose `web` 服务未运行，`58000` API 镜像不包含 Phase 4 `evaluation-view` 路由。
- 未进入 Phase 5，也不应自动进入。

## 三、当前核心架构

```text
Web / CLI / API
  -> FastAPI
  -> Application Services
  -> PostgreSQL + Transactional Outbox
  -> Redis / Celery
  -> EvaluationRunner
  -> TargetAdapter / Environment / Collector
  -> Evaluator / JudgeProvider / Ragas / DeepEval
  -> ExecutionResult / EvaluationBatch / Score / Report
```

实际目录：

- 后端：`src/evalhub/`。
- 前端：`frontend/`，React 19、TypeScript、Vite、Ant Design、ECharts。
- 迁移：`migrations/versions/`，当前 Head `a9d2e4f6b801`。
- 测试：`tests/unit/`、`tests/contract/`、`tests/integration/`、`tests/e2e/`、
  `tests/harness/`。
- 主要依赖：Pydantic、FastAPI、SQLAlchemy 2、Alembic、PostgreSQL、Redis、
  Celery、HTTPX；Ragas 0.4.4 和 DeepEval 4.3.7 为可选依赖组。

核心依赖方向未被违反：Domain、Protocols 和 Runner 的架构检查未发现 FastAPI、
SQLAlchemy、Celery、Redis、Ragas 或 DeepEval 依赖。

## 四、功能矩阵

| 能力 | 当前状态 | 证据 |
|---|---|---|
| RAG Retrieval/Generation/End-to-End | 软件实现完成 | 源码、契约、PostgreSQL E2E |
| RAG Ragas 五指标 | 插件契约完成 | fake model 与可选依赖契约 |
| Agent Tool Calling/Trace/环境终态 | 软件实现完成 | 单元、契约、PostgreSQL E2E |
| Agent 多 Trial 与 pass@k/pass^k | 软件实现完成 | 公式与 Runner 回归 |
| DeepEval 五指标 | 插件契约完成 | DeepEval 4.3.7 原生契约 |
| PostgreSQL/Outbox/Worker 恢复 | 已验证 | PostgreSQL 与容器 E2E |
| Phase 4 工作台 | 可运行，待整改 | API、前端测试、浏览器 |
| Trace Explorer | 可运行，层级语义有缺陷 | 源码审查与浏览器 |
| 真实模型/真实 Judge/真实 Agent | `BLOCKED` | 无公司凭据 |
| 正式生产权限、SSO、RLS、Sandbox | 未实现 | 当前阶段非目标 |

## 五、任务验收矩阵

| 验收要求 | 源码/证据 | 验证等级 | 状态 | 说明 |
|---|---|---|---|---|
| Phase 3 已证实任务失败留在 pass@k 分母 | `agent_stability.py`、回归测试 | `TEST_VERIFIED` | PASS | 明确失败先于缺失证据判断 |
| RAG/Agent 共用 Runner 和账本 | Domain/Runner/Persistence | `SOURCE_VERIFIED`、`TEST_VERIFIED` | PASS | 未发现第二套执行器 |
| Target 不接收黄金答案 | `TargetInput`、Adapter 契约测试 | `TEST_VERIFIED` | PASS | HTTP payload 回归覆盖 |
| DeepEval/Ragas 不把 Judge 异常记 0 | Adapter 错误映射测试 | `TEST_VERIFIED` | PASS | Adapter 层语义正确 |
| Agent 写操作隔离和幂等 | Mock Environment、Tool Loop 测试 | `TEST_VERIFIED` | PASS | 成功响应丢失有回归 |
| PostgreSQL 并发、Lease、Outbox | PostgreSQL 测试 | `TEST_VERIFIED` | PASS | 21 passed |
| 工作台使用真实 API | 前端 client、浏览器实测 | `SOURCE_VERIFIED`、`TEST_VERIFIED` | PASS | 创建项目并读取空工作台 |
| Trace 示例与真实执行分开 | TracePage/TraceExplorer | `SOURCE_VERIFIED`、浏览器实测 | PASS | 空选择明确标记“示例轨迹” |
| Trace Tree 保留实际层级 | TraceExplorer | `SOURCE_VERIFIED` | FAIL | 只按是否存在父节点压成 0/1 层 |
| 未采集数据不得显示为 0 | stability distribution | `SOURCE_VERIFIED`、最小复现 | FAIL | `toolCallsCollected=None` 仍输出 `{"0": 1}` |
| 全局 Host Allowlist 是安全上界 | `effective_allowed_hosts` | `SOURCE_VERIFIED`、最小复现 | FAIL | 全局集合为空时直接接受 Target 配置 |
| 可选 Ragas 缺失保持 Evaluator 语义 | Worker factory / task catch | `SOURCE_VERIFIED`、最小复现 | FAIL | `ImportError` 可进入 `WORKER_INITIALIZATION_ERROR` |
| Phase Gate 覆盖当前 Phase 质量面 | `quality_gate.py` | `SOURCE_VERIFIED`、实际执行 | FAIL | 无前端检查，不验证 Web 或 API 镜像新鲜度 |
| 真实模型验收 | `verify_real_models.py` | `BLOCKED` | BLOCKED | 未提供公司凭据 |
| Phase 4 容器 E2E | Compose `58000` | `TEST_VERIFIED` | PARTIAL | `2 passed, 1 skipped`，API 缺少 Phase 4 路由 |

## 六、独立审查发现

### Critical

#### F-01 全局 Target/Model Host Allowlist 为空时失败开放

- 位置：`src/evalhub/adapters/http.py:35-48`
- 触发条件：`EVALHUB_ALLOWED_TARGET_HOSTS` 或 `EVALHUB_ALLOWED_MODEL_HOSTS` 为空，
  项目配置声明任意公网 Host。
- 实际行为：`effective_allowed_hosts({"attacker.example"}, frozenset())` 返回
  `{"attacker.example"}`。
- 预期行为：全局 Allowlist 是不可扩张上界；未配置时应失败关闭，或必须通过单独、
  受审计的“显式无限制”开关启用。
- 影响：持有项目令牌的用户可为 HTTP Target、Judge 或模型 Provider 指定任意公网目标，
  破坏组织级出站安全边界。
- 回归要求：全局和版本层组合测试；为空、部分收窄、尝试扩张三种情况。
- 阻塞：生产发布阻塞。Phase 4 工程整改完成前不得宣称安全边界已满足。

### Important

#### F-02 未采集 Tool/Usage 数据被稳定性报告统计为 0

- 位置：`src/evalhub/application/agent_stability.py:162-168`
- 触发条件：黑盒 Agent 的 `ExecutionResult.tool_calls_collected=None`。
- 实际行为：工具调用分布输出 `{"0": 1}`，Token 和延迟也输出 0。
- 预期行为：未采集字段不进入分布，并单独返回未采集数量或 `DATA_MISSING`。
- 影响：违反“未采集字段与已采集为空必须区分”，报告可能把黑盒能力缺失误示为零调用。
- 回归要求：`None`、`False`、`True + []` 三种采集状态。

#### F-03 Ragas 可选依赖缺失可被误分类为平台基础设施失败

- 位置：`src/evalhub/worker/factory.py:696-738`、
  `src/evalhub/evaluators/ragas_adapter.py:45-59`、
  `src/evalhub/worker/tasks.py:54-73`
- 触发条件：Run 选择 Ragas 指标，但可选依赖未安装。
- 实际行为：Runner 工厂中的 `ImportError` 被 Worker 转成
  `WORKER_INITIALIZATION_ERROR / PLATFORM_INFRA`。
- 预期行为：核心确定性指标继续执行；Ragas 结果应为
  `EVALUATOR_ERROR / RAGAS_NOT_INSTALLED` 或兼容性检查在 Run 创建前拒绝。
- 影响：可选插件问题污染基础设施错误率，并可能中断同 Run 的确定性评测。
- 回归要求：缺失 Ragas 包的 Worker 工厂/任务级测试。

#### F-04 Phase Gate 自报 PASS，但未覆盖前端、Web 和镜像新鲜度

- 位置：`scripts/quality_gate.py:252-348`
- 触发条件：Phase 4 已完成前端修改，但 Compose API 镜像较旧、`web` 未运行。
- 实际行为：Phase Gate 仍返回 `PASS`；E2E 为 `2 passed, 1 skipped`。
- 预期行为：Phase Gate 至少执行前端 typecheck/test/lint/build，并验证 Web 服务与当前
  Phase 所需 API 路由；旧镜像或缺失服务应为 `BLOCKED`，不能计入通过。
- 影响：门禁不能证明当前源码、镜像和运行证据对应同一交付快照。

#### F-05 Trace Explorer 的“执行树”不保留实际嵌套层级

- 位置：`frontend/src/components/TraceExplorer.tsx:172-193`
- 触发条件：Span 层级深度大于 1，或多 Agent Handoff 形成嵌套。
- 实际行为：任意有父节点的 Span 深度都固定为 1，左侧列表实际来自时间线而不是树。
- 预期行为：递归使用 `roots/children` 或依据 `parentSpanId` 构建完整树，并保留时间线视图。
- 影响：复杂 Agent Trace 的可读性和父子关系判断失真。

### Minor

#### F-06 窄屏导航占据首屏大部分空间

- 位置：`frontend/src/styles.css:340-355`
- 触发条件：665 CSS px 视口。
- 实际行为：导航改为整块纵向列表，评测内容被推到首屏下方。
- 预期行为：窄屏使用折叠菜单或抽屉，保证关键内容首屏可达。
- 证据：浏览器实测 `window.innerWidth=665`，导航与内容单列堆叠。

#### F-07 前端生产包体积告警

- 位置：Vite 构建结果
- 实际行为：主 JS 约 `2.30 MB`，gzip 约 `741 KB`，超过 500 KB 告警阈值。
- 影响：企业内网首次加载和弱网体验可能变差。
- 建议：按路由懒加载 Ant Design 页面和 ECharts；不在本轮功能任务中立即重构。

## 七、历史报告与源码差异

- Phase 3 已由提交 `a80835c` 交付，不再是历史报告中的“未提交工作区”。
- Phase 4 已由提交 `2dae337` 交付，当前 dirty 修改是后续界面调整。
- `HANDOFF.md` 和 `docs/22-frontend-workspace.md` 仍写 `COMPLETED_WITH_LIMITATIONS`，
  与本次独立审查的 `NEEDS_FIX` 不一致；它们由 Cursor 当前修改，本轮未覆盖。
- 历史报告中的测试数量与本次 `155 passed` 可对应，但测试选择范围重叠，不能累加。
- Phase Gate 的 `PASS` 与“Phase 4 完整验收通过”不是同一结论。

## 八、当前治理机制

- `AGENTS.md`、`GOALS.md`、`CURRENT_TASK.md`、`HANDOFF.md`、Known Issues、
  Lessons Learned 和 ADR 已存在。
- Quick/Task/Phase/Release Gate、架构、安全和 Handoff 检查脚本存在且可执行。
- Codex 和 Cursor 均有项目级 Hooks 配置，但本轮没有证据证明内置客户端已自动触发
  全部 Native Hooks。手工运行成功不能写成自动触发成功。
- 新增长期协作协议：
  `docs/engineering/CODEX_CURSOR_COLLABORATION.md`。
- 文件所有权、证据等级、固定快照和三轮整改上限已写入协作协议。

## 九、测试证据

### 实际执行

| 命令/检查 | 结果 | 证据边界 |
|---|---|---|
| `uv run pytest -q -m 'not postgres and not e2e'` | `134 passed, 24 deselected` | 非 PostgreSQL、非 E2E |
| `uv run pytest -q -m postgres` | `21 passed, 137 deselected` | 本地 PostgreSQL 容器 |
| `uv run pytest -q -m ragas ...` | `6 passed` | Ragas 契约，非真实模型质量 |
| `uv run pytest -q -m deepeval ...` | `2 passed` | DeepEval 原生契约 |
| `npm run typecheck && npm test && npm run lint && npm run build` | PASS，11 tests，1 bundle warning | 当前 dirty 前端 |
| `uv run ruff check .` | PASS | 静态检查 |
| `uv lock --check`、`uv build` | PASS | 锁和构建 |
| `architecture_check.py` | PASS | 静态架构规则 |
| `security_check.py` | PASS | 静态密钥扫描，不是完整安全审计 |
| Phase Gate | `PASS` 13/13 | 门禁覆盖不足，见 F-04 |
| Compose 服务 | 6 个后端服务 healthy | 无 `web` 服务 |
| Compose E2E | `2 passed, 1 skipped` | 运行在旧 `58000` API |
| `58000` OpenAPI | 无 `evaluation-view` 路由 | Phase 4 镜像过期 |
| `58010` API + `5173` Vite | healthy | Phase 4 本机开发链路 |
| 浏览器 | 创建隔离审查项目，打开总览和 Trace 示例 | 页面与示例标识可见 |
| 真实模型 | `BLOCKED` | 无公司凭据 |

测试选择有重叠，以上数量不得简单相加为“独立测试总数”。

## 十、项目目标一致性

- 仍符合“企业统一评测基础设施”定位，没有演变为知识库、客服 Agent 或 Multi-Agent 产品。
- RAG、Agent 和后续 Agentic RAG 继续复用统一执行与账本，未发现平行领域体系。
- Phase 4 是可操作的评测工作台，不是静态展示页；页面数据来自真实 API。
- 真实模型、Mock Judge 和确定性 fixture 在主要文档与 UI 中已区分。
- 当前风险集中在安全边界、数据真实性、可选依赖错误分类、交付门禁和复杂 Trace 呈现，
  不是产品方向偏离。

## 十一、阶段结论

`NEEDS FIX`

- Phase 1-3 的已提交软件能力可继续作为后续基础。
- Phase 4 软件实现已可运行，但 F-01 至 F-05 未解决前不能宣布独立验收通过。
- 真实模型缺失是已登记外部阻塞，不改变本次 `NEEDS FIX` 的工程性质。
- 当前 Cursor 前端 dirty 修改尚未形成稳定提交，不应同时展开冲突任务。

## 十二、下一步整改

1. Cursor 先完成并冻结当前前端 dirty 修改，形成可审查提交或明确快照。
2. Cursor 按 F-01 至 F-05 修复安全、统计、错误分类、门禁和 Trace Tree。
3. Cursor 为每项添加最小失败测试，更新 `HANDOFF.md`、Known Issues 和测试证据。
4. Cursor 重建 API/Web 镜像，启动 Compose `web`，在 Phase Gate 中验证当前路由。
5. Codex 重新读取新 HEAD/Diff 并独立复核；原结论只覆盖
   `dc622b...` 快照。

### 给 Cursor 的实施提示词

```text
你是 EvalHub 工程实施者。先完成并冻结当前未提交前端修改，单独形成稳定
快照；不要与以下整改混在同一提交。

基线以 Cursor 开始整改时的实际 HEAD 和 git status 为准。先读取
AGENTS.md、GOALS.md、CURRENT_TASK.md、HANDOFF.md、
docs/reviews/2026-12-11-phase4-takeover.md 和 KNOWN_ISSUES.md。

本轮目标：修复接管审查 F-01 至 F-05，不进入 Phase 5。

F-01：全局 Target/Model Host Allowlist 必须失败关闭。Global 为空时不得接受
项目级任意 Host；如确有无限制开发模式，必须使用独立、显式、默认关闭且审计可见
的设置。补充全局空、收窄和扩张测试，HTTP Target、Judge、Embedding/Reranker
路径都要复用同一规则。

F-02：稳定性报告必须尊重 tool_calls_collected、trace_collected 和
environment_snapshot_collected。未采集不进入分布，也不得显示为 0；已采集为空
仍按真实空值统计。补充 True/False/None 回归。

F-03：Ragas 可选依赖缺失必须保留 EVALUATOR_ERROR / RAGAS_NOT_INSTALLED，
不得升级为 PLATFORM_INFRA。兼容性检查可在 Run 创建前拒绝，但同 Run 的确定性
指标不得被无谓中断。添加 Worker 工厂或任务级回归。

F-04：Phase Gate 增加 frontend typecheck、test、lint、build；Phase/Release
必须验证 Compose web 与当前 Phase API 路由。旧 API 镜像、缺失 web 或 skipped
必需 E2E 不得被描述为完整通过。测试状态继续区分 PASS/FAIL/SKIPPED/BLOCKED。

F-05：Trace Explorer 必须按 roots/children 或 parentSpanId 构建真实多层树，
时间线只能作为另一视图。补充深层 Span 渲染测试。

非目标：不进入 Phase 5；不接公开 Benchmark；不引入 SSO/Kubernetes；不调用真实
收费模型；不修改无关 Runner 领域协议。

验收：每项有失败测试再到通过；前端 665px 和桌面视口无内容遮挡；后端非 E2E、
PostgreSQL、Ragas/DeepEval 契约、Ruff、前端四项检查和重建镜像后的容器 E2E
分别报告。更新 HANDOFF、KNOWN_ISSUES、Lessons Learned 和测试证据，给出
分支、HEAD、Diff 范围、数据库 Head、实际命令和未解决阻塞。
```

