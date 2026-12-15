# EvalHub 当前进度与后续开发计划

> 审查日期：2026-12-14  
> 审查对象：`main` 合并 PR #1 后的实际源码与当前 dirty 工作区  
> 技术结论：基础引擎可运行，Phase 4 工作台已成形；下一步应先完成一条可信的
> 确定性 Agent 完整流程，再继续扩展功能。

## 一、当前快照

| 项目 | 实际值 |
|---|---|
| 分支 | `main`，跟踪 `origin/main` |
| HEAD | `a0c1871c39efb0ef2d74c423aab10711dcb4377e` |
| 最近合并 | PR #1 `ljc` |
| 数据库 Head | `d4f8a1c63b20` |
| Compose | API、Worker、Dispatcher、Recovery、PostgreSQL、Redis healthy |
| 当前未提交范围 | 工作台主题、Experiment 空状态、RunCreate 依赖选择、Handoff、Lessons |

当前 dirty 修改的前端检查和测试已通过，但尚未单独提交。审查结论只对本快照有效。

## 二、已确认完成

### 核心引擎

- RAG、Agent 和通用 LLM 继续共用 Runner、Trial、ExecutionResult、
  EvaluationBatch、EvaluationResult 和 Score。
- PostgreSQL Claim/Lease/Fencing、Transactional Outbox、Recovery 和 Advisory Slot
  未发现回归。
- ExecutionResult 与 Score 分账、Rescore、错误语义和历史哈希兼容保持。
- F-01 Host Allowlist 已改为全局为空时失败关闭，单元、API 和 PostgreSQL 测试
  通过。本次复核结论为 `PASS`，KI-018 可关闭。

### Phase 4 工作台

- 本地用户名/密码登录、项目分类、项目切换和项目创建。
- 数据集 JSON/JSONL/CSV/ZIP/文件夹导入，支持 manifest、case.json 和审计报告 PDF。
- Target、Benchmark、Evaluator、Model/Judge 配置页面。
- Run 创建、Run 列表/详情、报告、稳定性和重新评分入口。
- 已保存 Trace 列表和详情，支持输入、输出、观测、时间轴和终态差异。
- Experiment 对比页面已有空状态、互斥 Run 选择和 Batch 选择修复。

### 验证证据

| 检查 | 结果 |
|---|---|
| 非 PostgreSQL/非 E2E | `153 passed, 26 deselected` |
| PostgreSQL | `23 passed, 156 deselected` |
| 前端 | typecheck、lint、build 通过，14 files / 32 tests |
| 静态架构/安全/Ruff | PASS |
| Alembic | `d4f8a1c63b20 (head)` |
| 本地 Compose API | 已包含 login、workspace、task-flow、trace 和 Phase 4 路由 |

前端主包约 `2.36 MB`，gzip 约 `762 KB`，仍有体积告警，但不阻塞当前功能验证。

## 三、本次实际跑通情况

### RAG 技术链路

实际通过 Compose API 完成：

```text
登录
-> 创建隔离测试项目
-> 导入 40 条 RAG 候选集
-> 创建确定性 BM25 Target/Benchmark
-> 创建 RETRIEVAL_ONLY Run
-> Worker 完成 40 Trial
-> 报告和 Trial 回读
```

技术链路成功，Run 为 `COMPLETED`，40 个 Target 均成功。但四个检索指标全部为 0，
32 条有效 Trial 全部失败，8 条不适用。

根因：40 条候选集的文档 ID、文档版本和证据来自更完整的语料，而
`deterministic-bm25-rag` 仍使用固定的退款/物流/保修 5 段 Demo 语料。Target 和
Dataset 不匹配。

### Agent 技术链路

实际通过 Compose API 完成：

```text
登录
-> 创建隔离测试项目
-> 导入 40 条 Agent 候选集
-> 创建脚本 Agent Target/Benchmark
-> 每 Case 2 Trial，共 80 Trial
-> Worker 全部完成
-> Report、Stability、Trace 列表和 Trace 详情回读
```

Trace 链路成功，80 条执行均有 Trace，单条详情含 6 个观测。但任务结果只有 8/80
成功，`task_completion` 平均值 0.1，参数正确性全部失败。

根因：40 条合成候选集与原有 6 个脚本 Agent 场景不匹配。脚本 Agent 固定执行订单
售后路径，而候选集包含多种用户、工具路径和终态。当前 Bootstrap 把“候选集”和
“匹配确定性 Demo”错误组合成了一条产品流程。

## 四、关键问题与优先级

### P0：缺少可信的第一条完整业务路径

当前技术上能创建和完成 Run，但 RAG/Agent 的一键候选集 Demo 结果与数据不匹配，
不能作为可信演示。应优先交付一条匹配数据、非零结果、Trace 完整、失败可解释的
确定性 Agent 流程。

### P1：开闭原则扩展热点

`worker/factory.py` 已有 TargetAdapter 条件链，`_build_evaluator()` 已有大量
Evaluator 条件分支。继续增加外部实现会反复修改中心文件，并扩大回归范围。

处理原则：

- Runner、Domain 和 API Route 保持封闭。
- 新 Adapter/Evaluator 通过协议和受控 typed registry 扩展。
- 不在 golden path 任务中顺便大规模重构；golden path 复用现有实现，下一步再建立
  registry。

### P1：遗留质量整改

- F-02：未采集 Tool/Usage 数据仍可能显示为 0。
- F-03：Ragas 可选依赖缺失仍可能升级为平台失败。
- F-04：Phase Gate 尚未覆盖前端、Web 和镜像新鲜度。
- F-05：Trace 层级计算已改善，但仍是单遍计算，父节点晚于子节点时会失真。
- `RunCreatePage` 的接口契约检查只读取样本第一页 20 条；40 条以上的数据集可能
  漏检后续样本形状。自定义数据接入前必须按 `pagination.total` 拉取完整样本或改为
  后端兼容性检查。

### P2：共享部署安全

- 本地登录默认 `admin/admin`，不应直接用于共享或生产环境。
- 需要启动时显式开发模式、环境密码、登录限流、会话注销和过期清理策略。
- 这属于 Phase 5 生产加固，但任何共享部署前必须处理。

## 五、建议开发路线

### Checkpoint 0：冻结当前 UI 修改

先提交当前 Experiment/RunCreate/主题修复，形成稳定基线。

验收：

- 工作区干净。
- 前端 32 tests、typecheck、lint、build 通过。
- Handoff 刷新。
- 不混入 golden path。

### Task 1：可信的确定性 Agent 完整流程

目标：用户可在新项目中一键创建并运行一组与脚本 Agent 匹配的 6 条 Demo 用例。

必须复用：

- `create_agent_cases()`
- `scripted-agent`
- `agent_environment`
- 现有 Run/Worker/Outbox/Report/Trace 链路

验收：

- 创建 6 条 Demo 用例，每 Case 1 Trial。
- Run 完成，Task Success = 3，Task Failure = 3。
- 报告显示 task_completion、tool、environment 和 compliance 指标。
- Trace 记录为 6，至少一条失败 Trace 可看到错误步骤和终态差异。
- 数据标记为 `DETERMINISTIC_TEST_DOUBLE` / `DEMO`，不是黄金集或模型结果。
- 重复点击使用幂等键，不重复创建同一 Demo Run。
- 测试覆盖 API、PostgreSQL、Worker E2E 和前端入口。

非目标：

- 不新增真实模型。
- 不重构 Runner。
- 不实现公共 Benchmark。
- 不把 6 条 Demo 冒充公司黄金集。

### Task 2：最小扩展注册表

目标：新增 Adapter/Evaluator 时无需修改 Runner、API Route 和核心 Domain。

建议范围：

- 将 `worker/factory.py` 的 TargetAdapter 构造改为 typed factory map。
- 将 Evaluator 构造改为 registry/factory catalog。
- 保持现有 adapter name、配置和错误语义完全兼容。
- 用一个测试 Fake Adapter/Evaluator 证明新增实现只需注册，不改 Runner。

非目标：

- 不引入动态上传代码。
- 不引入 entry-point 依赖。
- 不重构 Repository、Worker Task 或 API。

### Task 3：完成 F-02 至 F-05

顺序建议：

1. F-02 数据真实性。
2. F-03 可选依赖语义。
3. F-04 Phase Gate。
4. F-05 Trace 深层树。

### Task 4：真实模型试点

在 Task 1 的 6 条 Demo 中选 1-2 条，通过公司获授权的内部模型运行同一协议，
对比确定性基线和真实模型结果。没有凭据时继续标记 `BLOCKED`。

### Task 5：业务黄金路径

由公司提供一条真实业务 RAG/Agent 流程、测试环境和 10-20 条业务审核用例，再接入
平台。不要先扩页面，也不要把海关演示数据当正式黄金集。

## 六、双人协作边界

同一时刻只允许一个任务修改共享文件。建议：

- 后端开发者：`worker/`、`services/`、`api/`、`tests/integration/`
- 前端开发者：`frontend/src/`
- 共享契约先由 Codex 写入 `CURRENT_TASK.md`，两端不得自行改接口。
- 迁移、`AGENTS.md`、`GOALS.md`、`CURRENT_TASK.md` 和审查报告不并行编辑。
- 每个任务单独分支和提交，合并前由 Codex 审查实际 Diff。

## 七、下一步结论

```text
先冻结当前 UI 修改
-> 交付匹配数据的确定性 Agent 一键流程
-> 建立最小 Adapter/Evaluator Registry
-> 完成 F-02 至 F-05
-> 再接真实模型和公司业务数据
```

不建议现在继续增加页面、公开 Benchmark 或真实模型适配。先把一条流程做成可信、
可重复、可解释的产品闭环。
