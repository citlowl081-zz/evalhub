# 22 前端评测工作台

> 状态：`NEEDS FIX`  
> 日期：2026-12-11

## 范围

工作台位于 `frontend/`，使用 React、TypeScript、Vite、Ant Design 和 ECharts。页面通过 `/api/v1` 访问 FastAPI。开发服务器把 `/api` 代理到 API，生产 Compose 的 `web` 服务由 nginx 反代到 `api:8000`。

界面按深色侧栏和浅色内容区组织。进入项目后先看项目总览，右上角用下拉框切换项目并创建项目。项目总览标题与右上角项目下拉同一行。上半是评估能力效果图，标明不是本次评分。左下是数据集预览，没有项目数据时用示意预览。右下是当前测评流程的全部步骤。完整时间轴仍在 Trace 分析页。总览没有创建评测按钮，创建评测在左侧工作台。项目下拉框只留分类和名称的短宽度。没有选中真实 ExecutionResult 时，按当前测评任务配置的流程展开示例轨迹。默认是海关可比分析七步；改成附件解析对比后，步骤和轨迹一起变。示例不代表模型运行结果，也不包含评分。

已接通的页面：

- 本地登录使用用户名和密码。默认账号是 admin，密码是 admin。登录后按分类选择项目，项目内的会话记录来自已保存的评测任务。管理员令牌不进入浏览器。
- 项目总览、数据集、Trace 记录、被测系统、Benchmark、指标、模型与 Judge。
- Trace 记录在评测资产里列出已经保存的执行轨迹。列表显示时间、名称、输入、输出、观测和延迟；详情页左侧是观测时间轴，右侧是选中步骤的输入、输出和元数据。数据来自现有 Trace 和 ExecutionResult，未采集的 Token 显示为未采集。这不是 Langfuse 上游导入。
- 数据集和模型配置都用管理表，不再用卡片。数据集表有名称、类别、说明和导入。模型只按被测、评分两张表上下排列，没配过的表也留着。评分标准跟在评分模型那一行。添加时用悬浮框选择 OpenAI、Claude、智谱 GLM、通义 Qwen 或自定义兼容接口，再填环境变量名、最大输出 tokens 和温度。评分模型还要选择综合符合度、答案正确性、回答完整性或自定义提示词。提示词只使用 `{input}`、`{expected}`、`{output}`，输出要求是 `score` 和 `reason`。上下文窗口只作目录参考，不写入请求。页面不接受明文 API Key。Claude 使用 Anthropic 的 OpenAI 兼容地址。
- 创建评测时先声明智能体输入（一个问题、多轮消息或业务字段）和评分输出（最终回复、工具与终态或结构化字段）。页面用 Benchmark 样本对照：对不上就不提交。预期值不显示，也不发给被测系统。海关示例流程只在明确选择后用作没有真实轨迹时的占位。
- RAG/Agent 报告、样本执行结果、Trace 三栏、稳定性、失败归因和重新评分。
- 实验对比。不可比时只显示原因。

Phase 4 为工作台补了这些只读或导入接口，没有新增数据库表：

- 数据集评测查看侧 `evaluation-view`。普通样本列表仍然不返回 `evaluationContext`。
- Target、Benchmark、Model Provider 版本详情，以及 Judge 配置列表。
- JSON 数组导入。
- 候选集引导 `workspace/bootstrap`。`rag` / `agent` 样本保持 `UNREVIEWED_*`；`agent_demo` 使用 6 条匹配脚本 Agent Demo，标记为 `DEMO`，确定性 Adapter 标记为 `DETERMINISTIC_TEST_DOUBLE`。
- 空项目总览提供“运行确定性 Agent 示例”入口。前端依次创建 `agent_demo` 资产和带幂等键的 Run，成功后跳转 Run 详情；loading 时锁定按钮，失败显示明确错误。该入口标记为 `DEMO / DETERMINISTIC_TEST_DOUBLE`，非真实模型结果，也不是公司黄金集。
- 分页返回 `total`，并去掉 Trial/样本的二次切片。

## 可信性

界面不把缺失分数画成 0。`pass@k` 缺少有效试验时显示不适用。确定性 BM25 和脚本 Agent 显示为测试替身；外部 Adapter 显示为真实模型未验收。模型名称不会被当成验收证据。

## 验证

- 前端：`npm run typecheck`、`npm test`（15 files / 37 tests）、`npm run lint`、`npm run build`。
- 后端 Golden Path：非 PostgreSQL/非 E2E 155 passed；PostgreSQL 24 passed；容器 E2E 1 passed。
- 浏览器通过 Vite `127.0.0.1:5173` 代理真实 API `127.0.0.1:58000` 创建空项目并点击确定性 Agent 示例。
- 验收 Run `5dc9d50e-e70a-4868-a71a-e74adb7e2525` 为 `COMPLETED`，6 Trial、3 任务成功、3 任务失败、0 incomplete、6 Trace。

## 限制

- Compose `web` 和 API 镜像本轮没有重建，`58000` 上的旧 API 没有 Phase 4 路由。
- 容器 E2E 与 Mock Judge E2E 没有重跑。
- 真实 Chat/Judge/Embedding/Reranker 仍未配置。
- Python Function 和 Offline Adapter 不能从页面提交给 Worker 执行。
- 实验样本差异只加载每个 Run 的第一页 Trial。
