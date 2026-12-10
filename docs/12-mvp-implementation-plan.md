# 12 MVP 实施计划

> 状态：Phase 1A 已完成，Phase 1B 后端闭环已完成  
> 当前停止点：Phase 1B 验收结束，不进入正式前端和高级 Benchmark  
> 核心约束：统一引擎先行，基础设施通过协议接入，不复制评测逻辑

## 0. 当前实施状态

Phase 1A 完成统一 Runner、RAG/Agent Demo 和确定性指标。Phase 1B 已在此基础上完成：

- PostgreSQL 27 张业务/基础设施表及 Alembic 迁移。
- 原子 Claim、Attempt、Lease、Heartbeat 和 FencingToken。
- ExecutionResult 与 EvaluationBatch/Score 分账。
- Transactional Outbox、Dispatcher、Celery Worker、Recovery。
- FastAPI 项目隔离 API、幂等、分页、统一错误和凭证 SecretRef。
- Docker Compose 全栈和非 root 运行。
- 真实 PostgreSQL/Redis/Celery 故障注入及 RAG/Agent E2E。

第 1 节保留 Phase 1A 的 Engine First 范围作为历史基线；Phase 1B 已完成项见 docs/13 和 docs/15。

## 1. 收敛后的 MVP 范围

### 本期必须完成

- DatasetVersion、BenchmarkVersion、TargetVersion 和 TestCase 内存/文件协议。
- RAG、Agent、LLM 三类 TestCase，Agentic RAG 作为 Agent + Retrieval 能力组合。
- TargetInput、EvaluationContext、EnvironmentInitialization 数据隔离。
- 统一 Runner、Trial、Attempt、ExecutionResult、EvaluationBatch、EvaluationResult、Score。
- 原子认领抽象、Attempt 编号、Lease/Fencing Token、超时、取消、独立 Evaluator 重试。
- 确定性 RAG、Agent 和通用指标。
- OpenAI-compatible JudgeProvider 协议与严格结构化输出错误映射。
- ConfigurableHTTPAdapter、PythonFunctionAdapter、OfflineResultAdapter。
- Mock Environment、Tool 调用记录、终态快照和确定性断言。
- CLI：RAG、Agent、查看、对比、重新评分。
- 文件/内存 Repository；不实现 PostgreSQL。
- RAG 与 Agent 两个可运行 Demo。

### 本期明确不实现

- FastAPI 业务 API。
- PostgreSQL/Alembic。
- Redis/Celery Worker。
- React/Ant Design/ECharts。
- 完整 SSO、多租户治理和人工标注审批。
- 生产 Agent 写接口或任意上传代码执行。
- Ragas/DeepEval 作为核心依赖。
- MLflow/Langfuse 集成与全量公开 Benchmark。

## 2. 模块依赖

```text
domain
  ↑
protocols
  ↑
adapters/evaluators/judges/collectors/aggregators/environments/repositories
  ↑
runner/application
  ↑
cli/demos
```

`domain` 不依赖任何上层模块。第三方库只能出现在可选插件或独立验证脚本中。

## 3. 开发顺序

### Task 1：项目基座

交付：`pyproject.toml`、锁文件、Python package、Pytest、Ruff、README、`.gitignore`、`.env.example`。

验收：

- `uv sync` 成功。
- `uv run pytest` 可运行。
- `uv run ruff check .` 可运行。
- 核心包导入不加载第三方评测库。

### Task 2：领域协议与序列化

交付：

- `TestCase`、`TargetInput`、`EvaluationContext`、`EnvironmentInitialization`。
- `DatasetVersion`、`BenchmarkVersion`、`TargetVersion`、`RunSpec`。
- `EvaluationRun`、`Trial`、`Attempt`、`ExecutionResult`、`EvaluationBatch`、`EvaluationResult`、`Score`。
- `Trace`、`Span`、`ToolCallRecord`、`EnvironmentSnapshot`、`ErrorInfo`。

验收：

- JSON round-trip。
- RAG/Agent/LLM Schema 校验。
- TargetInput 不包含与黄金答案相关字段。
- 运行时可访问 Pydantic 私有属性或额外属性受到禁止。

### Task 3：插件接口

交付：

- TargetAdapter、Evaluator、JudgeProvider、Collector、Aggregator、Environment、PluginRegistry、Repository 协议。
- 契约测试。

验收：

- 可受控注册，不执行任意上传代码。
- 运行时对象不进入可序列化 DTO。

### Task 4：统一 Runner

交付：

- 批量计划 Trial。
- 原子认领和 Attempt 分配。
- Lease Token/Fencing Token。
- 超时、取消、Target 重试、Evaluator 独立重试。
- ExecutionResult 提交后只评分不重跑 Target。
- 重复队列消息幂等。
- InMemory/File Repository。

验收：

- RAG/Agent 共用 Runner。
- 过期 Worker 提交被拒绝。
- 评分异常不影响其他 Evaluator。
- 已持久化 ExecutionResult 不因评分失败被删除。

### Task 5：确定性指标

交付：

RAG：Recall@K、Precision@K、MRR、NDCG@K。

Agent：Task Completion、Environment State、Tool Selection、Argument Correctness、Critical Compliance。

通用：Exact Match、JSON Schema、Latency、Token Usage、Tool Call Count、Execution Success。

验收：

- 空检索与未采集检索区分。
- 指标不适用与真实零分区分。
- Agent 文字成功但终态失败时 Task Completion 失败。
- 不同合法路径可通过。

### Task 6：JudgeProvider

交付：

- OpenAI-compatible HTTP 调用。
- SecretResolver。
- 固定 Prompt、temperature、max tokens、timeout。
- JSON/Schema 校验。
- TIMEOUT、REFUSED、INVALID_JSON、SCHEMA_ERROR 映射。
- Rubric 和 Faithfulness Evaluator。

验收：

- 非法 JSON 产生 JUDGE_ERROR，不是 0。
- 未配置真实模型时只运行测试替身，标记 deterministic。

### Task 7：两个 Demo

交付：

- RAG：本地文档、确定性 BM25 风格检索、Retrieval-only 指标、可选生成接口。
- Agent：订单售后 Mock 环境、5 个 Mock Tools、6 类验证任务。

验收：

- 两个 Demo 共享同一 Runner、Registry 和结果协议。
- Agent 每个 Trial 使用独立环境。
- 无真实模型时报告明确标记确定性测试。

### Task 8：CLI 与文档

交付：

- `run-rag`、`run-agent`、`show-run`、`compare`、`rescore`。
- README 实际命令。
- `docs/11-architecture-review.md`。
- `docs/13-implementation-progress.md`。

验收：

- README 中每条命令实际可执行。
- 文档记录真实版本、命令、测试数量和未验证能力。

## 4. 验收测试矩阵

| 类别 | 测试 |
|---|---|
| 单元 | 公式、状态转换、错误分类、可比性、序列化 |
| 契约 | Adapter 隔离、Evaluator/Judge/Environment/Repository |
| 集成 | 同 Runner 跑 RAG/Agent、重评分、租约、取消、环境隔离 |
| 可选真实模型 | 仅在配置模型服务时执行，不与确定性测试混报 |

## 5. 后续阶段

1. Phase 1B：PostgreSQL/Alembic、FastAPI、Redis/Celery，实现同一 Repository/Claim 协议的持久化版本。
2. Phase 1C：React 评测工作台、Run/Trial/Score 可视化。
3. Phase 2A：Ragas/DeepEval 可选插件和兼容矩阵。
4. Phase 2B：向量/混合检索、Reranker 和生成模型评测。
5. Phase 3：真实 LLM Agent、Mock Tool 扩展、审批/人工标注。
6. Phase 4：公开 Benchmark、MLflow/Langfuse exporter、生产隔离和可观测性。
