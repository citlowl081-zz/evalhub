# 03 系统架构设计

> 状态：第一阶段方案稿  
> 架构风格：模块化单体控制面 + 独立评测 Worker + 插件化 Adapter/Evaluator  
> 部署目标：Docker Compose 单机私有化起步，保留 Kubernetes 与远程沙箱扩展点

## 1. 架构原则

1. **一个执行引擎服务三类评测。** RAG、Agent、通用 LLM 只在 Adapter/Evaluator/Collector 层分化，Runner、Trial、结果、评分和实验管理共用。
2. **执行与评分分离。** `ExecutionResult` 一旦提交不可修改；`EvaluationResult/Score` 可基于同一执行记录重新产生。
3. **版本不可变。** Dataset、Benchmark、Target、Evaluator、Judge、Environment 和 Run 配置均以不可变版本参与 Run。
4. **外部引擎可替换。** Ragas/DeepEval/EvalScope/Inspect/Promptfoo/tau2 通过适配器接入，不进入核心领域模型。
5. **默认隔离。** Agent 的 Tool 与环境在明确权限边界中运行，生产环境写操作默认禁止。
6. **状态显式化。** 成功、失败、不适用、执行错误、评测错误和裁判错误分别建模。
7. **先模块化单体。** MVP 不拆微服务；API、领域逻辑、任务分发和存储可在同一部署单元内模块化，Worker 独立扩缩。
8. **可观测但不以观测代评测。** OTel Trace 用于证据，Score 必须绑定 Evaluator 版本和规则。

## 2. 系统上下文

```mermaid
flowchart LR
    Dev[应用开发者] --> UI[Web UI / CLI / API]
    EvalEng[评测工程师] --> UI
    PM[产品与业务专家] --> UI
    Auditor[安全与审计] --> UI

    UI --> API[EvalHub API]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis)]
    API --> Obj[(MinIO / S3 / Local Artifact Store)]
    Redis --> Workers[Evaluation Workers]
    Workers --> DB
    Workers --> Obj
    Workers --> Targets[Internal RAG / Agent / LLM Services]
    Workers --> Models[Internal OpenAI-compatible Models]
    Workers --> Engines[Ragas / DeepEval / Inspect / EvalScope / Promptfoo]
    Workers --> Envs[Sandbox / Mock Tool / Test Database]
    Workers --> OTel[OpenTelemetry Collector]
    OTel --> Observability[Trace Backend]
    API --> Exporter[Optional MLflow / Langfuse Exporter]
    Workers --> Exporter
```

## 3. 逻辑分层

```text
┌────────────────────────────────────────────────────────────┐
│ Interface Layer                                            │
│ FastAPI routes, CLI, future React UI, webhook, OpenAPI     │
├────────────────────────────────────────────────────────────┤
│ Application Layer                                          │
│ Use cases: publish dataset, create run, cancel, rescore,   │
│ compare experiments, promote golden case                   │
├────────────────────────────────────────────────────────────┤
│ Domain Layer                                               │
│ Dataset/Version, Benchmark, Target, Experiment, Run, Trial,│
│ ExecutionResult, EvaluationResult, Score, Trace, Environment│
├────────────────────────────────────────────────────────────┤
│ Execution Layer (Control Plane)                            │
│ Run planner, scheduler, lease manager, cost guard, retry,   │
│ cancellation, checkpoint, event publisher                  │
├────────────────────────────────────────────────────────────┤
│ Worker Runtime                                             │
│ Runner -> TargetAdapter -> Collector -> Evaluator ->       │
│ Aggregator; environment lifecycle; Trace normalization     │
├────────────────────────────────────────────────────────────┤
│ Infrastructure                                             │
│ PostgreSQL, Redis, Celery, object store, secrets, OTel      │
└────────────────────────────────────────────────────────────┘
```

模块化单体的约束：

- `domain` 不导入 FastAPI、SQLAlchemy、Celery、Redis 或任何外部评测引擎。
- `application` 只依赖领域接口和事务边界。
- `infrastructure` 实现数据库、队列、对象存储、密钥和外部引擎。
- API 和 Worker 通过相同的应用服务创建/更新领域状态，不直接写彼此的表。

## 4. 部署架构

### 4.1 MVP Docker Compose

```mermaid
flowchart TB
    LB[Reverse Proxy] --> API[api]
    API --> PG[(postgres)]
    API --> RD[(redis)]
    API --> MO[(minio/local volume)]
    W1[worker-default] --> PG
    W1 --> RD
    W1 --> MO
    W1 --> RAG[rag-demo]
    W1 --> AGENT[agent-demo]
    W1 --> MODEL[openai-compatible-model]
    W1 --> SBX[docker sandbox service]
    OTEL[otel-collector optional] --> W1
```

MVP 服务：

- `api`：FastAPI、认证、管理面、静态资源。
- `worker-default`：通用执行与评分任务。
- `worker-agent`：需要 Docker/Mock Tool/隔离环境的 Agent 任务，可单独限制资源。
- `postgres`：元数据、版本、运行账本、评分。
- `redis`：Celery broker/result backend、锁和短期事件流。
- `minio`：输入附件、Trace 大对象、日志、模型原始响应。
- `otel-collector`：可选，用于开发期 Trace 导出。

不允许 Worker 直接把执行中间态只放 Redis。Redis 是传输和短期协调，不是事实源。

### 4.2 后续 Kubernetes 扩展

- API Deployment。
- 按队列拆分的 Worker Deployment。
- Postgres/Redis/对象存储托管。
- Agent Sandbox 可由独立命名空间和受限 RuntimeClass 承载。
- 每个大型 Run 可做 Worker 分片，但 Trial 仍由唯一租约拥有。

## 5. 核心模块

| 模块 | 职责 | 不负责 |
|---|---|---|
| `dataset` | 导入、校验、样本版本、黄金样本回流 | 执行指标 |
| `benchmark` | 用例集合、切片、任务协议、阈值 | 调度 Trial |
| `target` | 被测系统注册、版本、连接与 Adapter | 解释结果 |
| `environment` | Agent 环境镜像、初始状态、重置和断言 | 保存评分 |
| `evaluator` | 评分接口、所需字段、输出协议、版本 | 生成 Target 回答 |
| `judge` | 模型裁判配置、调用、结构化输出与校准 | 业务终态断言 |
| `execution` | Run/Trial/Attempt、调度、租约、取消、重试 | 指标算法 |
| `collector` | 原始输出、Tool、Trace、成本、延迟采集 | 判断质量 |
| `aggregator` | 指标聚合、切片、置信区间、缺失处理 | 执行样本 |
| `registry` | Target/Evaluator/Collector/Aggregator/Engine 插件发现 | 业务权限 |
| `experiment` | 对比、失败归因、回归门禁 | 运行原始任务 |
| `artifact` | 内容寻址、脱敏、保留策略 | 业务版本 |
| `audit` | 关键动作不可抵赖记录 | 业务数据读取 |

## 6. 领域依赖方向

```mermaid
flowchart LR
    API[Interface/API] --> APP[Application Services]
    APP --> DOM[Domain]
    APP --> PORTS[Ports / Protocols]
    INFRA[Infrastructure Adapters] --> PORTS
    INFRA --> DOM
    WORKER[Worker Runtime] --> APP
    WORKER --> PORTS
    ENGINES[External Eval Engines] --> PORTS
```

关键接口：

```python
class DatasetRepository(Protocol): ...
class RunRepository(Protocol): ...
class ArtifactStore(Protocol): ...
class SecretResolver(Protocol): ...
class Clock(Protocol): ...
class EventPublisher(Protocol): ...
class TargetAdapter(Protocol): ...
class Evaluator(Protocol): ...
class Collector(Protocol): ...
class Aggregator(Protocol): ...
class PluginRegistry(Protocol): ...
```

领域层只依赖 `Protocol` 或抽象基类，不依赖具体实现。

## 7. 统一执行架构

```mermaid
sequenceDiagram
    participant U as User/API
    participant App as RunApplication
    participant DB as PostgreSQL
    participant Q as Redis/Celery
    participant W as Worker
    participant T as TargetAdapter
    participant C as Collector
    participant E as Evaluator
    participant A as Aggregator

    U->>App: CreateRun(BenchmarkVersion, TargetVersion, Evaluators, Config)
    App->>DB: Freeze manifest and create Run/Trials
    App->>Q: Enqueue trial IDs
    Q->>W: Trial message
    W->>DB: Acquire lease; create Attempt
    W->>T: execute(TestCase, Environment, Config)
    T-->>C: raw output/events/tool calls
    C->>DB: ExecutionResult + artifacts/Trace
    W->>E: evaluate(TestCase, ExecutionResult, Trace)
    E->>DB: EvaluationResult + Scores
    W->>A: aggregate(scores, status, slices)
    A->>DB: Run metrics snapshot
    W->>Q: acknowledge
```

### 7.1 Run Planner

Run Planner 将 `BenchmarkVersion x TargetVersion x TrialPolicy x EvaluatorVersionSet` 展开为 Trial。展开后即固定 Trial 的 `case_key`、重复序号和随机种子；Worker 不重新计算本批次成员，避免数据漂移。

### 7.2 Worker 执行阶段

1. 获取 Trial 行级锁或租约。
2. 校验 Run 快照和 Adapter 兼容性。
3. 创建 Attempt 和环境实例。
4. 执行 Target，持续写结构化事件到事件缓冲。
5. 提交 `ExecutionResult` 和对象附件。
6. 运行一个或多个 Evaluator，逐项写 `Score`。
7. 计算 Trial 汇总，更新 Run 进度。
8. 释放环境、提交最终状态并 ACK 队列。

任何阶段失败都要保留已产生的事件、成本、日志和错误码；不得因为评分失败而丢弃原始执行。

Trial 计划与 Outbox 记录在同一数据库事务中提交。Dispatcher 投递 Redis/Celery 失败时，Outbox 保持 `READY`，由补偿扫描器重试。队列按至少一次语义投递，Worker 通过原子认领和 fencing token 保证重复消息不会形成两个有效 Attempt；不使用“Exactly Once”描述外部 Target 调用。

## 8. 核心抽象与边界

### 8.1 Dataset / DatasetVersion / TestCase

- `Dataset`：逻辑数据集合。
- `DatasetVersion`：不可变内容、Schema、哈希、来源和发布状态。
- `TestCase`：统一输入/期望/上下文/工具/环境/业务断言。

Dataset 不包含“某次运行的实际输出”；实际输出只在 ExecutionResult。

### 8.2 Benchmark / BenchmarkVersion

BenchmarkVersion 是评测计划的一部分，绑定：

- 用例选择规则或固定成员列表。
- 数据类型和切片。
- 默认 Evaluator 集合、阈值和聚合。
- Target/Environment 能力要求。
- 公开任务来源和映射参数。

### 8.3 Target / TargetVersion / TargetAdapter

TargetVersion 冻结被测系统的可识别版本，TargetAdapter 定义调用协议。Adapter 只接收 `TargetInput`、TargetVersion 和运行时依赖，不能接收完整 TestCase，也不能读取 `EvaluationContext`。标准答案、标准证据、Rubric、预期终态等字段不得进入 HTTP payload、Prompt、Tool 定义、Trace 属性或环境初始化。

Generation-only 等控制变量实验如需注入标准上下文，必须由 TargetVersion 显式声明 `allow_gold_context_injection=true`，并由 Runner 记录 `control_mode=GOLD`；默认协议不注入。

### 8.4 Evaluator / JudgeProvider

Evaluator 所需字段是显式契约。JudgeProvider 只负责模型调用和结构化输出，不负责业务规则加权。业务规则优先使用确定性 Evaluator。

### 8.5 Collector / Aggregator

- Collector 捕获 Output、ToolCall、Retrieval、Trace、Usage、Latency 和 Error。
- Aggregator 只做已声明指标的聚合和切片，不创建“好看但不可追溯”的总分。

### 8.6 Plugin Registry

注册项包含：

- 类型与唯一标识。
- 实现版本、包版本和镜像 digest。
- 输入字段要求。
- 输出 Schema。
- 兼容平台协议版本。
- 许可证和依赖清单。

注册表不执行任意上传代码。MVP 插件在受控镜像中随包发布，后续再增加签名和隔离加载。

### 8.7 可序列化 DTO 与运行时对象

Pydantic DTO 必须可跨进程序列化，不得包含 HTTP Client、EnvironmentHandle、ArtifactWriter、数据库 Session 或锁。运行时依赖通过独立的 `TargetRuntime`、`EvaluationRuntime` dataclass/Protocol 注入。CLI Demo 的同一对象边界也必须遵守，避免在协议层形成不可持久化对象。

## 9. RAG 统一执行设计

RAG 被拆成三个可独立运行的阶段：

```text
retrieve(query, config) -> RetrievalExecution
generate(query, retrieval_context, config) -> GenerationExecution
evaluate(...) -> Scores
```

评测模式：

| 模式 | 输入 | 固定变量 | 目的 |
|---|---|---|---|
| Retrieval-only | Query + 知识库版本 + Top-K | 不调用生成模型 | 判断检索排序 |
| Generation-only | Query + 标准上下文 + 生成配置 | 替换实际上下文 | 隔离生成质量 |
| End-to-end | Query + 完整 RAG Target | 保持生产链路 | 判断整体可用性 |
| Context controlled | 实际上下文 vs 标准上下文 | 同一生成模型、Prompt、参数 | 分离检索与生成损失 |

实际检索上下文、标准上下文、排序和引用均写入 ExecutionResult，不依赖事后从日志字符串解析。

## 10. Agent 统一执行设计

Agent Target 的协议比普通 LLM 多三个边界：

1. **环境生命周期**：`create -> initialize -> reset -> execute -> snapshot -> assert -> destroy`。
2. **Tool 事件**：每次 tool name、arguments、result、status、latency、side effect 均可结构化记录。
3. **终止条件**：Agent 主动结束、用户模拟器结束、超步数、超时、策略拒绝或异常。

Agent Adapter 返回的环境快照只作为观察输入，不得作为可信终态。Runner 在 Target 返回后必须直接调用受控 Environment 的 `snapshot()` 覆盖 Adapter 提供的状态，再交给 Evaluator。

评测不要求固定轨迹。默认以：

- 业务终态断言。
- 必需信息/动作约束。
- 合规规则。
- Tool 参数 Schema 和允许集。
- 环境状态 hash 或快照。

共同决定任务完成。参考轨迹只作为诊断或明确要求 `exact_path_required=true` 的少数任务指标。

## 11. 版本冻结与可复现

创建 Run 时生成 `spec_manifest`：

```json
{
  "manifest_version": "1.0",
  "dataset_version_id": "...",
  "benchmark_version_id": "...",
  "target_version_id": "...",
  "environment_version_id": "...",
  "adapter": {"name": "rag-http", "version": "1.2.0", "digest": "sha256:..."},
  "evaluators": [
    {"id": "...", "version": 3, "engine": "ragas", "engine_version": "x.y.z", "config_hash": "sha256:..."}
  ],
  "judges": [
    {"id": "...", "version": 2, "model": "internal-judge-v1", "prompt_hash": "sha256:...", "params_hash": "sha256:..."}
  ],
  "run_config": {
    "concurrency": 8,
    "timeout_seconds": 120,
    "retry_policy": "default",
    "seed": 42
  }
}
```

`spec_hash = sha256(canonical_json(spec_manifest))`。Run 详情页必须显示 `spec_hash`、各资产版本和差异摘要。

冻结不保证外部世界完全可重放。例如第三方 API 模型更新或知识库内容变化时，系统至少保留原始响应和 Trace，并允许独立重评分；不能宣称“结果可复现”而不说明外部依赖。

## 12. 外部引擎集成

### 12.1 集成模式

| 模式 | 适用 | 优点 | 风险 |
|---|---|---|---|
| Python package Adapter | Ragas、DeepEval | 调用简单、结构清晰 | 版本冲突、依赖膨胀 |
| Sidecar Worker | Promptfoo、EvalScope | 独立环境、语言隔离 | 协议和镜像维护 |
| External task engine | Inspect、tau2 | 保留原生任务包 | 结果映射复杂 |
| Data/metadata export | MLflow、Langfuse | 不接管执行 | 只能观测，不可代替主账本 |

MVP 建议：

- Ragas、DeepEval：独立 `evalhub-evaluators` package 或 Worker extra，不装入 API 进程。
- EvalScope/Inspect/Promptfoo/tau2：独立 Worker 镜像，通过 job spec 和 result JSON 协议通信。
- Langfuse/MLflow：只做导出，核心功能不依赖其在线可用性。

### 12.2 兼容契约

每个 Engine Adapter 至少实现：

```python
class EngineAdapter(Protocol):
    def capabilities(self) -> EngineCapabilities: ...
    def validate(self, spec: EngineJobSpec) -> list[ValidationIssue]: ...
    async def run(self, job: EngineJobSpec, ctx: ExecutionContext) -> EngineJobResult: ...
```

`EngineJobResult` 必须包含标准结果、状态、Usage、Trace 引用、Engine 原生日志和版本信息。

## 13. 数据流与事实源

| 数据 | 事实源 | 副本 |
|---|---|---|
| 资产版本和 Run/Trial | PostgreSQL | 缓存/搜索引擎 |
| 大体积响应和附件 | 对象存储，PostgreSQL 保存引用/哈希 | 前端CDN/分析库 |
| 调度消息 | PostgreSQL 状态为真，Redis 为传输 | 队列监控 |
| Trace | EvalHub 标准 Trace + 对象引用 | Langfuse/MLflow/OTel 后端 |
| Score | PostgreSQL | 分析仓库 |
| 用户审计 | PostgreSQL 追加表 | SIEM |

## 14. 错误与降级

| 故障 | 行为 |
|---|---|
| Target 超时 | Attempt 标记执行错误；按策略重试 |
| Evaluator 超时 | EvaluationResult 评测错误；原始执行保留 |
| Judge 返回非法 JSON | JudgeError；不写 0 分；可按策略重试 |
| Redis 不可用 | 暂停新任务分发；已持租约 Worker 完成当前任务或安全停止 |
| 对象存储不可用 | 不提交不可恢复的 ExecutionResult；保留本地临时文件并重试上传 |
| 外部分析平台不可用 | 评测照常运行；导出任务重试 |
| 版本不兼容 | Run 创建失败或明确阻止，不使用“猜测映射” |

## 15. 测试架构

- 领域单元测试：状态机、版本发布、冻结、权限、指标聚合。
- Adapter 契约测试：同一 TestCase 在 RAG/Agent 适配器上产生统一事件。
- Engine 兼容测试：固定输入、预期 Schema、错误映射和版本标记。
- 集成测试：Postgres/Redis/Worker/对象存储的真实容器。
- 故障注入：Worker 崩溃、租约过期、重复消息、取消、Judge 超时。
- Demo E2E：真实检索 RAG 与 Mock Tool Agent 必须使用同一 Run/Trial/Score 表。
- 安全测试：Prompt Injection、PII、路径穿越、网络逃逸、Tool 越权。

## 16. 架构决策摘要

| 决策 | 选择 | 原因 |
|---|---|---|
| 核心路线 | 自研编排 + 开放引擎集成 | 企业领域模型无法由单一开源项目完整覆盖 |
| 部署 | 模块化单体 + Worker | MVP 简单，保留独立扩缩 |
| RAG/Agent | 同一 Runner，不同 Adapter/Evaluator | 避免两套调度和结果模型 |
| 持久化 | PostgreSQL + 对象存储 | 强事务、版本与审计；大对象不塞数据库 |
| 异步 | Celery + Redis | 技术成熟、团队门槛低、满足 MVP |
| Trace | OTel 生成，标准表保存索引 | 避免绑定单一 Trace 后端 |
| 外部平台 | MLflow/Langfuse 可选导出 | 避免核心账本受外部平台版本影响 |
| 评分 | 执行与评分分账 | 支持独立重评分和审计 |
