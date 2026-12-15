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
