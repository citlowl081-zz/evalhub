# 02 产品需求文档（PRD）

> 状态：第一阶段方案稿  
> 产品名称：EvalHub  
> 目标：为企业内部不同技术栈的 RAG、Agent、Agentic RAG 和通用 LLM 应用提供统一、可复现、可审计的评测平台。

## 1. 产品定义

EvalHub 不是“另一个模型榜单工具”，也不仅是 Trace 看板。它管理的是一条完整的质量证据链：

```text
不可变数据集样本
  + 不可变被测系统版本
  + 不可变评测器与裁判配置
  + 隔离的执行环境
  + 原始执行记录与 Trace
  -> 独立评分记录
  -> 实验对比、失败归因和回归门禁
```

平台必须明确区分以下四类事实：

1. **执行事实**：被测系统实际收到了什么、做了什么、返回了什么。
2. **评分事实**：某个版本的评测器如何解释执行事实并给出分数。
3. **运行事实**：调度、重试、取消、成本、耗时和环境状态。
4. **人的结论**：人工标注、复核、豁免和发布决定。

任何一类事实都不能被另一类静默替代。例如，LLM Judge 解析失败不能写成 0 分，Agent 没有输出预期文字也不能直接判定任务失败。

## 2. 产品目标与非目标

### 2.1 产品目标

| 编号 | 目标 |
|---|---|
| G-01 | 用同一执行引擎承载 RAG、Agent、Agentic RAG 和通用 LLM 应用评测。 |
| G-02 | 所有评测条件可冻结、可追溯、可重放或至少可重新评分。 |
| G-03 | 同时支持公开 Benchmark、企业黄金集、历史失败样本和私有回归集。 |
| G-04 | 支持规则、Schema、LLM Judge、人工标注和自定义 Rubric。 |
| G-05 | 支持黑盒结果评测和白盒 Trace/环境状态评测。 |
| G-06 | 支持批量执行、并发限制、超时、重试、取消、幂等和断点恢复。 |
| G-07 | 支持实验对比、失败归因、回归门禁和版本发布建议。 |
| G-08 | 私有化部署，密钥、数据、运行环境和审计边界清晰。 |
| G-09 | 不伪造分数、不把模拟结果当真实执行、不把同一参考轨迹当唯一正确答案。 |

### 2.2 本阶段非目标

- 不开发完整前端、后台和平台代码，只完成调研、方案和可实施规格。
- 不在 MVP 第一阶段引入 Kubernetes Operator、独立微服务网格或多地域部署。
- 不自研所有 RAG/Agent 指标算法；研究型指标优先集成已验证引擎。
- 不提供生产环境真实副作用测试；Agent 默认在 Mock Tool、测试数据库或隔离沙箱中运行。
- 不把在线生产监控替代离线评测；在线观测是后续补充数据源。
- 不承诺公开 Benchmark 之间分数可比，除非数据集、脚本、模型和配置完全一致。

## 3. 用户与职责

| 角色 | 主要任务 | 关键权限 |
|---|---|---|
| 应用开发者 | 注册 Target、提交回归实验、查看失败样本 | 项目内运行、查看、创建草稿 |
| 评测工程师 | 设计 Dataset/Benchmark/Evaluator、校准 Judge | 项目内编辑、发布评测资产、重评分 |
| 算法工程师 | 比较模型/Prompt/检索策略、做控制变量实验 | 运行、实验编辑、查看 Trace |
| Agent 产品经理 | 定义任务完成标准和业务规则 | 编辑业务断言、审批黄金样本 |
| 数据标注员 | 人工标注、复核低置信度样本 | 仅访问分配任务，受字段脱敏约束 |
| 平台管理员 | 租户、配额、密钥引用、Worker 与插件管理 | 系统级配置 |
| 安全/审计人员 | 查看审计、隔离策略、数据访问记录 | 只读审计与合规导出 |

权限是 RBAC + 项目数据边界。系统管理员默认不自动拥有业务数据明文读取权；紧急运维需显式授权并留审计。

## 4. 核心使用场景

### 4.1 RAG 评测

用户导入企业知识问答黄金集，冻结一个检索服务和生成服务版本，选择独立检索、独立生成或端到端评测。系统保存实际检索上下文、排序、模型回答、引用和 Trace，并分别计算检索指标、生成指标和业务规则分。

必须支持：

- Recall@K、Precision@K、MRR、NDCG@K。
- Context Precision、Context Recall、Faithfulness、Answer Correctness、Answer Relevancy。
- 拒答准确率和引用准确率。
- 用标准上下文替换实际上下文，隔离生成质量。
- 用标准答案上下文或不同 Top-K 做控制变量实验。
- 对同一次执行重新选择指标或 Judge 版本重新评分。

### 4.2 Agent 评测

用户定义任务、初始环境、可用工具、Mock/真实测试服务、业务规则和终态断言。Runner 为每个 Trial 创建独立环境，执行 Agent，收集 Trace 和 Tool 调用，然后验证环境状态、业务规则、通信要求和异常恢复情况。

必须支持：

- Task Completion、Tool Selection Accuracy、Argument Correctness。
- Trajectory Quality、Efficiency、Error Recovery。
- Environment State Verification、Business Rule Compliance。
- Repeated Execution Stability、pass^k。
- Mock Tool、环境重置、超时、取消和隔离。
- 允许同一业务终态由不同工具路径达成。

### 4.3 通用 LLM 应用

用户提交输入、期望输出、Rubric 或 JSON Schema，选择规则、Judge 或人工评测。平台支持 CI 门禁：阈值未通过时返回失败，但执行错误、Judge 错误和不适用指标使用独立状态，不污染质量分。

### 4.4 失败回流与回归

用户从失败 Trial 创建候选黄金样本，补全标准答案、业务标签、风险等级和来源；审核后发布新的 DatasetVersion 或 BenchmarkVersion。旧 Run 始终引用旧版本，不因新样本加入而改变。

## 5. 功能需求

### 5.1 数据集与 Benchmark

| 编号 | 优先级 | 需求 |
|---|---|---|
| FR-DS-001 | P0 | 创建 Dataset，支持 CSV、JSONL、Parquet 导入和 API 写入。 |
| FR-DS-002 | P0 | DatasetVersion 发布后不可修改；修订必须产生新版本。 |
| FR-DS-003 | P0 | 每个 TestCase 有稳定 `case_key`，版本内唯一。 |
| FR-DS-004 | P0 | 保存原始数据哈希、Schema、字段统计、导入日志和样本数。 |
| FR-DS-005 | P0 | 支持黄金集、回归集、失败回流集和公开 Benchmark 映射。 |
| FR-DS-006 | P1 | 支持数据脱敏、字段级可见性和敏感数据标记。 |
| FR-BM-001 | P0 | BenchmarkVersion 冻结用例集合、切片、指标、阈值、环境要求和任务协议。 |
| FR-BM-002 | P0 | 支持 RAG、Agent、通用 LLM 三类 Benchmark manifest。 |
| FR-BM-003 | P0 | 支持 Benchmark 草稿、校验、发布、弃用和复制。 |
| FR-BM-004 | P1 | 支持引用外部 EvalScope/Inspect/Promptfoo/tau2 任务包。 |

### 5.2 被测系统与环境

| 编号 | 优先级 | 需求 |
|---|---|---|
| FR-TG-001 | P0 | 注册 Target，类型可为 HTTP、OpenAI-compatible、Python SDK、外部引擎或人工输入。 |
| FR-TG-002 | P0 | TargetVersion 冻结入口、模型、Prompt、检索配置、代码提交、镜像 digest 或 SDK 版本。 |
| FR-TG-003 | P0 | 支持连接检查、能力探测和最小 smoke test，但不产生正式评测结果。 |
| FR-ENV-001 | P0 | Environment 定义运行镜像、Tool Mock、网络策略、初始状态和重置协议。 |
| FR-ENV-002 | P0 | 每个 Agent Trial 必须使用独立环境实例，禁止 Trial 间共享可写状态。 |
| FR-ENV-003 | P0 | 环境状态验证必须支持确定性断言和状态快照/hash。 |
| FR-SEC-001 | P0 | 密钥只保存引用；Run 快照禁止包含明文密钥。 |

### 5.3 Evaluator 与 Judge

| 编号 | 优先级 | 需求 |
|---|---|---|
| FR-EV-001 | P0 | Evaluator 声明名称、版本、适用类型、所需字段、输出 Schema、阈值和实现摘要。 |
| FR-EV-002 | P0 | 支持规则、JSON Schema、确定性脚本、LLM Judge、RAG 外部指标和人工评测。 |
| FR-EV-003 | P0 | 同一 Evaluator 的配置变化必须产生新版本。 |
| FR-EV-004 | P0 | 输出必须区分 PASS、FAIL、NOT_APPLICABLE、DATA_MISSING、EVALUATOR_ERROR、JUDGE_ERROR、INFRASTRUCTURE_ERROR、CANCELLED，并独立记录 Target 执行状态。 |
| FR-EV-005 | P0 | Judge 响应必须通过结构化 Schema 校验；解析失败不得变成 0 分。 |
| FR-JD-001 | P0 | JudgeProvider 支持 OpenAI-compatible 内部服务，并冻结模型、温度、Prompt、Schema、重试和抽样策略。 |
| FR-JD-002 | P1 | 支持多 Judge 投票、位置交换、置信度和人工校准记录。 |

### 5.4 执行与实验

| 编号 | 优先级 | 需求 |
|---|---|---|
| FR-RUN-001 | P0 | 创建 EvaluationRun 时生成完整冻结快照，后续资产更新不得改变该 Run。 |
| FR-RUN-002 | P0 | 支持并发上限、超时、重试、取消、暂停和断点恢复。 |
| FR-RUN-003 | P0 | 每个 Trial 的创建、执行、评分具有幂等键。 |
| FR-RUN-004 | P0 | Worker 崩溃后可通过租约和 checkpoint 恢复，不重复生成同一次 Attempt。 |
| FR-RUN-005 | P0 | 保存原始输出、Tool 调用、Trace、成本、Token、延迟和状态。 |
| FR-RUN-006 | P0 | ExecutionResult 与 EvaluationResult/Score 分表保存。 |
| FR-RUN-007 | P0 | 支持对历史 ExecutionResult 只重新运行评分。 |
| FR-EXP-001 | P0 | Experiment 冻结基准条件，允许比较 TargetVersion、EvaluatorVersion 或配置变量。 |
| FR-EXP-002 | P0 | 展示指标差异、置信区间/稳定性、失败分类和样本级差异。 |
| FR-EXP-003 | P1 | 支持回归门禁和发布审批。 |

### 5.5 人工评测与回流

| 编号 | 优先级 | 需求 |
|---|---|---|
| FR-HL-001 | P0 | 可从失败 Trial 生成候选黄金样本。 |
| FR-HL-002 | P0 | 人工标注需保存标注人、时间、RubricVersion、理由和修订历史。 |
| FR-HL-003 | P0 | 人工结论不得覆盖原始自动评分，必须追加新 Score 或新 EvaluationResult。 |
| FR-HL-004 | P0 | 支持低置信度、分歧和 Judge 失败样本进入复核队列。 |

## 6. 状态与结果语义

### 6.1 Trial 状态

```text
PENDING -> QUEUED -> RUNNING -> EXECUTED -> EVALUATING -> COMPLETED
                       |             |                      |
                       v             v                      v
                    CANCELLED      FAILED              COMPLETED_WITH_ERRORS
                       |
                       v
                    TIMED_OUT
```

`EXECUTED` 表示 Target 已返回原始结果，不代表质量通过。`COMPLETED` 表示至少有一个有效评分或明确全部指标不适用；错误必须显示在汇总中。

### 6.2 评分状态

| 状态 | 含义 | 是否进入质量分母 |
|---|---|---|
| `PASSED` | 指标有效且达到阈值 | 是 |
| `FAILED` | 指标有效且未达到阈值 | 是 |
| `NOT_APPLICABLE` | 该样本/指标不适用 | 否，但单列数量 |
| `DATA_MISSING` | 指标所需字段未采集 | 否，标识评测不完整 |
| `EVALUATOR_ERROR` | Evaluator 内部失败 | 否，按评测错误汇总 |
| `JUDGE_ERROR` | Judge 超时、拒绝或解析失败 | 否，按裁判错误汇总 |
| `INFRASTRUCTURE_ERROR` | 平台环境、队列、存储等基础设施故障 | 否，按基础设施错误汇总 |
| `CANCELLED` | 用户或平台取消 | 否，单列取消 |
| `MANUAL_REQUIRED` | 未达到自动判定条件 | 否，进入人工队列 |

任何图表都必须同时展示有效样本数、错误数和不适用数，禁止只显示平均分。

执行结果状态独立于评分状态：`SUCCEEDED`、`PARTIAL`、`TARGET_FAILED`、`PLATFORM_FAILED`、`TIMED_OUT`、`CANCELLED`。Agent 因无法完成任务、循环、超步数等自身原因导致的 `TARGET_FAILED` 必须计入端到端失败，不得通过排除分母提高成功率。

Run 汇总至少同时输出：

- `Conditional Quality Score`：仅对执行成功且指标有效的 Trial 汇总质量。
- `Execution Success Rate`：执行服务成功返回的比例。
- `End-to-End Task Success Rate`：所有非用户取消 Trial 中任务成功的比例，含 Target 业务失败。
- `Evaluation Coverage`：预期 Evaluator 结果中实际获得有效/不适用结论的比例。
- `Infrastructure Error Rate`：基础设施故障占已计划 Trial 的比例。
- `Judge Error Rate`：Judge 调用中发生 TIMEOUT/REFUSED/INVALID_JSON/SCHEMA_ERROR 的比例。

必需指标数据缺失时，Run 状态为评测不完整，不得通过门禁。

## 7. 非功能需求

| 维度 | 要求 |
|---|---|
| 可复现 | Run 必须可通过冻结快照和原始输入重放或重评分；不可重放的动作必须保存外部证据。 |
| 可靠性 | Worker 崩溃不丢失已提交 Trial；重试不产生重复有效 Attempt；取消在 30 秒内传播到支持取消的适配器。 |
| 隔离 | Agent 默认无生产写权限；网络默认拒绝；每个 Trial 状态隔离。 |
| 性能 | MVP 单 Worker 池支持不少于 20 个并发 Trial；并发上限可按 Target/Judge/环境分别配置。 |
| 可观测 | 每个 Run/Trial 有结构化事件、Trace ID、成本、延迟和错误码。 |
| 安全 | 密钥不以明文进入数据库、日志、快照和 Trace；敏感内容可脱敏。 |
| 可维护 | 外部引擎有固定版本、许可证清单和契约测试。 |
| 可扩展 | 新 Target/Evaluator/Collector 通过注册表加载，不修改 Runner 核心。 |
| 审计 | 资产发布、Run 取消、重评分、人工结论和权限变更均有审计事件。 |
| 合规 | 支持数据保留期限、导出和删除请求；删除策略不破坏审计最小证据。 |

## 8. 第一阶段 MVP 范围

MVP 只验证统一引擎的核心闭环，不建设完整企业后台。

### 8.1 必做

- 一个 PostgreSQL 数据模型和 Alembic 基线。
- 一个 FastAPI 管理面，至少支持 Dataset、Target、Benchmark、Evaluator、Run、Result、Score 的读写。
- 一个 Celery/Redis 批量执行器，支持并发、超时、重试、取消和幂等。
- 一个 RAG Demo：真实文档导入、真实检索、真实生成、实际上下文保存、检索与生成指标。
- 一个 Agent Demo：Mock Tool、独立环境、状态重置、Tool Trace 和确定性终态断言。
- 两个 Demo 使用同一 `Run/Trial/ExecutionResult/EvaluationResult/Score` 协议。
- 冻结快照、原始结果持久化和重新评分。
- 基础 Pytest 单元/集成测试和一个实验对比报告。

### 8.2 可延后

- 完整 React 管理界面。
- 多 Judge 投票和复杂人工标注工作流。
- Langfuse/MLflow 双向同步。
- MinIO 对象存储，如果本地文件存储先满足 MVP。
- 大规模 K8s、gVisor 和 VM 沙箱。
- 公开 Benchmark 全量迁移。

### 8.3 MVP 退出标准

1. RAG 与 Agent Demo 能在干净环境按文档命令重复运行。
2. 所有正式分数均来自真实模型、真实检索或真实 Mock Tool 执行，不存在硬编码得分。
3. 任一 Demo Trial 可展示输入、原始输出、Trace、Evaluator 版本、得分理由和状态。
4. 修改数据或 Evaluator 后旧 Run 结果不变，新 Run 产生新版本引用。
5. 对一个已执行 Trial 只重新评分时，ExecutionResult 保持不变，新 Score 可追溯。
6. 人为制造执行错误、Judge 解析失败和指标不适用时，系统分别记录，不合并成 0 分。
7. 杀死 Worker 后恢复不会产生同一 Trial 的重复有效 Attempt。
8. Agent Demo 的错误路径不会写入生产服务或未隔离的数据库。

## 9. 假设、风险与待确认事项

### 9.1 已采用假设

- 第一阶段为单公司、单部署单元，多租户先以 Organization/Project 逻辑隔离。
- 内部模型服务至少支持 OpenAI-compatible HTTP；非兼容协议通过自定义 Adapter 接入。
- 初始团队规模为 3-5 名工程师，采用模块化单体和独立 Worker。
- 业务数据主要为文本、JSON 和对象文件；超大规模多模态流媒体不在 MVP 范围。
- MVP 使用 PostgreSQL 保存元数据，原始大对象可先落本地/共享存储，再升级 MinIO/S3。

### 9.2 主要风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| 各团队 Agent Tool 协议不统一 | Adapter 数量增长 | 先定义最小事件协议，工具执行由 Target/Environment 实现，平台只记录标准事件。 |
| LLM Judge 不稳定 | 回归结果误报 | 固定 Judge、重复试验、人工校准、确定性优先。 |
| 公开 Benchmark 许可证不清 | 无法合规发布 | 数据集许可单独审查。 |
| 数据敏感度差异大 | 跨项目泄漏 | 项目边界、字段策略、密钥引用和脱敏管线。 |
| 外部引擎升级破坏指标可比性 | 历史分数不可比较 | 版本锁定、兼容测试、旧版本环境保留。 |
| 业务终态难以抽象 | Agent 评分偏差 | 为每类环境提供 `snapshot()`/`assert()` 插件，禁止只看文字答案。 |

### 9.3 待确认

1. 公司现有身份系统：OIDC/LDAP/内部 SSO 的具体协议。
2. 现有对象存储和 MLflow/Langfuse 是否可复用。
3. 内部模型服务是否全部 OpenAI-compatible，是否需要私有 CA。
4. Agent Demo 的目标业务域、Mock Tool 数量和状态存储方式。
5. RAG Demo 的文档来源、分块标准、Embedding 模型和向量库。
6. 数据保留、脱敏、导出和删除的合规要求。
7. 是否需要 GPU Worker 或仅调用远程模型服务。
8. 第一版回归门禁以“分数不下降”还是“关键用例全通过”为准。
