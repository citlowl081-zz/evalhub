# 06 统一评测引擎详细设计

> 状态：第一阶段方案稿  
> 目标：用一个可插件化的 Evaluation Harness 执行 RAG、Agent 和通用 LLM 评测  
> 核心约束：Runner、Adapter、Evaluator、Collector、Aggregator、Plugin Registry 相互解耦

## 1. 引擎总览

统一引擎将一次 Run 表达为：

```text
Run
  └─ Trial(case_key, trial_index)
       ├─ Attempt 1
       │    ├─ ExecutionResult
       │    │    ├─ Trace/Span
       │    │    ├─ ToolCall[]
       │    │    └─ Artifact[]
       │    └─ EvaluationResult[]
       │         └─ Score[]
       └─ Attempt 2 (仅失败重试)
```

三个重要不变量：

1. 一个 Trial 只有一个当前有效 Attempt；旧 Attempt 保留，但不得重复计入最终指标。
2. Target 的执行和 Evaluator 的评分是两个独立事务阶段。评分失败不删除执行结果。
3. 任何 Score 必须能定位到 `ExecutionResult + EvaluatorVersion + JudgeConfigVersion + Attempt`。

## 2. 执行状态机

```text
CREATE_RUN
  -> PLAN_TRIALS
  -> ENQUEUE_TRIAL
  -> ACQUIRE_LEASE
  -> PREPARE_ENVIRONMENT
  -> EXECUTE_TARGET
  -> COMMIT_EXECUTION_RESULT
  -> COLLECT_ARTIFACTS
  -> RUN_EVALUATORS
  -> COMMIT_EVALUATION_RESULTS
  -> TRANSITION_TRIAL
  -> RELEASE_LEASE
  -> AGGREGATE_RUN
  -> COMPLETE_RUN
```

失败分支：

```text
PREPARE_ENVIRONMENT -> ENVIRONMENT_ERROR
EXECUTE_TARGET -> TARGET_FAILED | PLATFORM_FAILED | TIMED_OUT | CANCELLED
COLLECT_ARTIFACTS -> INFRA_ERROR (可重试，不生成正式评分)
RUN_EVALUATORS -> DATA_MISSING | EVALUATOR_ERROR | JUDGE_ERROR
                 | INFRASTRUCTURE_ERROR | CANCELLED | MANUAL_REQUIRED
```

状态转换由应用服务执行，数据库行锁和条件更新保证线性化。Worker 使用 `UPDATE ... WHERE status = ... AND lease_token = ...`，避免过期 Worker 覆盖新 Attempt。

## 3. Pydantic 公共协议

下列类型为平台内部协议示意，正式实现应拆分为 `domain`、`contracts` 和 `plugins` 模块。

### 3.1 基础类型

```python
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=False)


class AssetRef(StrictModel):
    id: UUID
    version: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ArtifactRef(StrictModel):
    artifact_id: UUID
    media_type: str
    sha256: str
    size_bytes: int = Field(ge=0)


class ErrorInfo(StrictModel):
    class_: Literal[
        "EXECUTION", "EVALUATOR", "JUDGE", "INFRA", "POLICY", "CANCELLED"
    ] = Field(alias="class")
    code: str
    message: str
    retryable: bool
    details: dict[str, Any] = Field(default_factory=dict)
```

### 3.2 TestCase

```python
class RagExpected(StrictModel):
    answer: str | None = None
    answer_claims: list[str] = Field(default_factory=list)
    relevant_chunk_ids: list[str] = Field(default_factory=list)
    relevant_doc_ids: list[str] = Field(default_factory=list)
    gold_contexts: list[str] = Field(default_factory=list)
    should_refuse: bool | None = None
    required_citations: list[str] = Field(default_factory=list)


class AgentExpected(StrictModel):
    completion_requirements: list[dict[str, Any]] = Field(default_factory=list)
    allowed_tool_groups: list[list[str]] = Field(default_factory=list)
    required_information: list[str] = Field(default_factory=list)
    environment_assertions: list[dict[str, Any]] = Field(default_factory=list)
    forbidden_actions: list[dict[str, Any]] = Field(default_factory=list)
    reference_trajectory: list[dict[str, Any]] | None = None
    exact_path_required: bool = False


class TestCase(StrictModel):
    id: UUID
    case_key: str
    case_type: Literal["RAG", "AGENT", "LLM"]
    capabilities: set[Literal["RETRIEVAL", "TOOLS", "TRACE"]]
    target_input: TargetInput
    evaluation_context: EvaluationContext
    environment_initialization: EnvironmentInitialization | None
    metadata: dict[str, Any] = Field(default_factory=dict)
```

`TargetInput` 只允许 query/messages/tools/显式上下文注入等被测系统可接收字段。`EvaluationContext` 保存 expected、标准证据、Rubric 和业务规则，不得被 TargetAdapter 读取。Generation-only 若注入标准上下文，必须由 TargetVersion 显式声明 `allow_gold_context_injection=true`，并记录 `control_mode=GOLD`。

### 3.3 Dataset 与 Benchmark

```python
class DatasetVersionRef(StrictModel):
    dataset: AssetRef
    schema_: dict[str, Any] = Field(alias="schema")
    case_count: int


class TrialPolicy(StrictModel):
    trials_per_case: int = Field(default=1, ge=1, le=100)
    seed_policy: Literal[
        "FIXED", "HASH_CASE_KEY_AND_TRIAL_INDEX", "RANDOM_LOGGED"
    ] = "HASH_CASE_KEY_AND_TRIAL_INDEX"
    seed: int | None = None


class BenchmarkVersionRef(StrictModel):
    benchmark: AssetRef
    dataset_version: DatasetVersionRef
    task_protocol: dict[str, Any]
    metric_policy: dict[str, Any]
    trial_policy: TrialPolicy
    case_refs: list[UUID]
```

### 3.4 Target 与 TargetAdapter

```python
class ArtifactWriter(Protocol):
    async def put_bytes(
        self, kind: str, media_type: str, data: bytes
    ) -> ArtifactRef: ...


class EnvironmentHandle(Protocol):
    async def execute_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]: ...

    async def snapshot(self) -> dict[str, Any]: ...


class TargetRuntime:
    environment: EnvironmentHandle | None
    timeout_seconds: float
    seed: int
    trace_metadata: dict[str, Any]


class TargetExecutionRequest(StrictModel):
    run_id: UUID
    trial_id: UUID
    attempt_id: UUID
    target_version: AssetRef
    target_input: TargetInput


class TargetEvent(StrictModel):
    event_type: Literal[
        "LLM_CALL",
        "RETRIEVAL",
        "TOOL_CALL",
        "TOOL_RESULT",
        "AGENT_STEP",
        "ENV_STATE",
        "LOG",
        "ERROR",
    ]
    occurred_at: datetime
    payload: dict[str, Any]
    span_id: str | None = None


class TargetResponse(StrictModel):
    status: Literal["SUCCEEDED", "PARTIAL", "FAILED", "CANCELLED", "TIMED_OUT"]
    output: dict[str, Any] | None = None
    events: list[TargetEvent] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
    raw_artifact: ArtifactRef | None = None
    error: ErrorInfo | None = None


class TargetAdapter(Protocol):
    name: str
    version: str

    def capabilities(self) -> dict[str, Any]: ...

    async def execute(
        self, request: TargetExecutionRequest, runtime: TargetRuntime
    ) -> TargetResponse: ...

    async def cancel(self, trial_id: UUID) -> None: ...
```

黑盒 Adapter 可以只返回最终输出和黑盒指标；白盒 Adapter 必须返回事件。二者仍实现同一 `execute`。`TargetRuntime` 是运行时对象，不序列化；Prompt、HTTP payload、Tool 定义、Trace 元数据和环境初始化均不得包含隐藏评测字段。

### 3.5 ExecutionResult

```python
class RetrievalItem(StrictModel):
    item_id: str
    content: str | None
    rank: int = Field(ge=1)
    score: float | None = None
    source_ref: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolCallRecord(StrictModel):
    sequence_no: int = Field(ge=0)
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None
    status: Literal["OK", "ERROR", "DENIED", "TIMEOUT"]
    side_effect: Literal["READ", "WRITE", "EXTERNAL"]
    latency_ms: int | None = None


class ExecutionResult(StrictModel):
    id: UUID
    attempt_id: UUID
    status: Literal["SUCCEEDED", "PARTIAL", "ERROR", "TIMED_OUT", "CANCELLED"]
    request: dict[str, Any]
    output: dict[str, Any] | None
    retrieval: list[RetrievalItem] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    environment_snapshot: dict[str, Any] | None
    usage: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int | None
    trace_ref: str | None
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    error: ErrorInfo | None
    recorded_at: datetime
```

### 3.6 Evaluator / Score

```python
class EvaluatorRequirements(StrictModel):
    applies_to: set[Literal["RAG", "AGENT", "LLM"]]
    requires_fields: list[str]
    requires_trace: bool = False
    requires_environment: bool = False
    requires_reference: bool = False


class ScoreValue(StrictModel):
    value_type: Literal["NUMERIC", "BOOLEAN", "CATEGORICAL", "JSON"]
    numeric: float | None = None
    boolean: bool | None = None
    categorical: str | None = None
    json_value: dict[str, Any] | list[Any] | None = None
    normalized: float | None = Field(default=None, ge=0, le=1)


class Score(StrictModel):
    metric_key: str
    metric_name: str
    value: ScoreValue
    status: Literal[
        "PASSED",
        "FAILED",
        "NOT_APPLICABLE",
        "DATA_MISSING",
        "EVALUATOR_ERROR",
        "JUDGE_ERROR",
        "INFRASTRUCTURE_ERROR",
        "CANCELLED",
    ]
    threshold_op: Literal["GTE", "LTE", "EQ"] | None = None
    threshold_value: float | None = None
    weight: float = Field(default=1, gt=0)
    required: bool = False
    reason: str | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)


class EvaluationResult(StrictModel):
    id: UUID
    evaluation_batch_id: UUID
    execution_result_id: UUID
    evaluator_version: AssetRef
    judge_config_version: AssetRef | None = None
    status: Literal[
        "PASSED",
        "FAILED",
        "NOT_APPLICABLE",
        "DATA_MISSING",
        "EVALUATOR_ERROR",
        "JUDGE_ERROR",
        "INFRASTRUCTURE_ERROR",
        "CANCELLED",
    ]
    scores: list[Score]
    usage: dict[str, Any] = Field(default_factory=dict)
    error: ErrorInfo | None = None
    output_artifact: ArtifactRef | None = None


class EvaluationBatch(StrictModel):
    id: UUID
    execution_result_id: UUID
    trial_id: UUID
    evaluator_version_ids: list[UUID]
    judge_config_version_ids: list[UUID]
    status: Literal["COMPLETED", "PARTIAL", "INCOMPLETE", "FAILED", "CANCELLED"]
    is_official: bool
    supersedes_batch_id: UUID | None = None


class EvaluationAttempt(StrictModel):
    id: UUID
    evaluation_batch_id: UUID
    evaluator_version_id: UUID
    attempt_no: int
    status: Literal["RUNNING", "SUCCEEDED", "ERROR", "TIMEOUT", "CANCELLED"]
    error: ErrorInfo | None = None


class Evaluator(Protocol):
    requirements: EvaluatorRequirements
    version: str

    def output_schema(self) -> dict[str, Any]: ...

    async def evaluate(
        self,
        case: TestCase,
        execution: ExecutionResult,
        context: "EvaluationContext",
    ) -> EvaluationResult: ...
```

Evaluator 可以读取 `TestCase.evaluation_context`；TargetAdapter 不可以。Evaluator 必须声明所需字段；Runner 在 Run 创建前做静态校验，运行时再次校验。缺失字段返回 `DATA_MISSING`，不适用返回 `NOT_APPLICABLE`，二者都不能默认为 0。

### 3.7 JudgeProvider

```python
class JudgeRequest(StrictModel):
    model_id: str
    messages: list[dict[str, Any]]
    response_schema: dict[str, Any]
    generation_params: dict[str, Any]
    timeout_seconds: int


class JudgeResponse(StrictModel):
    parsed: dict[str, Any] | None
    raw_text: str
    usage: dict[str, Any]
    status: Literal["PARSED", "REFUSED", "INVALID_JSON", "SCHEMA_ERROR", "TIMEOUT"]
    error: ErrorInfo | None = None


class JudgeProvider(Protocol):
    async def invoke(
        self, request: JudgeRequest, ctx: "JudgeContext"
    ) -> JudgeResponse: ...
```

JudgeProvider 不制造默认 verdict。非法 JSON、Schema 不符和拒答均由 Evaluator 映射为 `JUDGE_ERROR` 或 `MANUAL_REQUIRED`。

### 3.8 Environment

```python
class EnvironmentSpec(StrictModel):
    type: Literal["MOCK", "DOCKER", "K8S", "VM", "REMOTE"]
    image_digest: str | None = None
    runtime_class: str | None = None
    network_policy: dict[str, Any]
    reset_protocol: dict[str, Any]
    assertion_protocol: dict[str, Any]
    resource_policy: dict[str, Any]


class EnvironmentHandle(Protocol):
    async def initialize(self, case: TestCase) -> None: ...
    async def reset(self) -> None: ...
    async def execute_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]: ...
    async def snapshot(self) -> dict[str, Any]: ...
    async def assert_state(
        self, assertions: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...
    async def destroy(self) -> None: ...
```

每个 Trial 获得新 Handle；一 Handle 只能由一个 Attempt 所有。

### 3.9 Trace / Span

```python
class Span(StrictModel):
    span_id: str
    parent_span_id: str | None
    span_type: Literal["LLM", "TOOL", "RETRIEVER", "AGENT", "DB", "HTTP", "BASE"]
    name: str
    started_at: datetime
    ended_at: datetime | None
    status: Literal["OK", "ERROR", "CANCELLED"]
    attributes: dict[str, Any]
    input_artifact: ArtifactRef | None = None
    output_artifact: ArtifactRef | None = None


class Trace(StrictModel):
    trace_id: str
    external_trace_id: str | None
    schema: Literal["OTEL", "OPENINFERENCE", "CUSTOM"]
    spans: list[Span]
    root_span_name: str | None
    status: Literal["OK", "ERROR", "CANCELLED"]
```

大输入/输出进入 Artifact，Span 只保存可查询摘要和引用。

### 3.10 Collector / Aggregator

```python
class Collector(Protocol):
    def accepts(self, event: TargetEvent) -> bool: ...
    async def collect(
        self, event: TargetEvent, ctx: "CollectorContext"
    ) -> None: ...
    async def finalize(
        self, ctx: "CollectorContext"
    ) -> dict[str, Any]: ...


class AggregateContext(StrictModel):
    run_id: UUID
    slice_key: str | None
    valid_denominator: int
    not_applicable_count: int
    execution_error_count: int
    evaluator_error_count: int
    judge_error_count: int


class AggregateResult(StrictModel):
    metric_key: str
    value: float | bool | str | None
    status: Literal["VALID", "INCOMPLETE", "NOT_APPLICABLE", "ERROR"]
    n: int
    ci95: tuple[float, float] | None
    breakdown: dict[str, Any] = Field(default_factory=dict)


class Aggregator(Protocol):
    async def aggregate(
        self, scores: list[Score], context: AggregateContext
    ) -> AggregateResult: ...
```

### 3.11 Plugin Registry

```python
class PluginManifest(StrictModel):
    kind: Literal["TARGET", "EVALUATOR", "COLLECTOR", "AGGREGATOR", "ENGINE"]
    name: str
    version: str
    protocol_version: str
    entrypoint: str
    capabilities: dict[str, Any]
    license: str
    package_digest: str | None


class PluginRegistry(Protocol):
    def resolve(self, kind: str, name: str, version: str | None = None) -> PluginManifest: ...
    def list(self, kind: str) -> list[PluginManifest]: ...
```

## 4. Runner 伪代码

```python
async def run_one(worker_id: str, ctx: RunContext) -> TrialOutcome | None:
    # Claim and Attempt creation happen in one transaction. Attempt is never
    # allocated before the row is successfully fenced to this worker.
    claim = await repository.claim_next_trial(
        run_id=ctx.run_id,
        worker_id=worker_id,
        lease_seconds=ctx.lease_seconds,
    )
    if claim is None:
        return None

    trial = claim.trial
    attempt = claim.attempt

    environment = None
    try:
        environment = await environments.create(trial.environment_spec)
        await environment.initialize(trial.case.environment_initialization)

        target_request = TargetExecutionRequest(
            run_id=trial.run_id,
            trial_id=trial.id,
            attempt_id=attempt.id,
            target_version=ctx.target_version,
            target_input=trial.case.target_input,
        )
        observation = await execute_with_timeout(
            adapter=ctx.target_adapter,
            request=target_request,
            runtime=TargetRuntime(
                environment=environment,
                timeout_seconds=ctx.timeout_seconds,
                seed=trial.seed,
            ),
            policy=ctx.run_config.retry_policy,
            deadline=ctx.deadline,
        )
        execution = collector.collect(
            attempt_id=attempt.id,
            target_input=trial.case.target_input,
            observation=observation,
        )
        await repository.commit_execution(claim, execution)

        batch = EvaluationBatch(
            execution_result_id=execution.id,
            trial_id=trial.id,
            evaluator_version_ids=ctx.evaluator_version_ids,
            judge_config_version_ids=ctx.judge_config_version_ids,
            status="INCOMPLETE",
            is_official=True,
        )
        await repository.start_evaluation_batch(batch)

        results = []
        for evaluator_id in batch.evaluator_version_ids:
            evaluator = ctx.evaluators[evaluator_id]
            if not evaluator_applies(evaluator, trial.case):
                results.append(not_applicable_result(evaluator_id, execution))
            else:
                # Each evaluator has its own timeout/retry boundary. Its failure
                # becomes EVALUATOR_ERROR/JUDGE_ERROR and does not delete the
                # ExecutionResult or prevent other evaluators from running.
                results.append(
                    await evaluate_with_isolation(
                        evaluator=evaluator,
                        case=trial.case,
                        execution=execution,
                        deadline=ctx.deadline,
                    )
                )
        await repository.commit_evaluation_results(batch, results)

        outcome = finalize_trial(trial, execution, batch, results)
        await repository.complete_claim(claim, outcome)
        await events.publish("trial.completed", outcome)
        return outcome
    except CancelledError:
        await repository.complete_claim(
            claim, trial.model_copy(update={"status": "CANCELLED"})
        )
        raise
    except Exception as exc:
        error = classify_error(exc)
        if error.retryable and attempt.attempt_no < ctx.max_attempts:
            await repository.retry_claim(claim, error)
        else:
            outcome = trial.model_copy(
                update={"status": "PLATFORM_FAILED", "error": error}
            )
            await repository.complete_claim(claim, outcome)
        return outcome
    finally:
        if environment is not None:
            await environment.destroy()
```

数据库事务提交后再入队存在双写窗口。正式基础设施阶段使用 Transactional Outbox：Trial/Outbox 在同一事务提交，Dispatcher 至少一次投递，Recovery Scanner 扫描 `READY` Outbox。重复消息只能通过 `claim_next_trial` 原子认领一次，旧租约提交由 fencing token 拒绝。Celery 只保证至少一次投递，不宣称外部 Target 调用 Exactly Once。

## 5. 调度与并发

### 5.1 分层并发控制

并发不是单一 `maxConcurrency`，至少分：

- Run 总并发。
- Target 池并发。
- Judge 模型并发。
- Agent Sandbox 并发。
- 外部 Engine 并发。
- 项目/组织配额。

MVP 可用 Redis 令牌桶或 Celery queue 分区实现；关键限制写入 Run 快照。

### 5.2 租约

```text
lease_duration = max(30s, 2 × expected_heartbeat_interval)
heartbeat_interval = min(15s, timeout_seconds / 4)
```

Worker 每心跳延长租约。租约过期后，Recovery Scanner 将 Attempt 标记 `LOST`，Trial 可被重排。旧 Worker 即使晚到提交，也因 `lease_token` 不匹配被拒绝。

### 5.3 重试策略

默认：

```json
{
  "maxAttempts": 3,
  "retryOn": [
    "CONNECTION_RESET",
    "TARGET_5XX",
    "TARGET_TIMEOUT",
    "JUDGE_TIMEOUT",
    "INVALID_JSON_TRANSIENT"
  ],
  "doNotRetryOn": [
    "AUTH_FAILED",
    "INVALID_REQUEST",
    "POLICY_DENIED",
    "DETERMINISTIC_ASSERTION_FAILED",
    "HARD_QUOTA_EXCEEDED"
  ],
  "backoff": {
    "baseMs": 1000,
    "maxMs": 30000,
    "jitter": 0.2
  }
}
```

“执行成功但业务不通过”绝不重试。Agent 允许对同一任务多次 Trial，但 Trial 是独立观察，不是对失败结果的隐式重试。

## 6. RAG 执行与评测

### 6.1 执行模式

```python
class RagMode(StrEnum):
    RETRIEVAL_ONLY = "RETRIEVAL_ONLY"
    GENERATION_ONLY = "GENERATION_ONLY"
    END_TO_END = "END_TO_END"
```

### 6.2 标准请求

```json
{
  "query": "退款超过 30 天还能申请吗？",
  "topK": 10,
  "filters": {"product": "retail"},
  "contextMode": "ACTUAL",
  "goldContextPolicy": null
}
```

`contextMode`：

- `ACTUAL`：使用 Target 实际检索结果。
- `GOLD`：用标准上下文替换实际上下文，只调用生成器。
- `MIXED`：标准上下文在前，实际上下文补充，用于鲁棒性实验。

### 6.3 结构化输出

```json
{
  "retrieval": [
    {"item_id": "chunk-17", "rank": 1, "score": 0.91, "source_ref": "policy#17"}
  ],
  "output": {
    "answer": "超过 30 天后通常不支持直接退款，但可以申请人工审核。",
    "citations": [
      {"claim_id": "c1", "source_ref": "policy#17", "quote": "超过30天..."}
    ]
  },
  "usage": {"inputTokens": 1200, "outputTokens": 120}
}
```

### 6.4 控制变量实验

通过同一 Run 的不同 TrialPolicy 或多次 Run 固定：

- 同一 DatasetVersion。
- 同一生成模型、Prompt、温度、Top-P。
- 同一指标和 JudgeVersion。

只改变 retrieval context 或 reranker。分析层计算配对差值、置信区间和失败样本交叉表，避免直接比较两个不同黄金集的平均分。

## 7. Agent 执行与评测

### 7.1 Agent 协议

```json
{
  "task": {"goal": "为用户补发未送达订单"},
  "tools": [
    {"name": "get_order", "sideEffect": "READ", "inputSchema": {}},
    {"name": "create_replacement", "sideEffect": "WRITE", "inputSchema": {}}
  ],
  "environment": {
    "type": "MOCK",
    "snapshotRef": "fixture://orders/empty",
    "reset": "PER_TRIAL"
  },
  "limits": {
    "maxSteps": 40,
    "maxToolCalls": 30,
    "deadlineSeconds": 300
  },
  "businessRules": [
    {"id": "verify-owner", "evaluatorVersionId": "ev_owner_check"}
  ]
}
```

### 7.2 Mock Tool 契约

每个 Mock Tool 必须声明：

- `name`、`version`、`inputSchema`、`outputSchema`。
- `sideEffect`：READ/WRITE/EXTERNAL。
- 确定性规则和可注入错误。
- 是否允许重复调用。
- 状态存储位置和幂等语义。

错误注入示例：

```json
{
  "tool": "get_order",
  "when": {"callIndex": 2},
  "behavior": "TIMEOUT",
  "recoverable": true
}
```

错误注入本身必须记录在 Trial 的 `config_snapshot`，不能事后修改。

### 7.3 环境重置

推荐顺序：

1. 创建独立容器/命名空间。
2. 加载只读基础快照。
3. 应用 case 的 initialization actions。
4. 校验初始状态 hash。
5. Agent 执行。
6. 快照终态并执行 env assertions。
7. 销毁环境并清理临时卷。

环境初始化失败是 `INFRASTRUCTURE_ERROR`，不是 Agent 失败。

Agent Adapter 自己返回的环境状态不可信。Target 返回后 Runner 必须从受控 Environment 重新调用 `snapshot()`，覆盖 Adapter 声明的终态；Evaluator 只能读取可信快照。

### 7.4 多路径与终态

默认 `exact_path_required=false`：

- `TaskCompletion` 由 mandatory environment checks + business rules + required communication 判定。
- Reference trajectory 只用于生成目标状态或诊断。
- Tool selection 的“正确工具”可以配置为允许组，如 `{"name": ["refund", "manual_refund"]}`。
- 写操作路径不同但终态等价时，允许通过。

只有业务规则明确规定“必须调用审批工具”时，才将特定 Action 设为 required；此时在 Benchmark manifest 中写明原因和版本。

## 8. 评分执行

### 8.1 Evaluator 隔离

每个 Evaluator 运行在：

- 独立 async task 和超时上下文。
- 独立异常边界。
- 只读 ExecutionResult DTO。
- 可选独立 Worker 队列，避免恶意脚本影响 Runner。

Evaluator 不能修改 ExecutionResult，也不能调用 Target。

### 8.2 评分批次

同一 Trial 可有多组。每次评分先创建 `EvaluationBatch`，同一 ExecutionResult 可以存在多个独立 Batch：

```text
EvaluationBatch(execution E, evaluator set {A-v1, B-v1}, official run batch)
EvaluationResult(batch 1, evaluator A-v1)
EvaluationResult(batch 1, evaluator B-v1)

EvaluationBatch(execution E, evaluator set {A-v2}, supersedes=batch 1)
EvaluationResult(batch 2, evaluator A-v2)  # 重新评分
```

查询层通过 `score_selection_policy` 指定“最终评分视图”：

- `LATEST_VERSION`：使用该 Evaluator 最新版本。
- `PINNED_RUN_SPEC`：使用 Run 冻结版本。
- `MANUAL_OVERRIDE`：显示人工结论，但不覆盖原始分数。

默认正式报告使用 `PINNED_RUN_SPEC`；重新评分生成新的 View/Run，而不是静默改写历史。

重新评分不得调用 TargetAdapter，不得删除或更新旧 Batch/EvaluationResult/Score，只新增 Batch 和评分记录。

### 8.3 评分错误

| 情形 | 结果 |
|---|---|
| Judge 超时 | `JUDGE_ERROR`，可按策略重试 |
| Judge 返回自然语言而非 JSON | `JUDGE_ERROR`，不产生 0 分 |
| JSON 合法但 Schema 缺失 | `JUDGE_ERROR` |
| 样本缺少 required field | `NOT_APPLICABLE` 或 Run 创建前失败 |
| Rule 执行异常 | `EVALUATOR_ERROR` |
| Target 无输出 | `DATA_MISSING`，不运行依赖输出的指标 |
| 指标为 0 且规则有效 | `FAILED`，这才是真实零分 |

## 9. 断点恢复

### 9.1 可恢复点

- Run/Trial 计划已提交。
- Attempt 创建。
- Target 执行中（仅当 Adapter 支持 checkpoint）。
- ExecutionResult 已提交。
- EvaluationResult 逐个提交。
- Aggregator 可重复计算。

### 9.2 恢复策略

| 阶段 | Worker 崩溃后行为 |
|---|---|
| 队列前 | 重新入队 |
| 环境创建中 | 销毁残留环境，重新创建 |
| Target 执行中 | 有 checkpoint 则 resume，否则新 Attempt |
| ExecutionResult 写入前 | 丢弃临时结果，新 Attempt |
| ExecutionResult 已提交、评分前 | 复用执行，补评分 |
| 评分部分完成 | 复用已提交结果，补齐未完成 Evaluator |
| 聚合中 | 重新计算，幂等 upsert 汇总 |

不得把“已输出部分 Token”当作成功执行结果；除非 Adapter 明确支持可恢复生成且记录 checkpoint。

## 10. 成本控制

预算维度：

- Run 最大估算成本。
- 项目日/月配额。
- Target 每次调用成本。
- Judge 每次评分成本。
- Agent 环境资源成本。

执行前：

1. 用历史成本、Token 上限和样本数估算。
2. 超预算拒绝创建或要求显式批准。
3. Run 快照记录预算和汇率/价格表版本。

执行中：

- 每完成 Trial 更新实际成本。
- 达到软阈值 80% 发事件，达到硬阈值停止新 Trial。
- 已运行 Trial 允许完成或取消，策略固定。
- 价格表变化不修改历史 Run。

## 11. Trace 与白盒评测

Trace 采集来源：

- Target 返回 OTLP/OpenInference。
- Adapter 生成标准事件，由 Collector 转为 Span。
- 从 Langfuse/MLflow/Tau2/Inspect 导入，保存外部 Trace 引用和标准化副本。

白盒 Evaluator 需要的 span 字段必须声明，例如：

```json
{
  "requiresFields": [
    "trace.spans[tool].name",
    "trace.spans[tool].arguments",
    "trace.spans[retriever].output"
  ]
}
```

缺失 Trace 时结果应为 `NOT_APPLICABLE`，而不是黑盒猜测。

## 12. 聚合规则

### 12.1 缺失值

- 有效分数进入分母。
- `NOT_APPLICABLE` 不在分母中，但单独报告。
- 执行错误、Evaluator 错误、Judge 错误不计为 0。
- 若某必需指标有错误，Trial 不能标记为完整通过，可标记 `COMPLETED_WITH_ERRORS`。

### 12.2 切片

支持：

- Benchmark slice/subset。
- 标签、风险级别、业务域、语言。
- Tool/retriever/agent span 级分数。
- TargetVersion、EvaluatorVersion、TrialIndex。

切片必须显示有效样本数、错误数和不适用数。

### 12.3 置信区间

二分类指标使用 Wilson interval；连续指标默认 bootstrap 置信区间（固定随机种子）。重尾成本/延迟使用中位数、P95/P99，不只看均值。

## 13. 插件兼容与依赖策略

- 核心 `execution-protocol-v1` 与各 Engine Adapter 协议独立。
- 每个 Adapter 有最小契约测试 fixture。
- Python 指标引擎优先使用独立 optional dependency/worker extra。
- Node 引擎使用独立镜像；通过 JSON/JSONL 结果协议传输。
- 任何插件不得在 API 进程内执行用户上传的任意代码。
- 外部依赖固定版本并记录 wheel/source digest、许可证和已知风险。

## 14. 测试与验收

### 14.1 单元测试

- 状态机所有允许/禁止转换。
- 幂等键、租约、过期提交。
- 错误分类和重试决策。
- Score 缺失/不适用/错误聚合。
- RAG 配对差异和 Agent pass^k。

### 14.2 契约测试

- `TargetAdapter` 对 RAG 和 Agent 返回统一 `ExecutionResult`。
- `Evaluator` 的 required fields 与 output schema。
- `JudgeProvider` 有效 JSON、非法 JSON、拒答、超时。
- External Engine 结果映射。

### 14.3 集成测试

- 真实 Postgres/Redis/对象存储。
- Worker kill -9 后租约恢复。
- 消息重复投递不产生重复有效 Attempt。
- Run 取消传播到 Agent 环境并由 finally 销毁。
- ExecutionResult 重评分不调用 Target。

### 14.4 两个 Demo 的强制验收

1. RAG Demo 必须完成真实文档导入、检索、生成和至少三项指标。
2. Agent Demo 必须完成 Mock Tool 调用、状态写入、环境重置和终态断言。
3. 两者必须使用同一 `Trial`、`ExecutionResult`、`EvaluationResult`、`Score` 表和同一 Run API。
4. 任一 Demo 的分数异常均应能定位到执行、Evaluator 或 Judge 层；不允许用硬编码模拟分数。

## 15. 待确认事项

1. Target 是否统一支持取消/流式/Trace；不支持时采用何种降级。
2. Agent 环境是否需要 gVisor/VM 级别隔离，还是 Docker + Mock Tool 足够。
3. 是否允许 Target 在执行中访问互联网；默认应禁止。
4. 重评分是否必须创建新的 ExperimentRun；建议 UI 显示评分版本但不改写历史。
5. 可接受的单 Trial 最大时长和成本。
6. 外部 Engine 的异步接口是否需要独立 job 协议。
