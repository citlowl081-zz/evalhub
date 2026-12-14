# EvalHub Current Task

> Task ID：`P4-GOLDEN-PATH-01-BE`
>
> 阶段：Phase 4 整改
>
> 状态：`READY_FOR_REVIEW`
>
> 当前代码基线：`a0c1871c39efb0ef2d74c423aab10711dcb4377e`
>
> 更新时间：2026-12-14

## 前置检查点

当前工作区存在尚未提交的工作台主题、Experiment 空状态和 RunCreate 依赖选择修复。
实施 Codex 必须先冻结并提交这批修改，再开始本任务，二者不得混在同一提交中。

冻结步骤：

1. 运行前端 typecheck、test、lint、build。
2. 运行 Task Gate。
3. 将治理/计划文档与前端修复分别提交。
4. 更新 `HANDOFF.md` 并运行 `python scripts/handoff_check.py --update-meta`。
5. 不推送远程。

## 项目背景

F-01 / KI-018 已由技术负责人复核通过。Phase 4 技术链路可以创建并执行 Run，但当前
候选集 Bootstrap 与固定确定性 Adapter 不匹配：

- RAG 40 条候选集与固定 5 段 BM25 语料不匹配，检索指标全部为 0。
- Agent 40 条候选集与 6 个脚本 Agent 场景不匹配，任务成功率仅 0.1。

本任务先建立一条可信的后端 Golden Path，不修改前端。

## 任务目标

新增 `agent_demo` Workspace Bootstrap：

- 使用现有 `create_agent_cases()` 的 6 条匹配 Demo 用例。
- 使用现有 `scripted-agent`、`agent_environment` 和 Agent Evaluator。
- 复用现有 DatasetVersion、TargetVersion、BenchmarkVersion、Run、Worker、
  Outbox、Report 和 Trace 链路。
- 为下一前端任务提供稳定 API 契约。

## 必须满足的语义

1. `POST /projects/{project_id}/workspace/bootstrap`
   接受 `{"kind":"agent_demo"}`。
2. 返回现有 Bootstrap 响应字段，`caseCount=6`、`trialsPerCase=1`、
   `executionClass=DETERMINISTIC_TEST_DOUBLE`。
3. 创建并使用与脚本 Agent 匹配的 6 条用例，不复用 40 条不匹配候选集。
4. 通过该 Bootstrap 返回的资产创建 Run 后，6 个 Trial 完成。
5. 预期 `taskSuccessCount=3`、`taskFailureCount=3`、`incompleteCount=0`。
6. Trace 记录数量为 6，失败样本可读取 Observation 和终态差异。
7. 所有数据明确标记 Demo/Deterministic，不是公司黄金集或真实模型结果。
8. 重复 Bootstrap 请求不得修改已冻结版本；是否新增一套独立 Demo 资产必须符合
   现有版本语义，不得原地覆盖。

## 实现边界

优先复用：

- `src/evalhub/demos/agent.py::create_agent_cases`
- `src/evalhub/demos/agent.py::agent_environment`
- `src/evalhub/worker/factory.py::create_agent_target_adapter`
- `src/evalhub/services/evalhub.py::bootstrap_candidate_workspace`
- `src/evalhub/api/schemas.py::WorkspaceBootstrapRequest`

开闭原则：

- 不修改 Runner、Domain、Repository、Worker Task 或 API 核心执行逻辑。
- 不新增 `if kind == ...` 业务分支。现有 Bootstrap Spec 应扩展为数据驱动配置，
  允许 file source 或 trusted case factory。
- 不新增 Adapter/Evaluator 类型。
- 不重构无关 factory conditional chain；Registry 改造是后续独立任务。

## 非目标

- 不修改前端。
- 不增加自动点击按钮。
- 不调用真实模型。
- 不修改 40 条候选集内容。
- 不删除现有 `rag` 和 `agent` 候选集 Bootstrap。
- 不处理 F-02 至 F-05。
- 不进入 Phase 5。

## TDD 要求

先写失败测试：

- `agent_demo` 返回 6 条用例和确定性执行分类。
- 配置目录通过 case factory 产生用例，不需要新增服务分支。
- API + PostgreSQL 创建 Run 后 6 Trial 完成。
- Report 为 3 成功、3 失败、0 incomplete。
- Trace 列表为 6，至少一条详情可读取。
- 未知 kind 仍被拒绝。

新增建议：

- `tests/integration/test_api.py` 中的 API/PostgreSQL 回归。
- `tests/e2e/test_agent_golden_path_e2e.py` 使用真实 Compose API、Outbox 和 Worker。
- 如需要，新增 `tests/unit/test_workspace_bootstrap.py`。

## 验收命令

```bash
uv run pytest -q tests/unit/test_workspace_bootstrap.py
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e tests/e2e/test_agent_golden_path_e2e.py
uv run ruff check .
uv run python scripts/architecture_check.py
uv run python scripts/security_check.py
uv run python scripts/quality_gate.py --level task
```

## 交付要求

- 更新 `HANDOFF.md`，记录实际命令、结果、HEAD、数据库 Head 和阻塞。
- 更新 `docs/22-frontend-workspace.md` 的 Bootstrap 说明，但明确本轮不实现前端入口。
- 不修改 `docs/reviews/` 中的技术负责人审查结论。
- 新发现长期问题写入 `KNOWN_ISSUES.md`。
- 完成后状态标记 `READY_FOR_REVIEW`。

## Git 要求

- 前置冻结与 Golden Path 后端分开提交。
- Golden Path 建议提交信息：

```text
feat(eval): add deterministic agent golden-path bootstrap
```

- 不推送远程。
- 最终报告包含 Commit Hash、HEAD、`git status`、测试证据和 worktree fingerprint。

## 停止条件

后端 Bootstrap、测试、文档和提交完成即停止。不实现前端一键入口，不处理 F-02。
