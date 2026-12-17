# EvalHub Current Task

> Task ID：`P4-GOLDEN-PATH-01-FE`
>
> 阶段：Phase 4 最小闭环
>
> 状态：`READY_FOR_REVIEW`
>
> 目标分支：`wz`
>
> 代码基线：`44187b412a4fcabdadae3c52d9b78dc766acd803`
>
> 更新时间：2026-12-14

## 前置结论

`P4-GOLDEN-PATH-01-BE` 已由技术负责人复核通过：

- `agent_demo` Bootstrap 使用 6 条匹配脚本 Agent Demo。
- 非 PostgreSQL/E2E：155 passed。
- PostgreSQL：24 passed。
- Golden Path 容器 E2E：1 passed。
- 6 Trial 预期为 3 成功、3 失败、6 Trace。

本任务只实现前端一键入口，不修改后端协议。

## 任务目标

在新项目或空项目总览中提供“运行确定性 Agent 示例”入口：

1. 调用 Workspace Bootstrap `kind=agent_demo`。
2. 使用返回的 `benchmarkVersionId` 和 `targetVersionId` 创建 Run。
3. 跳转到该 Run 详情页。
4. 用户可以查看执行状态、报告、失败归因和 Trace。
5. 明确标记这是确定性 Demo，不是真实模型或公司黄金集。

## 用户路径

```text
登录
-> 进入空项目
-> 点击“运行确定性 Agent 示例”
-> 前端创建 6 条匹配 Demo 资产
-> 前端创建 1 个 Run
-> 跳转 Run 详情
-> Worker 完成 6 Trial
-> 查看 3 成功 / 3 失败、报告和 Trace
```

## 实施范围

预计修改：

- `frontend/src/api/client.ts`
- `frontend/src/pages/OverviewPage.tsx`
- `frontend/src/pages/OverviewPage.test.tsx`（新增）
- `frontend/src/styles.css`

允许少量相关前端辅助函数，不修改后端。

## 交互要求

1. 入口只在当前项目适合时显示，优先显示在空项目总览。
2. 点击后按钮进入 loading 状态，重复点击不得并发创建多套资产或 Run。
3. Bootstrap 失败、创建 Run 失败和超时必须显示明确错误。
4. 成功后导航到 `/runs/{runId}`。
5. 页面文案明确“确定性测试替身 / 非真实模型 / 非公司黄金集”。
6. 不新增大型页面，不复制 Run 创建完整表单。
7. 不把 Bootstrap 返回的资产 ID 显示为主要用户信息。

## 数据契约

Bootstrap：

```json
{
  "kind": "agent_demo"
}
```

创建 Run：

```json
{
  "name": "确定性 Agent Golden Path",
  "benchmarkVersionId": "<bootstrap.benchmarkVersionId>",
  "targetVersionId": "<bootstrap.targetVersionId>",
  "maxConcurrency": 2,
  "timeoutSeconds": 30,
  "maxAttempts": 1,
  "evaluatorMaxAttempts": 1,
  "seed": 42
}
```

必须带 `Idempotency-Key`。

## 开闭原则

- 前端只依赖稳定 Bootstrap kind 和现有 Run API。
- 不新增按 Demo 名称、CaseKey 或数据集名称判断的业务分支。
- 不把 Demo 资产创建逻辑复制进组件。
- 后端返回字段足以完成流程；需要新字段时先停止并提交契约变更请求，不自行修改后端。

## 非目标

- 不修改 `src/`、`migrations/` 或后端测试。
- 不调用真实模型。
- 不处理 F-02 至 F-05。
- 不新增公开 Benchmark。
- 不进入 Phase 5。
- 不优化整个前端包体积。

## TDD 与验收

先写前端失败测试，覆盖：

- 空项目显示一键运行入口。
- 点击调用 `agent_demo` Bootstrap。
- Bootstrap 成功后按返回 ID 创建 Run。
- Run 创建成功后调用导航。
- Bootstrap 或 Run 创建失败时显示错误且不导航。
- loading 时重复点击不会发起第二次调用。

执行：

```bash
cd frontend
npm run typecheck
npm test
npm run lint
npm run build
```

浏览器验收：

1. 启动当前 `web` 或 Vite。
2. 登录。
3. 创建新的空测试项目。
4. 点击“运行确定性 Agent 示例”。
5. 确认进入 Run 详情，Run 最终 `COMPLETED`。
6. 确认 6 Trial、3 成功、3 失败、6 Trace。
7. 打开一个失败样本的 Trace 和终态差异。

浏览器检查必须使用真实 API 和 Worker，不得只 mock。

## 文档与 Git

- 更新 `HANDOFF.md`，记录实际命令、浏览器结果、目标 Run 和阻塞。
- 更新 `docs/22-frontend-workspace.md` 的一键入口说明。
- 完成状态标记 `READY_FOR_REVIEW`。
- 在 `wz` 分支提交，不推送远程，除非用户明确授权。
- 建议提交信息：

```text
feat(web): add deterministic agent golden-path entry
```

## 停止条件

前端入口、测试、文档和浏览器验收完成即停止。不处理 F-02，不进入 Phase 5。
