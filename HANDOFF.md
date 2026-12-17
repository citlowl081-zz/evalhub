# EvalHub Development Handoff

<!-- harness-meta
git_head: c39b6de9dbd8d04a41396ecb034a4e4cbe306a69
worktree_fingerprint: c71de3e4ce461f2ca7cd938f149514c2af1f66a939179ebc5d73465dae422dc0
db_head: c8e1a4b72d09
last_verified_at: 2026-12-17T03:13:31.323836+00:00
-->

## 1. 项目目标

建设可私有化部署的 RAG、Agent、Agentic RAG 和通用 LLM 应用统一评测中台。

## 2. 当前阶段

Phase 1A、1B、1C、Phase 2、Phase 3 和 Phase 4 工作台软件实现已完成。

- Phase 2：`IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`
- Phase 3：`COMPLETED_WITH_LIMITATIONS`
- Phase 4：`NEEDS FIX`
- P4-FIX-01 / KI-018：`READY_FOR_REVIEW`

## 3. 当前任务与验收标准

当前任务：Phase 4 评测工作台。Phase 3 已做接管复查，并修正 pass@k 分母。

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

## 5. 正在进行

P4-FIX-01（F-01 / KI-018）实现完成，状态 `READY_FOR_REVIEW`。尚未经过 Codex 复核。
F-02 至 F-05 未开始。Phase 4 总体仍是 `NEEDS FIX`。

2026-12-14 模型配置页改成厂商预设。调用仍是现有 OpenAI-compatible Gateway，没有新增协议，也没有把 API Key 写入数据库或浏览器。

2026-12-14 数据集页改为分类卡片和悬停导入配置。随后导入解析增加了转让定价用例夹：ZIP 或多文件里的 manifest、case.json 和审计报告 PDF。预期结果只进评测上下文。没有把 Phase 4 写成已通过审查。

2026-12-14 Trace 记录。评测资产可以浏览已保存轨迹。现有项目还没有 ExecutionResult，列表显示「没有数据」。

2026-12-16 电气知识库已按自己的登录接口接入。项目「dianqi」里的「电气知识库」连接测试为 PASSED，HTTP 200，「账号已登录」。

2026-12-17 电气问答已跑通 EvalHub → 电气后端（admin）→ RAGFlow `10.10.201.67:8080`。电气后端连的 RAGFlow 只有「项目管理」「规章制度」「公司介绍」三个库（索引已重新解析，能检索到片段），没有电气安全和质量管理资料，所以这类题仍会回答「未找到相关内容」，检索指标是 DATA_MISSING。要得到有意义的分数，需要把电气资料放进这个 RAGFlow，或者把电气后端指向有资料的 RAGFlow。

## 6. 下一步

1. 等待 Codex 复核 F-01。通过前不得把 KI-018 写成已通过审查。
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
- API：`http://127.0.0.1:58000`，`/api/v1/health` 返回 `{"status":"ok"}`。
- OpenAPI：`http://127.0.0.1:58000/docs`
- 工作台：`http://127.0.0.1:58080/` 返回 HTTP 200。页面来自宿主机 `frontend/dist`，当前包是 `index-BFiAGAck.js`。创建测评可以勾选指标。打分页打开是指标表。报告上方是折线和柱状图，末尾是综合分析。项目下拉和创建项目只在项目总览。
- Compose：api、worker、dispatcher、recovery、postgres、redis 为 healthy；web 在运行。
- PostgreSQL：`127.0.0.1:55432`，库内 Alembic 版本 `c8e1a4b72d09`。
- Redis：容器内 `6379`。宿主机端口是 `127.0.0.1:56521`。Windows 保留 TCP `56321–56420`，默认宿主机端口 `56379` 无法绑定。本地未纳入版本库的 `compose.override.yaml` 改宿主机端口，并把 `frontend/dist` 只读挂进 web 容器。
- 本机另有 `python3.cmd`，供 Windows 上的项目 Hook 调用 `python3`。它不是产品代码。
- 未开启私网放行，未设置 Mock Judge Secret，未启动本地 Mock OpenAI。
- 本轮没有运行 Quality Gate、容器 E2E 或真实模型验收。Hook 不能代替手工 Quality Gate。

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

本地 `main` 跟踪 `origin/main`：

```text
7ea1f4f
feat: publish the phase 4 evaluation workbench
```

远程：`https://github.com/citlowl081-zz/evalhub`。2026-12-14 已把登录、数据集导入、轨迹记录和模型配置提交到本地 `main`，比 `origin/main` 超前。推送被项目 Hook 拦住，还没有到 GitHub。`compose.override.yaml`、`python3.cmd` 和 `qwen27-chat.json` 只留在本机，没有提交。没有运行 `scripts/quality_gate.py`，也没有进入 Phase 5。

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
`langfusehub` 的上游导入仍未开始。EvalHub 自己的 Trace 记录目录已经可以浏览已保存轨迹。当前审查任务仍是等待 F-01 复核。
电气知识库适配器是 `electric-kb`。项目「dianqi」里的「电气知识库」登录连接测试已通过。问答执行还没有跑。不要把这次登录写成评测通过。
