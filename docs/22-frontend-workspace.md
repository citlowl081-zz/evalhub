# 22 前端评测工作台

> 状态：`NEEDS FIX`  
> 日期：2026-12-11

## 范围

工作台位于 `frontend/`，使用 React、TypeScript、Vite、Ant Design 和 ECharts。页面通过 `/api/v1` 访问 FastAPI。开发服务器把 `/api` 代理到 API，生产 Compose 的 `web` 服务由 nginx 反代到 `api:8000`。

界面按深色侧栏和浅色内容区组织。进入项目后先看项目总览，右上角用下拉框切换项目并创建项目。项目总览标题与右上角项目下拉同一行。上半是评估能力效果图，标明不是本次评分。左下是数据集预览，没有项目数据时用示意预览。右下是当前测评流程的全部步骤。完整时间轴仍在 Trace 分析页。总览没有创建评测按钮，创建评测在左侧工作台。项目下拉框只留分类和名称的短宽度。没有选中真实 ExecutionResult 时，按当前测评任务配置的流程展开示例轨迹。默认是海关可比分析七步；改成附件解析对比后，步骤和轨迹一起变。示例不代表模型运行结果，也不包含评分。

已接通的页面：

- 本地登录使用用户名和密码。默认账号是 admin，密码是 admin。登录后直接进入默认项目（优先名为「海关」的项目），右上角下拉框切换。项目内的会话记录来自已保存的评测任务。管理员令牌不进入浏览器。
- 项目总览、数据集、Trace 记录、被测系统、Benchmark、指标、模型与 Judge。评测指标按 RAG、Agent 和通用分表，每条显示中文名称、分类和说明。没有中文说明的指标仍显示原名。
- Trace 记录在评测资产里列出已经保存的执行轨迹。列表显示时间、名称、输入、输出、观测和延迟；详情页左侧是观测时间轴，右侧是选中步骤的输入、输出和元数据。数据来自现有 Trace 和 ExecutionResult，未采集的 Token 显示为未采集。这不是 Langfuse 上游导入。
- 数据集和模型配置都用管理表，不再用卡片。数据集按当前项目里的 RAG、Agent、通用 LLM 分表，列是名称、类别、说明、数据类型、数据量和操作。新建和导入都用悬浮框：类别和文件格式都是单选，格式是 JSON、JSONL、CSV 或 ZIP。单个文件必须符合所选格式。选文件夹时会显示里面是 JSON、CSV 还是海关用例（case.json 和 PDF）。导入后列表的数据类型与这一样式一致。PDF 需要和 case.json 或 manifest.json 放在一起。点一行后，从右侧弹出参考答案和预期终态，页面上不预留预览栏。这些内容不会发给被测系统。还没归类的数据集单独放在未分类。模型配置只保留打分模型，分成 RAG、通用 LLM 和 Agent 三类。每一类可以添加、查看、修改、删除，并指定正在使用的一条，使用中的模型带标签。被测系统仍在单独的页面，不放进模型配置。评分提示词在「提示词管理」里按项目单独管理，每个系统一条，列表标明所属项目。运行时自动调用该项目对应的提示词和正在使用的打分模型。提示词正文不写在模型上。提示词只使用 `{input}`、`{expected}`、`{output}`，输出要求是 `score` 和 `reason`。添加模型时用悬浮框选择 OpenAI、Claude、智谱 GLM、通义 Qwen 或自定义兼容接口，再填环境变量名、最大输出 tokens 和温度。上下文窗口只作目录参考，不写入请求。页面不接受明文 API Key。Claude 使用 Anthropic 的 OpenAI 兼容地址。
- 创建评测时先声明智能体输入（一个问题、多轮消息或业务字段）和评分输出（最终回复、工具与终态或结构化字段）。页面用 Benchmark 样本对照：对不上就不提交。预期值不显示，也不发给被测系统。海关示例流程只在明确选择后用作没有真实轨迹时的占位。还没有被测系统时，创建页链到接入流程。
- 被测系统的外部接入是同一条五步：选择接法、接口地址、鉴权、字段对照、登记。HTTP 接法保存请求和响应字段对照、环境变量形式的密钥、私网开关和运行模式。本机 localhost 会改成 host.docker.internal。登录页不能登记。OpenAI 兼容接法只绑定已经保存的被测模型。换项目时仍用这五步，只改地址和字段。
- RAG/Agent 报告、样本执行结果、Trace 三栏、稳定性、失败归因和重新评分。
- 实验对比。不可比时只显示原因。

Phase 4 为工作台补了这些只读或导入接口，没有新增数据库表：

- 数据集评测查看侧 `evaluation-view`。普通样本列表仍然不返回 `evaluationContext`。
- Target、Benchmark、Model Provider 版本详情，以及 Judge 配置列表。
- JSON 数组导入。
- 候选集引导 `workspace/bootstrap`。`rag` / `agent` 样本保持 `UNREVIEWED_*`；`agent_demo` 使用 6 条匹配脚本 Agent Demo，标记为 `DEMO`，确定性 Adapter 标记为 `DETERMINISTIC_TEST_DOUBLE`。
- 空项目总览提供“运行确定性 Agent 示例”入口。前端依次创建 `agent_demo` 资产和带幂等键的 Run，成功后跳转 Run 详情；loading 时锁定按钮，失败显示明确错误。该入口标记为 `DEMO / DETERMINISTIC_TEST_DOUBLE`，非真实模型结果，也不是公司黄金集。
- Run 详情在 `QUEUED` / `RUNNING` 时不请求最终报告，显示“报告将在运行完成后生成”；Run 完成后自动启用报告请求。Golden Path 使用通用 URL 参数 `?tab=agent` 打开 Agent 报告，不依赖 Demo 名称或 caseKey 判断。
- 分页返回 `total`，并去掉 Trial/样本的二次切片。

## 可信性

界面不把缺失分数画成 0。`pass@k` 缺少有效试验时显示不适用。确定性 BM25 和脚本 Agent 显示为测试替身；外部 Adapter 显示为真实模型未验收。模型名称不会被当成验收证据。

### P4-F02 Agent 观测口径

`ExecutionResult.resultSchemaVersion=3`：`usage.inputTokens/outputTokens/latencyMs` 独立可空；实测 0 有效。仅 `toolCallsCollected=true` 时计数，空数组为 0。报告优先使用执行级 Token，缺少的字段可取 LLM 调用中已观测的合计；Run 合计延续原有 Target 与评分用量口径，不代表完整账单。目标延迟只取实测目标值；Trace 的执行耗时和步骤跨度不作为目标延迟补值。无观测时合计、平均值与 P95 为 null，分布为 `{}`。有效 Trial 及 pass@k、pass^k 口径不变。

旧版执行先按旧格式验证内容哈希，再将无法辨明的 Usage 零值解释为缺失，正值保留；旧缓存摘要不展示无依据的零桶，Agent 稳定性从执行记录重新计算。旧 `configurable-http` 执行的工具空列表无法区分响应明确为空与路径缺失，因此按未知处理；旧非 HTTP 执行以及带非空工具证据的 HTTP 执行保留原采集标志。新执行适配器按实际返回字段标记。新摘要、评分用量 JSON 和本地状态用 `telemetryVersion=2` 区分。仅使用现有 JSON 字段，不做数据库迁移或历史更新。旧读端不认识新格式，使用前需同步更新 API 和 Worker。

## 验证

- 前端：`npm run typecheck`、`npm test`（16 files / 43 tests）、`npm run lint`、`npm run build`。
- 后端 Golden Path：非 PostgreSQL/非 E2E 155 passed；PostgreSQL 24 passed；容器 E2E 1 passed。
- 后台真实 API/Worker 验收 Run `c6bf510b-5d6e-4869-a9c5-d9c66f9f605f` 为 `COMPLETED`，6 Trial、3 任务成功、3 任务失败、0 incomplete、6 Trace。

## 限制

- Compose API/Worker/Dispatcher/Recovery 已用当前后端源码重建；`58000` API 已包含 Phase 4 和 `agent_demo` Bootstrap 路由，不再使用“旧 API 缺少 Phase 4 路由”的描述。
- 容器 E2E 与 Mock Judge E2E 没有重跑。
- 真实 Chat/Judge/Embedding/Reranker 仍未配置。
- Python Function 和 Offline Adapter 不能从页面提交给 Worker 执行。
- 实验样本差异只加载每个 Run 的第一页 Trial。

## RAG 快速评测（Phase 4）

项目总览 → RAG 快速评测 → 准备评测资产 → 开始评测。页面路由为 `/runs/new/rag`。
`rag_demo` 复用父资产，每次准备追加冻结版本。8 个 DEMO 问题与 `advanced-rag` 内置语料匹配；空配置只执行 BM25 和抽取式回答，不连接外部模型。原 `rag` 的 40 条未审核候选集不属于此基线。

基线版本包含 Recall@3、Precision@3、MRR 和 NDCG@3。扩展版本共用 DatasetVersion，增加三个可选 Ragas 指标。选择绑定 ProviderVersion 的 JudgeConfig 并主动测试通过后才可勾选；测试连接也会调用配置的 Judge。提交前按所选版本和指标执行兼容性检查。相同配置超时重试沿用幂等键。

报告读取终态数据；在“样本”选择一行，按 ExecutionResult 查 MAIN 批次，可查看分数、阈值、原因、检索证据、评分尝试和 Trace。未采集不等于空检索，错误无数值。重新评分产生独立批次。

Mock 复验：启动 `uv run python scripts/mock_openai_server.py --port 59090`。仅在隔离测试环境临时允许 `host.docker.internal` 和私网，配置 JUDGE Provider `http://host.docker.internal:59090/v1`、`env://EVALHUB_MOCK_JUDGE_KEY`、版本 `allow_private_networks=true`，Judge 的名称注明 Mock。模型 `mock-ragas` 为正常结构化响应，`mock-ragas-invalid` 仅对 Context Precision 返回非法 JSON。结束后恢复 API 和 Worker 原配置并停止 Mock。Mock 不代表真实模型质量。
