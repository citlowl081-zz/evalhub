# 01 开源框架技术调研与选型对比

> 状态：第一阶段方案稿  
> 调研基准日：2026-12-10  
> 适用项目：EvalHub 企业级 RAG + Agent 统一评测中台  
> 结论摘要：不自研所有指标，不直接 fork 单一开源平台。建议自研企业级数据治理、执行编排、版本冻结和评分生命周期，按能力集成 Ragas、DeepEval、EvalScope、Inspect AI，并将 MLflow、Langfuse 作为可选的实验追踪或可观测性生态，而不是核心领域模型。

## 1. 调研方法与证据边界

本次调研以各项目官方仓库、官方文档、许可证文件和核心源码为准，并锁定 2026-12-10 当日默认分支的最新提交，避免把不同版本的抽象混在一起。GitHub 元数据显示 `explodinggradients/ragas` 已重定向到 `vibrantlabsai/ragas`，下文按当前官方仓库记录，但保留原项目链接作为历史来源。

| 项目 | 锁定的默认分支提交 | 许可证 | 官方文档 |
|---|---|---|---|
| EvalScope | `7214e2713595caed0a7b2461da24c3ecce29e781` | Apache-2.0 | <https://evalscope.readthedocs.io/en/latest/> |
| Ragas | `8c63f10d500c44efbf24fdb9e2920de2104c321c` | Apache-2.0 | <https://docs.ragas.io/en/latest/> |
| DeepEval | `895258baaa72f63be9d1970814499b84b157e29d` | Apache-2.0 | <https://deepeval.com/docs/getting-started> |
| Langfuse | `9f2edfd1acd9fbf2ab09b581409d5cf311fb6869` | 核心 MIT；`ee/` 等目录为商业许可 | <https://langfuse.com/docs/evaluation/overview> |
| MLflow | `105f641974520d83853af4be1b20babd0c3629bc` | Apache-2.0 | <https://mlflow.org/docs/latest/genai/eval-monitor/> |
| Inspect AI | `3a532726956c68ad3099dffba0722092b87a6bca` | MIT | <https://inspect.aisi.org.uk/> |
| Promptfoo | `be4c375edf8231373fc41b665953ba166337325a` | MIT | <https://www.promptfoo.dev/docs/getting-started/> |
| tau2-bench | `d92229001ad574251e4696545abcae1e74c3edaf` | MIT | <https://github.com/sierra-research/tau2-bench/tree/main/docs> |

版本说明：DeepEval 仓库声明版本 `4.3.7`；Langfuse `package.json` 为 `4.95.0`；MLflow 为 `3.18.2.dev0`；Promptfoo 为 `0.127.0`；tau2-bench 为 `2.0.0`。EvalScope、Ragas、Inspect AI 的发布版本由构建流程动态生成，正式接入时必须另存 PyPI 包版本和 wheel 哈希，不能只看仓库提交。

调研只得出架构与集成判断。本文不声称任何框架在 EvalHub 场景下已有性能或质量结果；所有指标效果必须在后续 Demo 中进行可复现实验。

## 2. 项目逐个分析

### 2.1 EvalScope

**定位。** EvalScope 是偏“模型与服务评测工具箱”的框架，覆盖公开 Benchmark、OpenAI-compatible API、本地模型、推理性能压测、VLM/AIGC、Agent 模式和 RAG 后端。它的优势是现成 Benchmark 多、模型接入广、报告和性能测试较完整。

**核心架构。**

- `DataAdapter` 把数据加载、推理、指标计算、聚合和报告串成基准专用流水线；一个 Benchmark 的适配器同时承担数据转换和评分语义。
- `BenchmarkMeta` 与 `DataAdapter` 通过注册表注册，内置 Benchmark 采用懒加载，插件可按名称解析。
- `DefaultEvaluator` 将多个 subset 合并为统一工作池，逐样本推理和评分，并把预测结果、评分结果以内置缓存机制落盘，支持断点续跑式缓存命中。
- `TaskState`、`Sample`、`SampleScore`、`AggScore` 构成样本执行和聚合协议；Judge 由统一的 `OutputContract` 校验 JSON 结构，解析失败是 `parse_error`，不会静默转成 0 分。
- Agent 模式已有 AgentLoop、Docker/E2B 沙箱、工具、Trace 和外部 Agent Bridge，但仍以 Benchmark 执行为中心。

**对本项目的价值。**

- 可复用：公开 Benchmark 目录、模型 API 适配、性能指标采集、Judge 输出契约、部分 Agent Sandbox 适配器。
- 应封装：Benchmark 注册和运行作为外部执行引擎插件，不把 EvalScope 的 `DataAdapter` 直接暴露为 EvalHub 核心领域模型。
- 不应直接继承：企业数据集版本、审批发布、实验对比、多租户、原始结果重评分、业务规则 DSL、环境生命周期。

**主要风险。** 上游迭代快且 Benchmark 数量多；若 fork，内部平台会被上游数据结构、CLI、报告格式和依赖升级节奏绑定。EvalScope 的缓存和报告适合单次评测，但不能替代企业级任务租约、幂等、审计和重新评分账本。

### 2.2 Ragas

**定位。** Ragas 是以 RAG/LLM 应用指标和测试数据生成为中心的指标库，提供传统指标、LLM Judge、单轮/多轮 Agent 指标和合成数据集能力。

**核心架构。**

- `EvaluationDataset` 承载单轮、多轮样本；`Metric` 声明 `required_columns`，明确单轮或多轮所需字段。
- `evaluate`/`aevaluate` 校验字段、初始化 LLM 和 Embedding、为每个 metric × sample 提交任务，由 `Executor` 执行；`RunConfig` 统一超时、重试、并发和随机种子。
- `BaseRagasLLM`、`BaseRagasEmbedding` 将模型调用与指标实现解耦，支持缓存和异步调用。
- `MetricResult` 保留值、原因和最小 Trace，适合作为统一评分结果的一种来源。

**对本项目的价值。**

- 最适合作为 RAG 指标引擎：Context Precision、Context Recall、Faithfulness、Answer Relevancy、Answer Correctness、Noise Sensitivity 等。
- 可复用其字段声明、Judge 结构化输出和指标结果。
- 需要 EvalHub 负责固定 Ragas 版本、Prompt、Judge 模型、Embedding、阈值和语言设置，否则同名指标不可比较。

**主要风险。** Ragas 仍快速演进，部分接口存在弃用路径；不同版本的 Judge Prompt 和指标定义可能变化。必须在 `EvaluatorVersion` 中记录包版本、指标类和参数快照。Ragas 不负责企业数据集治理、环境隔离、Agent 业务终态验证或统一调度。

### 2.3 DeepEval

**定位。** DeepEval 是接近 Pytest 体验的 LLM 应用测试框架，覆盖 RAG、Agent 轨迹、多轮对话、MCP 和自定义 G-Eval/DAG 指标。

**核心架构。**

- `LLMTestCase`、`ConversationalTestCase`、`Golden` 定义输入、检索上下文、工具调用和期望结果。
- `BaseMetric` 统一 `measure`、`a_measure`、阈值、原因、Token 成本、错误和 Trace 关联；Agent 指标可按 trace/span 运行。
- `evaluate` 和 `assert_test` 形成“批量实验”和“CI 断言”两个入口；本地 `TestRun` 记录数据集 ID/版本、超参数、Prompt、成本与结果。
- 支持 OTel Trace 适配和离线 Trace 评测，适合白盒过程评测。

**对本项目的价值。**

- 最适合作为 Agent 轨迹指标、G-Eval/Rubric、部分 RAG 指标和 CI 回归门禁的补充引擎。
- 可借鉴其“指标阈值 + 失败原因 + 成本 + Span 归属”的结果模型。
- 可利用 `assert_test` 为开发者提供轻量本地体验，但平台级运行仍走 EvalHub Runner。

**主要风险。** DeepEval 的云端能力与开源框架需明确解耦；默认评测体验偏 Python/CI。平台不能依赖其云端账户或默认模型配置，所有 Judge 必须走公司 `JudgeProvider`。Agent 指标若只看轨迹相似度，不能替代业务环境终态检查。

### 2.4 Langfuse

**定位。** Langfuse 是 OpenTelemetry 原生的 AI 工程与 Agent 可观测平台，包含 Trace、Prompt、Dataset/Experiment、LLM-as-a-Judge、代码 Evaluator、人工标注和看板。

**核心架构。**

- Web、Worker、PostgreSQL、ClickHouse、Redis、对象存储组合，Trace/Score 是重要领域实体，支持 OTLP 摄取。
- Dataset 有输入/期望输出 JSON Schema；Experiment 以 Dataset Run/Item 和 Trace 关联组织。
- Evaluator 定义有稳定 ID 和版本，类型包括 LLM-as-Judge、Code、Decision Model；Evaluation Rule 对 Observation 或 Trace 采样并执行，变量映射可显式定义。
- Langfuse 的 Score 有数值、布尔、分类和自由文本等类型，适合在线反馈与分析。

**许可证边界。** 根目录 `LICENSE` 表明核心为 MIT，但 `ee/`、`web/src/ee/`、`worker/src/ee/`、`packages/shared/src/server/ee/` 受 Enterprise License 约束。私有化部署若要使用企业目录能力，必须单独完成法律和商业授权审查，不能把“仓库开源”理解为所有目录均可自由使用。

**对本项目的价值。**

- 最适合作为 Trace/观察、在线采样评测、人工标注和 Prompt/Experiment 可视化生态。
- 可复用其 OTel、Evaluator 版本、变量映射、Score 数据类型和采样规则设计。
- 不建议把 Langfuse 当作状态化 Agent 环境编排器；它擅长观察和评分，不定义业务环境重置、Mock Tool 副作用、数据库终态断言和隔离执行租约。

**主要风险。** 技术栈重，部署依赖 ClickHouse/Redis/对象存储；开源核与企业目录的许可边界需要纳入 SBOM 和部署清单。若 EvalHub 同时自建 Trace，必须明确单一主账本，建议 EvalHub 保存评测必需 Trace，Langfuse 通过 OTel 接收镜像而非作为唯一真实源。

### 2.5 MLflow

**定位。** MLflow 是成熟的实验追踪、模型生命周期和 GenAI 工程平台，提供 Evaluation、Dataset、Assessment、Trace、Prompt、AI Gateway 等能力。

**核心架构。**

- Experiment/Run 是稳定的实验管理骨架，参数、指标、标签、Artifact 和 Trace 可关联。
- 新一代 `mlflow.genai.evaluate` 采用 Dataset + predict function + Scorer 的工作流；Assessment 支持数值、布尔、字符串、来源、理由和 Span 归属。
- 官方文档说明评估数据集挂在 Experiment 下，可从 Trace 回流；Scorer 可覆盖内置 Judge 和自定义逻辑。
- 旧 `mlflow.evaluation` 模块在源码中已明确标记 legacy，计划由 `mlflow.entities.Assessment` 和 tracing assessment API 取代，因此集成必须使用当前 `genai` API，不能按旧博客实现。

**对本项目的价值。**

- 可复用：Experiment/Run 基础概念、Artifact 管理、SDK 生态、Trace/Assessment、模型和 Prompt 版本化经验。
- 可选作为外部实验追踪 sink：EvalHub 通过 exporter 写入 MLflow，便于已有 ML 平台团队复用看板。
- 适合通用 LLM 应用、离线数据集评测和回归对比；Agent 环境编排仍不是其核心模型。

**主要风险。** 直接基于 MLflow 建模会受通用 ML/GenAI 实体约束，Dataset Version、Environment Spec、Mock Tool、目标版本、Trial Attempt 和业务终态断言需要大量扩展表或标签约定。大规模二次开发后仍要维护 MLflow 升级兼容层，且平台团队会被其 UI/API 形状牵引。

### 2.6 Inspect AI

**定位。** UK AI Security Institute 的评测框架，强调 Task = Dataset + Solver + Scorer，具有强沙箱、Agent、并行、日志、离线重评分和可复用任务包能力。

**核心架构。**

- `Task` 明确组合 Dataset、Solver、Scorer、Sandbox、Epoch、限制和 Checkpoint；有 setup、cleanup、工具审批和评测级限制。
- `Solver` 对 `TaskState` 做异步变换，Agent 只是更复杂的 Solver；`Scorer` 产出 `Score`，再由 Metric 聚合。
- 样本按 `(sample_id, epoch)` 调度，支持并发、失败重试、取消、动态追加样本、分片、样本级 checkpoint 和 resume。
- Sandbox 以 per-sample 环境为核心，Docker Compose 内置，支持 Kubernetes、VM 和云沙箱扩展；执行、资源和网络边界有明确文档。
- Eval Log 可离线重评分，Scorer 与执行日志分离，适合审计。

**对本项目的价值。**

- 最适合作为“统一 Harness 设计参照系”：Task/Solver/Scorer、Epoch/Trial、Sample Scheduler、Sandbox、离线重评分。
- 可作为外部执行引擎接入复杂开源 Benchmark，尤其是需要沙箱和高风险 Agent 的任务。
- 可借鉴其 plan-order 结果、失败隔离、checkpoint、日志不可变性和工具审批。

**主要风险。** 其 Task 模型偏 Python 任务包，企业 Dataset/Benchmark 版本、审批流、多租户与业务数据集管理需另建。直接 fork 会把平台绑定在 Inspect 的 Python 编程模型和日志格式上；应通过 `TargetAdapter`/`EngineAdapter` 封装。

### 2.7 Promptfoo

**定位。** Promptfoo 是声明式、面向 CI/CD 的 Prompt/Agent/RAG 评测与红队工具，TypeScript 生态强，适配多种 Provider。

**核心架构。**

- TestSuite 由 providers、prompts、tests/assertions 组成，通过 CLI/YAML/JSON 和库 API 执行。
- Evaluator 明确拆分 suite orchestration、single case execution/grading、runtime/store composition；`EvaluationStore` 与结果 Writer 可替换，便于内存、本地或服务化运行。
- `ResultFailureReason` 至少区分断言失败与执行/评分错误；结果保留 provider 响应、Trace 和 grading result。
- 自适应限流按 provider/API key 分开维护 FIFO slot queue，使用 AIMD 调整并发，支持 429、`Retry-After`、指数退避和抖动。

**对本项目的价值。**

- 可借鉴声明式 Benchmark 配置、CI 回归体验、错误分类和自适应并发调度。
- 可作为前端/Agent 团队的自助 CI 引擎或红队补充，结果通过 `EngineAdapter` 汇入 EvalHub。
- 最佳用途是轻量、快速、多 Provider 对比；不适合作为企业统一数据账本。

**主要风险。** Node.js 运行时和 Provider/Assertion 依赖较多；将 Python 主平台与 Node 引擎混布需要独立 Worker 镜像和协议边界。不得把其本地 YAML 配置作为唯一 Benchmark 真源。

### 2.8 tau2-bench

**定位。** tau2-bench 是客户服务工具 Agent 的仿真 Benchmark，强调 Agent-User 双控制、工具调用、数据库终态和通信结果，不是通用平台。

**核心架构。**

- Task、UserScenario、Action、EnvAssertion、EvaluationCriteria 和 RewardType 定义任务。
- `reward_basis` 决定最终奖励；默认 `DB + COMMUNICATE`。参考 `actions` 只用于在全新环境回放得到目标 DB 终态，不要求 Agent 完全复制路径；只有显式加入 `ACTION` 时才要求匹配参考轨迹。
- `EnvironmentEvaluator` 验证数据库终态和环境断言；`ActionEvaluator` 只作路径诊断；通信和自然语言断言分别由语义 Judge 或 LLM Judge 处理。
- Runner 分为单次 simulation、从配置构建、批量执行（并发、checkpoint、retry）三层；运行配置冻结语言、Benchmark、模型、种子、评分器等。

**对本项目的价值。**

- 可直接作为 Agent 环境终态验证的参考协议和首个高价值外部 Benchmark。
- 应复用“多路径可接受、终态优先、参考轨迹只作诊断”的思想，禁止把单条参考轨迹当作默认唯一正确路径。
- 可借鉴环境重置、DB hash、env assertions、communication checks 和重复 trial 设计。

**主要风险。** 领域专用、依赖较强，且 2.0 与 1.x 结果不可直接比较。企业 Agent 往往有自己的 Tool 协议和状态存储，需要 `AgentEnvironment` 适配层，不能假设所有系统都使用 tau2 的数据库。

## 3. 能力对比

评分说明：`强` 表示原生能力成熟；`中` 表示可通过扩展实现；`弱` 表示需要自研或外部补齐；`N/A` 表示不属于其核心目标。

| 能力 | EvalScope | Ragas | DeepEval | Langfuse | MLflow | Inspect AI | Promptfoo | tau2 |
|---|---|---|---|---|---|---|---|---|
| 公开 Benchmark | 强 | 中 | 中 | 弱 | 中 | 强 | 中 | 强（领域） |
| RAG 指标 | 中 | 强 | 强 | 中 | 中 | 中 | 中 | 弱 |
| Agent 过程评测 | 中 | 中 | 强 | 中（Trace） | 中（Trace/Scorer） | 强 | 中 | 强（领域） |
| 环境隔离/沙箱 | 强 | 弱 | 弱 | 弱 | 弱 | 强 | 中 | 强（领域） |
| 数据集版本治理 | 弱 | 弱 | 中（云） | 中 | 中 | 弱 | 弱 | 中（Benchmark） |
| 实验对比 | 中 | 中 | 中 | 强 | 强 | 中 | 中 | 强（Benchmark） |
| 原始结果与评分解耦 | 中 | 中 | 中 | 强 | 强 | 强 | 强 | 强 |
| 任务调度/并发/重试 | 中 | 中 | 中 | 强（在线） | 中 | 强 | 强 | 强 |
| 多租户/企业权限 | 弱 | N/A | 中（云） | 强（部分 EE） | 中 | 弱 | 中 | 弱 |
| 私有化部署 | 强 | 强（库） | 强（库） | 强（组件多） | 强 | 强 | 强 | 强 |
| 许可证复杂度 | 低 | 低 | 低 | 中高（Open Core） | 低 | 低 | 低 | 低 |

## 4. 复用、封装与自研边界

### 4.1 应复用

1. **指标实现**：优先集成 Ragas 和 DeepEval，避免重复实现 Faithfulness、Context Precision、G-Eval、Tool Correctness 等研究型指标。
2. **公开 Benchmark 与任务包**：通过引擎插件调用 EvalScope、Inspect AI、Promptfoo、tau2，不让平台核心依赖其内部类。
3. **OTel 与 Trace 生态**：采用 OpenTelemetry 语义约定；Langfuse 和 MLflow 作为 exporter/sink，不作为测评主账本。
4. **成熟调度思想**：借鉴 Inspect 的 sample scheduler/checkpoint、Promptfoo 的 provider 级限流和错误分类、EvalScope 的工作池与缓存。
5. **Judge 结构化输出**：采用 Pydantic/JSON Schema 校验；解析失败、超时和拒绝必须单独标识。

### 4.2 应封装

1. `DatasetAdapter`：把 CSV/JSONL/Parquet/Hugging Face/内部 API 转为统一 `TestCase`。
2. `TargetAdapter`：Black-box HTTP、Python SDK、OpenAI-compatible API、Trace import、Inspect/EvalScope/Promptfoo engine 都由适配器接入。
3. `EvaluatorAdapter`：统一外部指标的输入字段、Judge 配置、结果状态和错误语义。
4. `TraceAdapter`：OTLP、OpenInference、Langfuse、MLflow、自定义 Trace 统一映射到 `Trace/Span`。
5. `ArtifactSink`：MinIO/S3/本地存储，统一内容寻址、脱敏和保留策略。

### 4.3 必须自研

1. 企业级 `Dataset / DatasetVersion / Benchmark / BenchmarkVersion` 不可变发布与审批。
2. `Target / TargetVersion / Environment / EnvironmentVersion` 的冻结、隔离和密钥引用。
3. `Experiment / EvaluationRun / Trial / Attempt` 账本，以及并发、租约、取消、幂等、断点恢复。
4. 原始执行与评分分账；同一条执行可被不同 Evaluator 版本独立重评分。
5. 业务规则 DSL、确定性环境终态验证、Agent 多路径允许集。
6. 多租户权限、审计、数据分类、敏感字段脱敏、成本配额。
7. RAG 控制变量实验、失败归因、回归门禁和人工复核闭环。

## 5. 两条二次开发路线对比

### 5.1 路线 A：基于 MLflow 二次开发

**适合条件。** 公司已有成熟 MLflow 平台，核心诉求是 experiment tracking、Trace、Scorer 和通用 LLM 应用回归；Agent 环境复杂度和多租户定制较低。

**优势。**

- Experiment/Run、Artifact、模型/提示词和 Trace 生态成熟。
- Python/Java/TypeScript 接入面广，私有化路径清晰。
- 现成 UI 和 SDK 能降低早期投入。

**必须补齐。**

- DatasetVersion 发布、冻结、行级校验和数据隔离。
- TargetVersion/EnvironmentVersion/Mock Tool/状态重置。
- Trial 级幂等、审批、成本配额、失败分类和不适用指标。
- 业务 DSL、确定性状态断言、Agent 多路径判断。
- 外部引擎（Ragas/DeepEval/Inspect/EvalScope）的版本化适配。

**结论。** 不建议把 MLflow 当核心领域库。若公司已有 MLflow，可作为**结果导出与实验追踪后端**；否则第一阶段自建轻量 Experiment/Compare 足以覆盖 MVP。

### 5.2 路线 B：基于 EvalScope 二次开发

**适合条件。** 核心工作是模型能力 Benchmark、公开榜单、推理性能和多模态评测；企业内部数据集治理和 Agent 环境只是辅助。

**优势。**

- Benchmark 覆盖广，模型 API/本地模型/性能压测开箱即用。
- Adapter、Registry、缓存和报告已有可复用基础。
- Agent 和 Sandbox 能力持续增强。

**必须补齐。**

- 统一企业数据账本和不可变版本。
- 实验、Trial、Judge、Score 和重评分账本。
- 多租户、权限、审计、配额和企业安全。
- 通用 Target 协议与外部 Agent 接入。
- RAG 控制变量实验和业务规则引擎。

**结论。** EvalScope 更适合作为**公开 Benchmark 执行引擎**。直接 fork 后仍会演化成一个新平台，且承担上游兼容负担，不满足最小实现原则。

### 5.3 路线 C：自研评测中台 + 集成开源引擎

**核心。** EvalHub 自研领域模型、任务编排、版本冻结、数据与评分账本；Ragas/DeepEval 作为指标适配器，EvalScope/Inspect/Promptfoo/tau2 作为可选执行引擎或 Benchmark 来源。

**优势。**

- 核心协议可控，RAG 与 Agent 共享同一套 Runner、Trial、Result、Score 和 Experiment。
- 外部引擎可以替换、并行版本化或降级，不被单一许可证、UI 或包结构锁定。
- 企业治理和私有化边界清晰，便于审计和最小权限。
- 可以先把 MVP 做小，再按真实需求接入外部能力。

**代价。**

- 需要自建执行账本和适配层。
- 团队必须维护统一协议兼容测试。
- 初期不能获得成熟平台的完整 UI。

**推荐。** 采用路线 C。它不是“从零重写指标”，而是把平台最难替换的领域能力掌握在自己手里，把研究型指标和公开 Benchmark 交给专业引擎。

## 6. 建议的技术集成形态

```text
EvalHub Core
  ├─ Dataset/Benchmark/Target/Experiment/Run/Trial 领域账本
  ├─ Runner + Lease + Retry + Checkpoint + Cost Guard
  ├─ RAG/Agent 统一执行协议
  └─ Plugin Registry
       ├─ Ragas Evaluator Adapter
       ├─ DeepEval Evaluator Adapter
       ├─ Inspect Engine Adapter
       ├─ EvalScope Benchmark Adapter
       ├─ Promptfoo Engine Adapter
       └─ tau2 Environment/Benchmark Adapter

Observability/Export
  ├─ OpenTelemetry Collector
  ├─ optional Langfuse exporter
  └─ optional MLflow exporter
```

集成优先使用独立 Python package 或 Worker 子进程，不在核心进程里直接依赖所有引擎。每个集成包必须声明：

- 上游包/仓库版本、wheel/source digest 和许可证。
- 支持的 `EvaluatorSpec`/`TargetSpec` 字段。
- 所需数据字段和适用评测类型。
- 错误映射：执行错误、Judge 错误、解析错误、不适用。
- 兼容性测试和最小样例。

## 7. 风险与待确认事项

1. **许可证。** Langfuse 企业目录、MLflow 生态组件、外部 Benchmark 数据集许可证需逐项审查；正式清单应进入 SBOM 与法务审批。
2. **上游漂移。** 指标 Prompt 和 API 可能变化，必须锁包版本并保存 Prompt/参数快照。
3. **版本不可比。** 不同 Ragas/DeepEval 版本的同名指标未必可比；报告中必须显示 evaluator version，禁止仅按名称对比。
4. **Judge 可信度。** 所有 LLM Judge 需做人工校准、重复试验和可解释性记录；高风险业务规则必须由确定性检查判定。
5. **Agent 环境。** 公司真实 Agent 的 Tool 协议、状态存储和 Mock 方式尚未明确，MVP 需先以可替换 `AgentEnvironment` 接口验证。
6. **现有平台。** 公司是否已有 MLflow/Langfuse/数据平台尚未确认；如果已有，优先做 exporter 而非新建重复能力。
7. **公开 Benchmark 数据许可。** 公开榜单的数据、评测脚本和模型输出使用条件必须单独核查，不能只依据代码仓库许可证。

## 8. 官方来源索引

### EvalScope

- 仓库与提交：<https://github.com/modelscope/evalscope/tree/7214e2713595caed0a7b2461da24c3ecce29e781>
- Benchmark 扩展：<https://github.com/modelscope/evalscope/blob/7214e2713595caed0a7b2461da24c3ecce29e781/docs/en/advanced_guides/add_benchmark.md>
- Evaluator：<https://github.com/modelscope/evalscope/blob/7214e2713595caed0a7b2461da24c3ecce29e781/evalscope/evaluator/evaluator.py>
- Judge 契约：<https://github.com/modelscope/evalscope/blob/7214e2713595caed0a7b2461da24c3ecce29e781/evalscope/api/judge/contracts.py>
- 许可证：<https://github.com/modelscope/evalscope/blob/7214e2713595caed0a7b2461da24c3ecce29e781/LICENSE>

### Ragas

- 当前仓库与提交：<https://github.com/vibrantlabsai/ragas/tree/8c63f10d500c44efbf24fdb9e2920de2104c321c>
- Evaluation：<https://github.com/vibrantlabsai/ragas/blob/8c63f10d500c44efbf24fdb9e2920de2104c321c/src/ragas/evaluation.py>
- Metric 基类：<https://github.com/vibrantlabsai/ragas/blob/8c63f10d500c44efbf24fdb9e2920de2104c321c/src/ragas/metrics/base.py>
- 许可证：<https://github.com/vibrantlabsai/ragas/blob/8c63f10d500c44efbf24fdb9e2920de2104c321c/LICENSE>

### DeepEval

- 仓库与提交：<https://github.com/confident-ai/deepeval/tree/895258baaa72f63be9d1970814499b84b157e29d>
- Evaluate：<https://github.com/confident-ai/deepeval/blob/895258baaa72f63be9d1970814499b84b157e29d/deepeval/evaluate/evaluate.py>
- Metric 基类：<https://github.com/confident-ai/deepeval/blob/895258baaa72f63be9d1970814499b84b157e29d/deepeval/metrics/base_metric.py>
- 官方文档：<https://deepeval.com/docs/getting-started>
- 许可证：<https://github.com/confident-ai/deepeval/blob/895258baaa72f63be9d1970814499b84b157e29d/LICENSE.md>

### Langfuse

- 仓库与提交：<https://github.com/langfuse/langfuse/tree/9f2edfd1acd9fbf2ab09b581409d5cf311fb6869>
- 数据集 API：<https://github.com/langfuse/langfuse/blob/9f2edfd1acd9fbf2ab09b581409d5cf311fb6869/fern/apis/server/definition/datasets.yml>
- Evaluator API：<https://github.com/langfuse/langfuse/blob/9f2edfd1acd9fbf2ab09b581409d5cf311fb6869/web/src/features/public-api/types/evaluation/publicEvalsContract.ts>
- 自托管文档：<https://langfuse.com/self-hosting>
- 根许可证：<https://github.com/langfuse/langfuse/blob/9f2edfd1acd9fbf2ab09b581409d5cf311fb6869/LICENSE>
- 企业许可证：<https://github.com/langfuse/langfuse/blob/9f2edfd1acd9fbf2ab09b581409d5cf311fb6869/ee/LICENSE>

### MLflow

- 仓库与提交：<https://github.com/mlflow/mlflow/tree/105f641974520d83853af4be1b20babd0c3629bc>
- Evaluation 文档：<https://mlflow.org/docs/latest/genai/eval-monitor/>
- Dataset 文档：<https://mlflow.org/docs/latest/genai/datasets/>
- Legacy Evaluation 源码：<https://github.com/mlflow/mlflow/blob/105f641974520d83853af4be1b20babd0c3629bc/mlflow/evaluation/evaluation.py>
- 许可证：<https://github.com/mlflow/mlflow/blob/105f641974520d83853af4be1b20babd0c3629bc/LICENSE.txt>

### Inspect AI

- 仓库与提交：<https://github.com/UKGovernmentBEIS/inspect_ai/tree/3a532726956c68ad3099dffba0722092b87a6bca>
- Tasks：<https://inspect.aisi.org.uk/tasks.html>
- Sandboxing：<https://inspect.aisi.org.uk/sandboxing.html>
- Parallelism：<https://inspect.aisi.org.uk/parallelism.html>
- Task 源码：<https://github.com/UKGovernmentBEIS/inspect_ai/blob/3a532726956c68ad3099dffba0722092b87a6bca/src/inspect_ai/_eval/task/task.py>
- 许可证：<https://github.com/UKGovernmentBEIS/inspect_ai/blob/3a532726956c68ad3099dffba0722092b87a6bca/LICENSE>

### Promptfoo

- 仓库与提交：<https://github.com/promptfoo/promptfoo/tree/be4c375edf8231373fc41b665953ba166337325a>
- 官方文档：<https://www.promptfoo.dev/docs/getting-started/>
- Evaluator Runtime：<https://github.com/promptfoo/promptfoo/blob/be4c375edf8231373fc41b665953ba166337325a/docs/architecture/evaluator-runtime.md>
- 调度架构：<https://github.com/promptfoo/promptfoo/blob/be4c375edf8231373fc41b665953ba166337325a/docs/scheduler-architecture.md>
- 许可证：<https://github.com/promptfoo/promptfoo/blob/be4c375edf8231373fc41b665953ba166337325a/LICENSE>

### tau2-bench

- 仓库与提交：<https://github.com/sierra-research/tau2-bench/tree/d92229001ad574251e4696545abcae1e74c3edaf>
- 任务与评分说明：<https://github.com/sierra-research/tau2-bench/blob/d92229001ad574251e4696545abcae1e74c3edaf/docs/evaluation.md>
- Runner 说明：<https://github.com/sierra-research/tau2-bench/blob/d92229001ad574251e4696545abcae1e74c3edaf/docs/running_simulations.md>
- Evaluator 源码：<https://github.com/sierra-research/tau2-bench/blob/d92229001ad574251e4696545abcae1e74c3edaf/src/tau2/evaluator/evaluator.py>
- 许可证：<https://github.com/sierra-research/tau2-bench/blob/d92229001ad574251e4696545abcae1e74c3edaf/LICENSE>
