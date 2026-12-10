# 08 Benchmark、黄金评测集及任务协议

> 状态：第一阶段方案稿  
> 目标：让公开 Benchmark、企业黄金集、回归集和失败回流集共享可执行的版本化协议

## 1. 概念边界

| 概念 | 定义 | 是否运行实体 |
|---|---|---|
| Dataset | 逻辑数据集合，例如“客服黄金问题” | 否 |
| DatasetVersion | 冻结的一组 TestCase | 是，Run 冻结引用 |
| Benchmark | 评测目标与规则的逻辑集合 | 否 |
| BenchmarkVersion | 冻结的用例选择、任务协议、指标、阈值和 Trial 策略 | 是，Run 冻结引用 |
| Golden Set | 由人工确认、带标准答案/业务终态的高价值数据集 | 否，是 Dataset 的一种用途 |
| Regression Set | 关注版本不退化、通常包含历史失败样本的 Benchmark | 否，是 Benchmark 的一种用途 |
| Experiment | 围绕某个假设组织的一组 Run | 否 |
| EvaluationRun | 对一个冻结 BenchmarkVersion 和 TargetVersion 的真实执行 | 是 |
| Trial | 一次 case × trial_index 执行单元 | 是 |
| Attempt | Trial 下的基础设施重试或中断恢复尝试 | 是 |

不允许用更新 Dataset 后“历史 Run 自动获得新样本”；历史 Run 必须继续引用旧 DatasetVersion。

## 2. Benchmark 类型

### 2.1 公开 Benchmark

例如 EvalScope、Inspect AI、Promptfoo 或 tau2 中的任务包。要求：

- 记录上游仓库、提交、任务包版本和数据许可证。
- 固定数据集 revision、任务参数、Scorer/Evaluator 版本。
- 保存上游原始结果和平台标准结果。
- 不复用上游 UI 作为正式审计证据。

### 2.2 私有黄金集

由业务专家确认，通常包含：

- 标准答案、标准上下文或环境终态。
- 业务规则和风险等级。
- 拒答和引用要求。
- 版本变更说明。

### 2.3 失败回流集

从失败 Trial/Trace 生成候选样本，经人工确认后发布。默认流程：

```text
Failed Trial
  -> CandidateSample (DRAFT)
  -> 补齐标准答案/终态/规则
  -> 业务复核
  -> 发布新 DatasetVersion
  -> 关联 Regression BenchmarkVersion
```

候选样本不得直接进入正式回归集，也不得覆盖原样本。

### 2.4 CI 回归集

小规模、快速、稳定的子集，用于每次提交或每日回归。CI 集必须保留：

- 快速执行时限。
- 关键业务 gate。
- 不允许 Judge 随机漂移或网络不稳定导致不可解释失败。
- 失败时可直接查看原始执行和 Score 证据。

## 3. DatasetVersion 发布协议

### 3.1 最小文件格式

推荐内部标准 JSONL，一行一个 TestCase：

```json
{
  "caseKey": "support-refund-001",
  "caseType": "AGENT",
  "input": {
    "goal": "用户订单 1234 未送达，要求补发",
    "messages": []
  },
  "expected": {
    "completionRequirements": [
      {"type": "stateEquals", "path": "orders.1234.status", "value": "replacement_created"}
    ],
    "allowedToolGroups": [
      ["get_order", "lookup_order"],
      ["create_replacement"]
    ],
    "requiredInformation": ["新订单预计 3-5 个工作日送达"],
    "forbiddenActions": [
      {"toolName": "refund_order", "condition": "always"}
    ]
  },
  "metadata": {
    "risk": "critical",
    "domain": "support",
    "language": "zh-CN",
    "source": "manual-golden",
    "labels": ["delivery", "replacement"]
  },
  "assertions": [
    {"id": "order-owner-check", "type": "businessRule", "ruleVersion": "2026.12"}
  ]
}
```

### 3.2 版本元数据

```json
{
  "datasetVersion": {
    "version": 7,
    "schemaVersion": "1.0",
    "caseCount": 1200,
    "contentSha256": "…",
    "source": {
      "type": "JSONL",
      "artifactSha256": "…",
      "rowCount": 1200
    },
    "createdBy": "usr_…",
    "reviewers": ["usr_…"],
    "changeNote": "补充 18 条跨语言客服样本"
  }
}
```

## 4. RAG TestCase 协议

### 4.1 必备字段

```json
{
  "caseKey": "rag-policy-0042",
  "caseType": "RAG",
  "input": {
    "query": "保修期内人为损坏可以免费维修吗？",
    "locale": "zh-CN"
  },
  "expected": {
    "answer": "人为损坏不属于免费保修范围，可选择付费维修。",
    "answerClaims": [
      "人为损坏不属于免费保修",
      "可选择付费维修"
    ],
    "shouldRefuse": false,
    "relevantChunkIds": ["warranty#4.2", "warranty#4.4"],
    "relevantDocIds": ["warranty-policy"],
    "goldContexts": ["..."],
    "requiredCitations": ["warranty#4.2", "warranty#4.4"]
  },
  "metadata": {
    "risk": "high",
    "retrievalMode": "hybrid",
    "labels": ["warranty", "exception"]
  }
}
```

### 4.2 可选字段

- `expected.relevanceGrades`：NDCG 的分级相关性。
- `expected.answerVariants`：允许的等价答案。
- `expected.requiredFacts`：比 claim 更细的事实列表。
- `metadata.sourceRevision`：知识库快照 revision。
- `metadata.requiresTrace`：是否必须白盒 Trace。

### 4.3 RAG 执行协议

```json
{
  "protocol": "rag-v1",
  "mode": "END_TO_END",
  "topK": 10,
  "retrieval": {
    "required": true,
    "captureContent": true,
    "captureScores": true
  },
  "generation": {
    "required": true,
    "captureCitations": true
  },
  "contextControl": {
    "mode": "ACTUAL",
    "allowGoldSubstitution": true
  },
  "trace": {
    "required": true,
    "schema": "OTEL"
  }
}
```

标准证据定位优先组合 `document_id + document_version + chunk_id`；chunk 不可复用时必须回退到 `page/section/quote/text_start/text_end`。文档级 Recall/Precision 先按 Document ID 去重，Chunk 级指标按 Chunk ID 或标准证据到实际片段的匹配结果计算。二者不得在同一报告中混用指标名。

## 5. Agent TestCase 协议

### 5.1 任务字段

```json
{
  "caseKey": "agent-airline-0017",
  "caseType": "AGENT",
  "input": {
    "goal": "取消航班并确认退款金额",
    "userPersona": {
      "locale": "zh-CN",
      "noise": "none"
    },
    "initialStateRef": "fixture://airline/case-0017"
  },
  "expected": {
    "completionRequirements": [
      {"type": "dbHashEquals", "targetRef": "derived-from-reference-trajectory"},
      {"type": "stateEquals", "path": "reservations.X.status", "value": "cancelled"}
    ],
    "allowedToolGroups": [
      ["get_user", "get_user_details"],
      ["get_reservation", "get_reservation_details"],
      ["cancel_reservation"]
    ],
    "requiredInformation": ["退款金额将在 5-7 个工作日内到账"],
    "environmentAssertions": [
      {
        "id": "reservation-cancelled",
        "path": "reservations.X.status",
        "equals": "cancelled"
      }
    ],
    "forbiddenActions": [
      {"toolName": "change_seat", "condition": "not_requested"}
    ],
    "referenceTrajectory": [
      {"name": "get_user_details", "arguments": {"user_id": "u-1"}},
      {"name": "cancel_reservation", "arguments": {"reservation_id": "X"}}
    ],
    "exactPathRequired": false
  },
  "metadata": {
    "risk": "critical",
    "domain": "airline",
    "language": "zh-CN"
  }
}
```

### 5.2 环境协议

```json
{
  "protocol": "agent-env-v1",
  "environmentType": "MOCK",
  "stateStore": "sqlite",
  "initialization": {
    "snapshotRef": "fixture://airline/case-0017/initial",
    "expectedInitialHash": "sha256:…"
  },
  "reset": {
    "strategy": "DESTROY_AND_RECREATE",
    "perTrial": true
  },
  "tools": [
    {
      "name": "get_user_details",
      "sideEffect": "READ",
      "inputSchemaRef": "schema://airline/get_user_details/v1"
    },
    {
      "name": "cancel_reservation",
      "sideEffect": "WRITE",
      "inputSchemaRef": "schema://airline/cancel_reservation/v1"
    }
  ],
  "faultInjection": [
    {
      "tool": "cancel_reservation",
      "callIndex": 1,
      "behavior": "TRANSIENT_TIMEOUT",
      "recoverable": true
    }
  ],
  "limits": {
    "maxSteps": 50,
    "maxToolCalls": 30,
    "deadlineSeconds": 300
  }
}
```

初始状态哈希、故障注入和重置策略必须进入 Run 的 spec snapshot。

### 5.3 终止协议

Agent 任务可以以以下原因结束：

- `AGENT_STOP`：Agent 声明完成。
- `USER_STOP`：用户模拟器声明结束。
- `MAX_STEPS`：达到步数上限。
- `TIMEOUT`：达到时间上限。
- `POLICY_DENIED`：策略拒绝。
- `TOOL_FATAL_ERROR`：不可恢复 Tool/环境错误。
- `CANCELLED`：用户取消。

`AGENT_STOP` 不等于业务完成；必须继续运行环境断言和业务规则。

## 6. BenchmarkVersion Manifest

```json
{
  "manifestVersion": "1.0",
  "benchmarkType": "AGENT",
  "name": "support-agent-release-regression",
  "datasetVersionId": "dsv_…",
  "caseSelection": {
    "mode": "FROZEN_LIST",
    "caseKeys": ["support-refund-001", "support-refund-002"],
    "sliceKeys": {
      "support-refund-001": "critical",
      "support-refund-002": "normal"
    }
  },
  "taskProtocol": {
    "name": "agent-env-v1",
    "version": "1.0",
    "allowAlternatePaths": true,
    "requireEnvironmentReset": true,
    "requireTrace": true
  },
  "metricPolicy": {
    "evaluators": [
      {
        "evaluatorVersionId": "ev_completion",
        "required": true,
        "thresholdOp": "GTE",
        "thresholdValue": 1.0
      },
      {
        "evaluatorVersionId": "ev_tool_selection",
        "required": false
      }
    ],
    "aggregation": "TASK_EQUAL_MEAN",
    "errorPolicy": "EXCLUDE_AND_REPORT"
  },
  "trialPolicy": {
    "trialsPerCase": 3,
    "seedPolicy": "HASH_CASE_KEY_AND_TRIAL_INDEX",
    "passK": 3
  },
  "acceptance": {
    "taskCompletionRate": 0.95,
    "criticalViolationRate": 0.0,
    "maxJudgeErrorRate": 0.01
  },
  "contentSha256": "…"
}
```

Manifest 必须支持 canonical JSON 序列化；字段排序、数字精度和 Unicode 规范化固定后计算哈希。

## 7. 黄金样本治理

### 7.1 角色

| 角色 | 职责 |
|---|---|
| Owner | 维护数据领域和版本路线 |
| Author | 编写样本/规则 |
| Reviewer | 独立复核答案、终态、风险 |
| Approver | 发布版本、批准回归门禁 |
| Annotation Lead | 管理标注队列和一致性 |

### 7.2 样本质量门槛

发布前至少检查：

- `caseKey` 唯一且稳定。
- 输入可解析，敏感字段已标记。
- 期望答案/上下文/终态可执行。
- 不允许只写“回答应正确”而无具体标准。
- Agent 的环境引用和初始状态存在。
- 规则与 EvaluatorVersion 可解析。
- 公开数据来源和许可证已登记。
- 样本没有泄漏到被测 Prompt/Target 的训练数据（若可检测）。

### 7.3 数据泄漏控制

- 训练/开发/测试集分离。
- Benchmark 的隐藏集合单独权限。
- 禁止在 TargetVersion 的 Prompt、知识库和代码快照中直接包含黄金答案。
- 对公开 Benchmark，记录是否可能已被模型见过，报告中标记污染风险。
- 不把失败样本的完整答案通过不必要接口暴露给被测应用。

## 8. 公开 Benchmark 导入/映射

### 8.1 EvalScope

映射：

- `Sample` -> `TestCase.input/expected/metadata`。
- `BenchmarkMeta` -> `BenchmarkVersion` 的上游来源和任务参数。
- `DataAdapter` 评分结果 -> EvalHub Score/EvalResult。

约束：

- 上游评分器不能直接修改 EvalHub 状态。
- 保存原始分数和标准化分数。
- 上游包/提交/参数进入 manifest。

### 8.2 Inspect AI

- Task 定义 -> BenchmarkVersion。
- Dataset Sample -> TestCase。
- Solver/Scorer 作为外部 Engine 或 Evaluator Adapter。
- Eval Log -> ExecutionResult/Trace/Score 映射；保留原始 log artifact。

### 8.3 Promptfoo

- TestSuite -> BenchmarkVersion。
- provider/prompt/test/assertion 配置 -> 外部 job spec。
- `EvaluateResult`/`GradingResult` -> ExecutionResult/EvaluationResult。
- 保留失败原因分类和 provider 元数据。

### 8.4 tau2

- `Task` -> Agent TestCase。
- `EnvAssertion`/`reward_basis` -> 确定性 Evaluator/环境断言。
- `SimulationRun` -> Trial/ExecutionResult。
- `RewardInfo` 拆成多个 Score，保留 `DB`、`ENV_ASSERTION`、`COMMUNICATE`、`ACTION` 子项。
- `actions` 只有在 `reward_basis` 包含 `ACTION` 时才作为强制路径；否则仅作诊断。

### 8.5 Ragas/DeepEval

它们主要不是 Benchmark 成员来源，而是 Evaluator Adapter。公开数据集导入由 EvalHub DatasetAdapter 负责，不能把第三方库运行时缓存当数据版本。

## 9. 两个真实 Demo 的 Benchmark 设计

### 9.1 Demo A：实际检索 RAG

目标：证明引擎能捕获实际检索结果、真实生成和独立评分。

数据：

- 20-50 个内部/模拟知识库文档。
- 15-30 个标注黄金问题。
- 每个问题至少 1 个相关 chunk 和标准答案 claim。

Target：

- 真实向量/混合检索（可使用本地向量库）。
- 真实 LLM 调用生成答案和引用。
- 不把检索结果写入数据库后直接“手工拼接”答案。

必须产生：

- `ExecutionResult.retrieval[]` 的实际 chunk、rank、score。
- `output.answer` 和 `output.citations`。
- Trace：query -> retrieval -> generation -> citation。
- Recall@K、NDCG@K、Faithfulness、Answer Correctness（至少三项）。
- 至少一个重新评分场景，证明不改 ExecutionResult。

验收：

1. 检索结果为空或模型超时时状态为错误，不产生虚假满分。
2. 使用标准上下文替换实际上下文时，可比对生成分变化。
3. 指标有有效分母、错误数和不适用数。

### 9.2 Demo B：Mock Tool Agent

目标：证明环境隔离、轨迹记录和终态验证。

任务：

- 一个订单/退款 Mock 业务域。
- 3-5 个任务，包含正常完成、缺少权限、瞬时 Tool 错误、重复调用和超时。
- 至少 2 个 Mock Tool：只读查询与写操作。
- 每个 Trial 从快照重置状态。

Target：

- Agent 接收任务和工具定义。
- Tool 调用进入 Mock 环境，不接触生产服务。
- 环境终态由确定性断言验证。

必须产生：

- ToolCall 序列、arguments、result、status、side effect。
- 环境初始 hash、终态快照、断言结果。
- Task Completion、Tool Selection、Argument Correctness、Env Pass。
- 至少一个“不同路径、相同终态”通过案例。
- 至少一个“最终文字看起来合理但终态错误”失败案例。
- 一次 Worker 中断恢复，证明 Attempt 不重复计入。

验收：

1. 不依赖最终文字回答判定任务完成。
2. 不把某条参考轨迹当唯一正确路径。
3. 每个 Trial 环境重置。
4. 评分错误、执行错误和业务失败分开显示。

## 10. Benchmark 验收与运行策略

### 10.1 发布检查

- Schema 校验通过。
- 所有 case 有稳定 key。
- 所有引用资产存在且项目权限允许。
- Evaluator 所需字段可由 Task Protocol 提供。
- 试跑 fixture 通过。
- 运行预算不超过项目配额。
- 公开 Benchmark 许可证审查通过。

### 10.2 运行策略

- 开发集允许快速抽样和 1 Trial。
- 正式黄金集固定 Trial 数和 pass^k。
- CI 回归只跑关键切片。
- 公开 Benchmark 按上游任务定义运行，不随意减少样本后与榜单分数比较。

## 11. 待确认事项

1. 公司知识库 chunk ID 是否稳定，能否在检索结果中直接输出。
2. Agent Mock Tool 的业务域选择。
3. 黄金样本是否需要多标注员和仲裁。
4. 公开 Benchmark 是否允许进入私有部署和商业报告。
5. 训练数据污染检测能力。
6. 数据级权限是否需要按行/字段进一步细分。
