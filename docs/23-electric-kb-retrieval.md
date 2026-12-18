# 电气知识库：本地检索诊断

## 业务链路本地复算（不签发成绩）

RAG 快速评测 → 电气知识库，或 `/electric-review`。选择题库与观测两个 JSON，格式见页面。每题一个指定检索轮，使用相同版本的锚点标识。先按原序截断，再按组核对；组内任一证据有效。Hit@5、MRR@10 与精排前十及全部实际送模的组覆盖、完整命中按有观测题平均。缺失单列，不剔除题卡；实测空计零。来源、审批、采集完整性需人工独立核对。当前候选题与 trace.json 只用于缺采检查。禁止把独立探针或展示引用转为主链记录。

## 独立检索诊断准备（非公司正式分数）

运行 `uv run python -m scripts.electric_review <题集路径> <审核单路径>`，首次创建、再次检查。先独立抽样并确认每题只有一个有效来源；副本等价性未解决的题不要批准，调整题集后另建审核单。业务方填写范围、抽样方案、审核人、审批记录、索引版本、最低题数、达标线 (0,1]、逐题类别和 approved。把检查输出的哈希在运行前登记到审批记录。给下文 --live 命令增加 `--review <审核单路径> --review-hash <审批登记哈希>`。只看 assessment.json 的严格来源 Hit@3（命中题数/全部题数）和分组计数，不把 HTML 诊断当正式成绩。独立复核身份、实际索引与线上检索配置、覆盖范围及审批真实性后才能发布，哈希不是签名。当前最多 30 题，不代表全库或生成质量。

## 零写库模式：本机 BM25 检索轨迹

仅使用已授权的本地摘录和候选题。不要在零写库限制下调用下文在线导出、探测或回放流程：文档详情读取可能同步数据库，回放会写入账本。

```bash
uv run python -m scripts.electric_trace --corpus .evalhub/electric/quality-readonly-1215.json --cases .evalhub/electric/quality-candidates-1215.json --ragas
```

输入为下文 chunks 导出结构和 TestCase 数组，每题一个带原文的来源，库、文档、版本、切片必须匹配。不要用自然语言制题命令覆盖表格候选集。每次运行在 `.evalhub/electric/<RunID>/` 创建 report.html、trace.json 和内存 Runner 的 state.json，仅限本机保管。展开题目核对原文、排名、分数及来源。无须启动服务，不写入工作台。

严格来源指标为 Recall@3、Precision@3（固定分母 3）、MRR@3、NDCG@3。可选 `--ragas` 用本地 Ragas ID 指标交叉检查来源哈希，不调用 Judge；精确率分母为实际返回的唯一来源数，空检索时不适用，召回为零。相同原文仅作提示，不代表来源等价；没有逐字匹配也不能判语义无关。候选题来自被测摘录，后续须独立改写并审核可接受的来源和版本。这不是线上检索、重排或回答质量结果。

## 在线 RAGFlow 对比（需要普通评测身份）

仅在业务批准检索范围、允许暂存返回摘录并确认上游不写库后执行。按下文启动新版只读代理，旧进程不支持 include_excerpt。使用短期身份注入和显式本机私网配置，先检查 catalog。禁止复制浏览器会话、使用管理员身份或将凭据写入文件。不要执行 replay。

```bash
uv run python -m scripts.electric_trace --corpus .evalhub/electric/quality-readonly-1215.json --cases .evalhub/electric/quality-candidates-1215.json --ragas --live
```

最多 30 题串行请求，只传问题、库 ID、K=3 与摘录开关。返回每条最多 500 字。实测与本机基线使用同一题集，但本机索引仅有摘录，不是等范围算法对照。缺失身份、执行错误或排名与 Trace 不符时不出报告。若未采集正文，仅评价来源。不得将该独立检索描述为聊天全链路。

## 启动

在电气后端目录执行（仅绑定本机，不加载主应用或运行构建清理）：

```bash
.venv/bin/python -m uvicorn app.eval_retrieval:app --host 127.0.0.1 --port 58120 --no-access-log --log-level warning
```

须由业务方在本机为运行脚本的进程注入普通用户的短期访问凭据 `ELECTRIC_KB_EVAL_TOKEN`。不使用服务密钥替代用户身份，不在命令参数、文件或聊天中传递凭据。只在获准的开发机上使用，避免打开 SQL 调试日志。以下命令从 EvalHub 根目录运行：

```bash
export EVALHUB_ALLOWED_TARGET_HOSTS=127.0.0.1 EVALHUB_ALLOW_PRIVATE_TARGETS=true
uv run python scripts/electric_kb.py catalog
uv run python scripts/electric_kb.py prepare --kb <目录中的库ID>
uv run python scripts/electric_kb.py run --kb <同一库ID> --cases <上一步输出的候选文件路径>
```

仅当可见目录中恰有一个名称含「电气」的库时可省略 `--kb`。仅取已解析、启用、非受保护、无自定义访问范围的文档；试采最多前 10 份文档各前 10 个切片的开头 500 字。规则提取最多 30 条题，不足不补造。人工检查题意、答案、文档版本、切片 ID 和原始位置，尤其注意文件名提示与原文措辞会使诊断值偏高。重切片后须重新核对证据。

通过统一 Runner、HTTP Target 和四项 Top 5 指标（Recall、Precision、MRR、NDCG）串行执行。只传问题、库 ID、K。候选和本地运行快照保存在忽略目录 `.evalhub/electric/`，包含业务摘录，禁止提交或外传。真实空列表与上游失败分别处理。401 需完成业务登录；403 表示库不可用；409 表示没有合格文档或映射不唯一；502 表示上游或切片映射异常。候选集不是冻结金标，未采集正式问答链路 Trace。

## 授权切片导入和工作台回放（2026-12-15）

以上 `run` 指本机 Top 5 诊断。浏览器登录不会自动授权 CLI。采集端仅接受业务系统已认证、启用且角色为 `user` 的普通账号；管理员不用于批量取数。只选择获准使用的库。候选问题不再自动拼接文件名。同一文档版本和切片仅出一题。

如已有获准导出的切片，不需要在线身份即可先制题：

```bash
uv run python scripts/electric_kb.py prepare --kb <库ID> --export <授权JSON文件>
```

文件为 `{"kbId":"库ID","chunks":[{"documentId":"业务文档ID","documentVersion":"版本字符串","documentName":"文件名","chunkId":"切片ID","quote":"原文","positions":[]}]}`。仅导入不验证在线可见性，不产生检索成绩。运行前仍需业务身份和人工复核。切片原文、候选问题与标准证据不得发往未授权项目。

`run` 完成后，可在**获准存储这些数据的本机 EvalHub 项目**单独提交回放。先确保 API 和 Worker 都已加载本次源码（旧 Compose 镜像不支持；在允许中断的本地开发窗口运行 `docker compose up -d --build api worker`）。由项目方在进程环境提供 `EVALHUB_PROJECT_TOKEN`，与电气身份分开，不在聊天中传递。执行：

```bash
uv run python scripts/electric_kb.py replay --project <EvalHub项目UUID> --snapshot .evalhub/electric/<本机RunID>.json
```

每次提交新建一组资产和 Run，非跨请求原子操作，失败后先检查已创建资产。命令打印的是已提交链接，不是完成证明。进入相同项目打开报告 → 样本 → 查看 Trace。只接受包含独立 `ragflow.retrieval` 采集 Span 的成功快照；标准证据在 Dataset，Target 按输入哈希查找观测，不接收标准答案和历史分数。回放时不会再请求公司网络。Trace 时间是原独立检索时间，非重新请求，不含生成或重排内部步骤。每次回放分配新 Trace/Span ID，保留源 Trace ID。快照哈希不等于来源签名，只导入可信本地文件。

工作台使用已有内置指标 **Top 3**，取实测前 3 名重新计算 Recall、Precision、MRR、NDCG；与本机 Top 5 分开比较。空列表为真实未命中，采集失败或无 Trace 不提交。候选集和阈值均未业务验收，不用于发布判定。

### 本地 Chrome 单文档导出

在已登录的 Chrome 同一用户配置中打开 `http://127.0.0.1:7001/application/knowledge/eval-export.html`（电气前端 Vite 开发入口，非部署页面）。搜索已获准的文件，选一份并确认授权，下载 JSON。仅处理启用、未保护、已上传且解析完成的文档；业务批准仍须人工核对。页面复用应用文档 API，不导出身份信息，不自动上传。下载后按上文 `prepare --kb ... --export ...` 制题；需要真实检索时另行配置普通评测账号。请将含原文的下载文件保存在获准位置。
## 数据集直建检索（开发中）

被测系统 → 接入知识库 → 使用 Worker 可达的已授权 POST /retrieve、知识库 ID 和 SecretRef。请求 query、kb_id、top_k=3，不请求摘录。检查平台和版本双层私网授权。只返回独立检索 data.items 和 data.trace，不代表精排或实际送模上下文。登记不代表联通，GET 405 也不代表 POST 不可用。创建测评时显式选择「知识库仅检索 · Top 3」，默认仍走项目评分。

选择独立项目、已审核的 RAG 数据集版本及具备 RETRIEVAL 能力的 Target。直建检索使用 Recall、Precision、MRR、NDCG，取前 3 条，不自动附加 Judge。此处不是业务严格 Hit@3，不能替代审批。分页不完整时重新加载；缺少标准证据先修订并冻结新版本。无有效观测时不公布命中率。

### 2026-12-15 工作台单题核对

在电气项目打开 `/targets`，保存知识库后在列表下输入问题。项目内 `POST /api/v1/projects/{project_id}/target-versions/{version_id}/retrieval-preview` 仅接受 `query` 作为业务输入，使用 API 进程的授权和访问策略，不写成绩。Worker 也须独立配置相同授权和可达地址。无摘录时按来源、版本和切片核对。

在 `/runs` 创建测评，选择已审核数据集和对应的库，选择「知识库仅检索 · Top 3」。报告的 `knowledgeReview` 取自冻结标准和保存的实际观测；按排名截取前三，复用 chunk 评分匹配规则。每题一次时按题计数，多次运行按 Trial 计数。命中率分母为有标准和有效检索观测的样本。点击题目查看证据及已有 Trace。离线回放不触发在线检索。此诊断不是审批成绩。

### 电气连接器（取代手填接入表单）

平台管理员仅绑定已批准的独立电气项目 EVALHUB_ELECTRIC_PROJECT_ID；Compose 中 EVALHUB_ELECTRIC_BASE 默认 http://host.docker.internal:58120。须在获准范围内将 host.docker.internal 纳入既有 EVALHUB_ALLOWED_TARGET_HOSTS，且 EVALHUB_ALLOW_PRIVATE_TARGETS 与 EVALHUB_ELECTRIC_PRIVATE 都为 true。由管理员在 API、Worker 环境注入普通用户的 ELECTRIC_KB_EVAL_TOKEN，更新服务后进入被测系统 → 连接电气知识库。项目内 POST electric-knowledge：空对象取目录，kb、query 试检索，kb、save=true 保存。只评独立 RAGFlow 检索；聊天增强模式另有问题改写、融合、重排和上下文选择。本轮不主动请求摘录。

### 诊断报告

在电气项目打开测评流水线 → WPS-14 → RAG 报告，按首次命中查看指定来源，点只看未命中展开证据。有效分母不含未采集和错误。报告结论按实际有效样本计算，未设业务批准门槛，不发布达标结论。已知副本另在本机复核，不与冻结指标混用。

电气检索报告与 Trace 分析按项目和 runId 关联，轨迹详情仅用同 traceId 的报告样本补充展示，未采集的原始输入输出保持缺失。相同摘录副本只作诊断提示。

可选 metadata.scenario 用于报告分组，同一切片多题按问题与证据联合匹配；筛选只影响问题列表，不改变全局指标。

检索步骤缺失字段由同轨迹报告补充展示，非原始报文。报告按未命中原因归类；回答类指标不适用。

### 2026-12-15 检索修订

自动检索要求非空 query。knowledgeReview 返回 topK、questionCount、trialCount；rows 以 caseKey、trialId、executionResultId 关联。按 1 起连续名次截取，重复 rank 拒收，断档标记采集不完整。文档和版本须一致；切片 ID 同时存在时只比 ID，否则只接受标准 quote 经空白和大小写规范化后在正文中出现。不可判断返回 DATA_MISSING。按定位键取最高正相关等级，重复召回不再贡献增益。正常空列表保留零分，Precision 分母为 K。副本需人工核验。历史冻结评分待复核，须另建评分批次，禁止重调目标或覆盖旧分。

## 电气知识库 HTTP Adapter（2026-12-16）

`electric-kb` 直接调用电气知识库自有接口：登录、新建会话、绑定知识库、验证独占会话、知识问答。账号和密码只通过 `env://` 或 `secret://` SecretRef 解析；会话令牌不进入 Trace。目标配置必须提供 `gateway_url`、`username_secret_ref`、`password_secret_ref`、非空 `kb_ids` 和 `agent_execution_mode`，并遵守 Target 主机白名单及私网双层开关。知识库返回不携带文档版本时，用目标配置的 `document_version` 对齐标准证据。

电气后端的 `POST /conversations/` 会复用默认标题且无消息的空会话。为避免并发 Trial 共享上下文，适配器在绑定知识库时写入包含本次执行标识的唯一标题，稳定窗口后通过会话搜索确认该会话仍归本 Trial 所有；冲突时重新创建，最多 3 次，否则失败关闭。该外部系统行为与修复记录见 `docs/engineering/LESSONS_LEARNED.md` 的 LL-036。

检索观测优先映射真实字段 `local_doc_id`（兼容 `local_document_id`、`document_id`）、切片 `id`、`similarity`（兼容 `score`）、`document_name`、`local_kb_id` 和 `positions`，不再截断为前 8 条或前 500 字。明确 `chunks=[]` 保留为已采集空列表，`chunks` 缺失为未采集；响应结构错误或无法确定文档版本时 Target 失败，不伪造成 0 分。

`RETRIEVAL_ONLY` 的 `electric-kb` Run 复用现有 `knowledgeReview` 报告和 Trace 分析展示。工作台“接入外部系统”中的电气知识库表单要求填写知识库 ID（多个用逗号分隔）和文档版本；连接测试只验证登录，不发送用例。

工作台模型配置的 `extraParams` 现在由版本列表和详情接口回读，并由编辑请求原样保留；评分模型默认声明 `STRUCTURED_OUTPUT`。Qwen3 等思考模型可配置 `chat_template_kwargs.enable_thinking=false`。OpenAI-compatible Judge 会在提示词中附带冻结的 JSON Schema 并要求只返回一个 JSON 对象；非法 JSON、超时和 Schema 错误继续分别建模，不转为 0 分。

### 2026-12-16 真实联调验证

- `REAL_MODEL_VERIFIED`：`Qwen3.6-27B` 的 `JUDGE` Provider（RAG/LLM/Agent 三类）在“phase1b-e2e-1796901975”和“电气知识库检索评测”两个项目均已激活；真实的 OpenAI-compatible 连接测试和 Judge 结构化输出连接测试均为 `PASSED`。配置只通过 `env://EVALHUB_QWEN_API_KEY` 引用密钥。
- `TEST_VERIFIED`：`tests/unit/test_electric_adapter.py` 覆盖登录、会话绑定、真实字段映射、空检索、失败关闭和并发会话冲突重建；`tests/unit/test_kb_review.py` 覆盖 `electric-kb` 报告；前端覆盖接入表单、思考模式开关、模型扩展参数回读与共享 `KnowledgeReview` 展示。
- `TEST_VERIFIED` + 真实后端联调：质量管理 50 题未审诊断集以 `electric-kb` 真实执行，Run `52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71` 为 `COMPLETED`，50/50 Trial 成功、50 ExecutionResult、50 Trace、50 个不同 conversation id。Recall@3=0.740、Precision@3=0.247、MRR=0.673、NDCG@3=0.690；`knowledgeReview` 为 37 命中 / 13 未命中，且逐题均有关联 Trace。运行墙钟 6 分 15.16 秒（并发 2），Worker 记录的 50 个 Trial 用时均值 14.961 秒、P95 21.918 秒、最大值 25.398 秒。
- 该 50 题集仍是 `UNREVIEWED` 诊断集，以上数值仅证明真实链路与报告读路径可用，不是公司正式验收成绩。

### 2026-12-16 题库扩展与真实复测

- 原始 50 题集保持不变，仍在项目「电气知识库检索评测」中可见；对应真实联调 Run `52fe0dd2-c8e3-44da-b1a1-3d61a7aa4f71` 为 `COMPLETED`，50/50 成功，Recall@3 0.740（37/50）、Precision@3 0.247、MRR 0.673、NDCG@3 0.690。
- 新增数据集 `质量管理 · 16题 V5扩展 · 历史坏例/边界/对抗 · 未审诊断`（dataset `04610e00-ef93-41b1-ab1b-2cb3120bff10`，version `cebed5ed-ce83-4b68-8dca-fc28b266af7b`）。16 条均来自 V4 已存在的固定文档证据，按四类来源标注：6 条历史坏例复测、5 条边界问法、3 条对抗/噪声问法、2 条规程条款改写。没有生产请求日志，因此没有虚构“真实请求”来源。
- 每条扩展样本都记录用户目标、预期结果、固定知识库与文档版本、只供 Evaluator 使用的标准证据、确定性 Top 3 指标和 `UNREVIEWED_CANDIDATE` 审核状态；未把参考里的 Agent 初始环境、工具调用和终态字段套到纯检索目标上。
- 扩展集真实复测 Run `ed0f4b77-ea19-42fd-b7fe-ebfde5fcd0c5` 为 `COMPLETED`，16/16 Trial 成功、16 条 ExecutionResult、16 条 Trace，墙钟 169.68 秒。整体 Recall@3 0.500（8/16）、Precision@3 0.167、MRR 0.427、NDCG@3 0.446。
- 分切片结果：对抗/噪声 3 条 Recall@3 1.000；边界 5 条 0.400；规程条款改写 2 条 0.500；历史坏例复测 6 条 0.333。说明简单噪声没有击穿检索，但表格字段和条款级边界仍是主要短板。
- 16 条中有 8 条未命中，其中 6 条实际返回了已知“同摘录副本”文档（如 `(1).xlsx`、`(1).pdf`）。严格指标不把未确认副本算命中，页面单独提示待核对，详见 `KI-028`。该结果仍不是公司正式验收成绩。
- 另建合并数据集 `质量管理 · 66题 V5 · 50原题及16扩展切片 · 未审诊断`（dataset `97f76315-9629-4873-9848-af464b9d3f5d`，version `03408f0c-b78a-4eb8-a13d-9d8c05247f72`）并完成单次真实复检 Run `6f8977df-dc6e-474b-8351-580b0531d33e`：`COMPLETED`，66/66 Trial 成功、66 条 ExecutionResult、66 条 Trace，墙钟 344.10 秒。整体 Recall@3 0.682（45/66）、Precision@3 0.227、MRR 0.614、NDCG@3 0.631。
- 66 题 Run 的分切片结果与独立 16 题运行一致：V4 原题 50 条 Recall@3 0.740；历史坏例 6 条 0.333；边界 5 条 0.400；对抗/噪声 3 条 1.000；规程改写 2 条 0.500。21 次未命中中有 14 次返回已知同摘录副本，严格指标仍不计为命中。
- 可重复入口：`EVALHUB_ALLOWED_TARGET_HOSTS=host.docker.internal EVALHUB_ALLOW_PRIVATE_TARGETS=true uv run python scripts/electric_quality_extension.py --submit`。脚本生成的文件位于忽略目录 `.evalhub/electric/quality-v5.jsonl`；`--include-base` 可生成 66 题合并候选文件。
- `PL-0009` 报告接口已恢复返回 264 条逐题 `metricResults`（`recall_at_k`、`precision_at_k`、`mrr`、`ndcg_at_k` 各 66 条）；页面的 KPI、热力图、各指标总体/状态、综合分析和分析助手均可正常显示。这是报告读模型的展示修复，评分账本、66 个 Trial 和历史数据均未改写。
