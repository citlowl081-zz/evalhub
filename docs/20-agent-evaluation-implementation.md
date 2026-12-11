# 20 Agent Evaluation Implementation

> 阶段：Phase 3  
> 状态：软件实现完成，真实模型验收待配置  
> 日期：2026-12-11

## 1. 设计边界

Phase 3 复用统一 `EvaluationRunner`、`Trial`、`ExecutionResult`、
`EvaluationBatch`、`EvaluationResult` 和 `Score`。没有新增平行 Agent
Run、Agent Score 或 Agent Worker。

`TargetAdapter` 仍只接收 `TargetExecutionRequest`，其中只包含
`TargetInput` 和冻结的 `TargetVersion`。Agent 预期终态、黄金答案、
业务规则和 Rubric 只进入 `EvaluationContext`，供 Evaluator/Judge 使用。

## 2. Agent 可观测协议

`ExecutionResult` 新增以下向后兼容字段：

- `messages`、`llmCalls`、`agentSteps`、`handoffs`。
- `initialEnvironmentSnapshot`、`environmentSnapshot`、
  `environmentStateDiff`。
- `finishReason`、`executionDurationMs`。
- `toolCallsCollected`、`traceCollected`、
  `environmentSnapshotCollected`。

`ToolCallRecord` 增加工具调用 ID、Agent/Parent Agent、起止时间和错误。
`AgentStep` 表达公开 Plan、LLM、Tool、Retrieval、Handoff、Final 和 Error
事件。`Span.parentSpanId` 和 `parallelGroup` 支持嵌套与并行事件，不采集
模型隐藏思维链。

Phase 2 `ExecutionResult` 哈希兼容规则：

- 新增字段为空或缺省时，不进入兼容哈希 payload。
- 新增字段有实际证据时，正常进入哈希。
- 回归测试覆盖旧 payload 读取和新证据序列化。

实现文件：

- `src/evalhub/domain/models.py`
- `src/evalhub/collectors/default.py`
- `src/evalhub/runner/engine.py`

## 3. 真实 Tool Calling Agent Loop

`ToolCallingAgentAdapter` 使用 OpenAI-compatible Chat API
Function Calling：

1. 将多轮用户消息和 Tool Schema 发给 Target 模型。
2. 模型动态返回 Tool Call 或最终回答。
3. 运行期校验工具名、JSON Object 参数和 JSON Schema。
4. 在隔离 `StatefulMockEnvironment` 中执行工具并回填 Tool Message。
5. 记录 LLM Call、Tool Call、Agent Step、Span、Token 和延迟。
6. 达到最大步数、最大工具数、Token 预算或超时时返回明确
   `finishReason`。

工具异常会作为可观测结果回填给模型，不会被 Worker 重试掩盖。Worker
只处理平台基础设施失败。

Worker 适配器：

- `openai-compatible-agent`
- Target Model 必须来自 `ModelProviderPurpose.TARGET` 的冻结
  `ModelProviderVersion`
- 密钥只接受 `env://` 或 `secret://` SecretRef

实现文件：

- `src/evalhub/demos/llm_agent.py`
- `src/evalhub/models/gateway.py`
- `src/evalhub/worker/factory.py`

## 4. Target 接入模式

### 黑盒

`ConfigurableHTTPAdapter` 只映射最终回答和可获取性能字段。未配置
Tool/Trace/Environment 映射时返回空列表或 `None`，并用
`*Collected=None` 表示未采集，不伪造空轨迹。

### 白盒

HTTP 映射支持 Tool Call、LLM Call、Agent Step、Handoff、Trace Tree、
初始/终态环境和状态差异。Agent 兼容性检查在 Run 创建前验证目标能力。

### 离线

`OfflineExecutionAdapter` 按 TargetInput 哈希回放已经完成的
`ExecutionResult`。重新评分只创建新的 `RESCORE` EvaluationBatch，不执行
Target。

## 5. 确定性 Agent 指标

新增或扩展指标：

- `mandatory_goal_coverage`
- `forbidden_action`
- `tool_execution_success_rate`
- `invalid_tool_call_rate`
- `redundant_tool_call_count`
- `step_count`
- `step_efficiency`
- `recovery_success_rate`

原有 `task_completion` 仍以 Runner 独立读取的环境终态和通信要求为核心。
禁止动作/关键规则是独立门禁；过程得分不能覆盖终态失败。无工具调用时，
参数正确率返回 `DATA_MISSING`，不会用空分母伪造高分。

## 6. 故障注入与重复副作用

`EnvironmentInitialization.faultInjection` 随 DatasetVersion 冻结，支持：

- Tool Timeout
- Transient Tool Error
- Tool Unavailable
- Invalid Argument
- Permission Denied
- Incomplete Result
- Duplicate Response
- Write Succeeded / Response Lost
- Non-recoverable Business Error

声明为幂等的写工具会自动按工具名和参数派生幂等键。即使 Agent 重启同一
写调用且不提供显式键，响应丢失后的重试也只执行一次副作用。

## 7. 重复执行与稳定性

BenchmarkVersion 的 `trialsPerCase` 为每个 Case 创建独立 Trial、随机种子
和环境。有效 Trial 规则：

- 取消、平台失败和评分证据不足不进入业务稳定性分母。
- Agent 业务失败和 Target 超时进入分母。
- `k > 有效 Trial 数` 时 pass@k/pass^k 返回不适用，不填虚假分数。

公式：

```text
pass@k = 1 - C(n-c, k) / C(n, k)
pass^k = C(c, k) / C(n, k)
```

报告同时保留工具调用数、Token、延迟分布及任务完成度标准差。

## 8. DeepEval 4.3.7 插件

选用的真实包版本：`deepeval==4.3.7`。

已验证真实 API：

- `TaskCompletionMetric`
- `ToolCorrectnessMetric`
- `ArgumentCorrectnessMetric`
- `StepEfficiencyMetric`
- `GEval`

插件行为：

- 懒加载，未安装时核心引擎和确定性指标继续运行。
- `DeepEvalBaseLLM` 桥接现有 `JudgeProvider`，不读取默认外部 Key。
- `async_mode` 固定，避免插件内部并发与 Worker 并发重复叠加。
- Judge/JSON/Schema/Timeout 错误映射为 `JUDGE_ERROR`，不转为 0 分。
- Tool Correctness 可由确定性代码完成，不强制 Judge。

实现文件：`src/evalhub/evaluators/deepeval_adapter.py`。

## 9. Agent 候选集

`data/agent_candidate.jsonl` 包含 40 条合成用例，覆盖：

- 单步、多步、多轮与合法替代路径。
- 权限、非法请求、澄清和参数错误。
- Timeout、Unavailable、Response Lost、重复副作用。
- 终态不一致、假成功和不可恢复错误。

所有记录标记：

```text
source: SYNTHETIC_TEST_FIXTURE
reviewStatus: UNREVIEWED_SYNTHETIC
businessGoldenSet: false
```

生成入口：

```bash
uv run python scripts/generate_agent_candidate_dataset.py
```

## 10. API 与持久化

新增：

- `POST /agent/compatibility-checks`
- `GET /deepeval/metrics`
- `GET /dataset-versions/{id}/agent-environments`
- `GET /runs/{id}/execution-results/{executionId}/agent-trace`
- `GET /runs/{id}/agent-stability`
- `GET /runs/{id}/agent-failures`
- `GET /runs/{id}/agent-report`

Agent Trace 查询返回 Trace Tree、Timeline、LLM/Tool/Step、Token、延迟、
错误 Span、环境前后状态、Diff、评分证据和采集完整性。敏感参数键在响应
序列化前统一脱敏。

Phase 3 使用现有 JSONB 负载和表结构，不新增数据库列，因此 Alembic Head
仍为 `a9d2e4f6b801`。历史 ExecutionResult 不需要数据重写。

## 11. 非目标

- 正式 React 前端。
- Multi-Agent 产品编排。
- Agent-as-a-Judge。
- Coding Agent 任意代码执行。
- EvalScope/BFCL/tau-bench 全量接入。
- 生产环境写操作。
