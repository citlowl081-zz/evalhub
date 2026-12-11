# 22 前端评测工作台

> 状态：`COMPLETED_WITH_LIMITATIONS`  
> 日期：2026-12-11

## 范围

工作台位于 `frontend/`，使用 React、TypeScript、Vite、Ant Design 和 ECharts。页面通过 `/api/v1` 访问 FastAPI。开发服务器把 `/api` 代理到 API，生产 Compose 的 `web` 服务由 nginx 反代到 `api:8000`。

界面按评测工作台参考稿组织：顶栏品牌、浅色分组导航、总览四张计数卡、评测能力入口和最近任务。Trace 分析使用左侧执行树、跨度时间轴、Input/Output/Evidence 和状态差异。没有选中真实 ExecutionResult 时，Trace 页只显示带“示例轨迹”标记的布局示意，并写明它不代表模型运行结果。

已接通的页面：

- 项目进入和创建。管理员令牌只存在于当次表单状态。
- 项目总览、数据集、被测系统、Benchmark、指标、模型与 Judge。
- 创建评测、任务列表和任务详情。
- RAG/Agent 报告、样本执行结果、Trace 三栏、稳定性、失败归因和重新评分。
- 实验对比。不可比时只显示原因。

Phase 4 为工作台补了这些只读或导入接口，没有新增数据库表：

- 数据集评测查看侧 `evaluation-view`。普通样本列表仍然不返回 `evaluationContext`。
- Target、Benchmark、Model Provider 版本详情，以及 Judge 配置列表。
- JSON 数组导入。
- 候选集引导 `workspace/bootstrap`。样本保持 `UNREVIEWED_*`，确定性 Adapter 标记为 `DETERMINISTIC_TEST_DOUBLE`。
- 分页返回 `total`，并去掉 Trial/样本的二次切片。

## 可信性

界面不把缺失分数画成 0。`pass@k` 缺少有效试验时显示不适用。确定性 BM25 和脚本 Agent 显示为测试替身；外部 Adapter 显示为真实模型未验收。模型名称不会被当成验收证据。

## 验证

- 前端：`npm run typecheck`、`npm test`（11）、`npm run lint`、`npm run build`。
- 后端：非 PostgreSQL/非 E2E 134 passed；PostgreSQL 21 passed。
- 本机 API `127.0.0.1:58010` 加现有 Docker Worker：一条 RAG Run 和一条 Agent Run 均 `COMPLETED`。
- 浏览器打开 `http://127.0.0.1:5173/`，完成项目创建和 RAG 未审核候选集载入。

## 限制

- Compose `web` 和 API 镜像本轮没有重建，`58000` 上的旧 API 没有 Phase 4 路由。
- 容器 E2E 与 Mock Judge E2E 没有重跑。
- 真实 Chat/Judge/Embedding/Reranker 仍未配置。
- Python Function 和 Offline Adapter 不能从页面提交给 Worker 执行。
- 实验样本差异只加载每个 Run 的第一页 Trial。
