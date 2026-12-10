# 05 API 接口规范

> 状态：第一阶段方案稿  
> 协议：HTTPS + JSON，REST；OpenAPI 3.1  
> 认证：OIDC Bearer Token 或项目级 Service Token  
> 版本前缀：`/api/v1`

## 1. 设计约定

### 1.1 命名与格式

- 资源使用复数名词，禁止 `/createRun`、`/getDataset` 这类动词型路径。
- JSON 字段使用 `camelCase`；数据库内部 `snake_case` 由序列化层转换。
- ID 使用字符串 UUID；时间使用 RFC 3339 UTC。
- 金额使用十进制字符串，如 `"12.34000000"`，避免浮点误差。
- 枚举对外使用 `UPPER_SNAKE_CASE`。
- 创建资源返回 `201` + `Location`；部分更新使用 `PATCH`。
- 所有列表接口必须分页，默认 20，最大 100。
- 列表默认按创建时间倒序；大数据量使用 cursor。

### 1.2 认证与项目上下文

```http
Authorization: Bearer <OIDC_ACCESS_TOKEN>
X-Project-Id: 019xxxxx-...
```

项目 ID 也可从 URL 路径推断；若请求头与路径冲突，返回 `409 PROJECT_CONTEXT_MISMATCH`。Service Token 必须绑定单项目或明确的项目列表。

### 1.3 幂等

创建 Run、重评分、发布版本、导入数据等副作用操作支持：

```http
Idempotency-Key: run-create-2026-12-10-001
```

服务端在同一项目/用户范围内保存 24 小时幂等记录。相同 key + 相同 canonical body 返回原响应；相同 key + 不同 body 返回 `409 IDEMPOTENCY_KEY_REUSED`。

Trial 的重复消息由 `trial_attempt.idempotency_key` 和租约保护，不依赖 HTTP 层。

### 1.4 统一错误结构

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "benchmarkVersionId does not contain case rag-001",
    "requestId": "req_01...",
    "details": [
      {
        "path": "body.benchmarkVersionId",
        "reason": "CASE_NOT_FOUND"
      }
    ]
  }
}
```

状态码：

| HTTP | 含义 |
|---|---|
| 400 | 语法/请求格式错误 |
| 401 | 未认证或 Token 过期 |
| 403 | 无权限、项目边界或字段策略拒绝 |
| 404 | 资源不存在或无权揭示存在性 |
| 409 | 状态冲突、幂等冲突、版本已发布 |
| 422 | 语义校验失败 |
| 429 | 配额或速率限制 |
| 500 | 内部错误，不暴露堆栈和敏感数据 |
| 503 | 依赖不可用或系统暂时拒绝新任务 |

### 1.5 分页

```json
{
  "data": [],
  "pagination": {
    "nextCursor": "eyJ2IjoxLCJpZCI6Ii4uLiJ9",
    "hasMore": true,
    "pageSize": 20
  }
}
```

搜索/分析接口可以额外返回 `totalItems`；高频列表不实时计算全量总数。

### 1.6 资产状态与不可变性

- `POST /.../versions` 创建草稿。
- `POST /.../versions/{id}/validate` 运行校验。
- `POST /.../versions/{id}/publish` 发布并冻结内容哈希。
- 已发布版本拒绝 `PATCH` 修改内容字段，只允许弃用/标签等有限元数据；需要修订时创建新版本。

## 2. 权限模型

| 操作 | VIEWER | RUNNER | EDITOR | MAINTAINER | OWNER |
|---|---:|---:|---:|---:|---:|
| 查看 Run/Score | 是 | 是 | 是 | 是 | 是 |
| 查看原始敏感内容 | 按字段策略 | 按字段策略 | 是 | 是 | 是 |
| 创建 Run | 否 | 是 | 是 | 是 | 是 |
| 取消自己的 Run | 否 | 是 | 是 | 是 | 是 |
| 编辑 Dataset/Evaluator | 否 | 否 | 是 | 是 | 是 |
| 发布 Benchmark/Evaluator | 否 | 否 | 否 | 是 | 是 |
| 重评分 | 否 | 是 | 是 | 是 | 是 |
| 管理成员/密钥引用 | 否 | 否 | 否 | 是 | 是 |

字段级策略在资源序列化层执行，不能只隐藏前端字段。

## 3. 资源清单

```text
/api/v1/projects/{projectId}
/api/v1/projects/{projectId}/datasets
/api/v1/projects/{projectId}/datasets/{datasetId}/versions
/api/v1/projects/{projectId}/datasets/{datasetId}/versions/{versionId}/cases
/api/v1/projects/{projectId}/benchmarks
/api/v1/projects/{projectId}/benchmarks/{benchmarkId}/versions
/api/v1/projects/{projectId}/targets
/api/v1/projects/{projectId}/targets/{targetId}/versions
/api/v1/projects/{projectId}/environments
/api/v1/projects/{projectId}/environments/{environmentId}/versions
/api/v1/projects/{projectId}/evaluators
/api/v1/projects/{projectId}/evaluators/{evaluatorId}/versions
/api/v1/projects/{projectId}/judge-providers
/api/v1/projects/{projectId}/experiments
/api/v1/projects/{projectId}/runs
/api/v1/projects/{projectId}/runs/{runId}/trials
/api/v1/projects/{projectId}/runs/{runId}/results
/api/v1/projects/{projectId}/jobs
/api/v1/projects/{projectId}/execution-results/{executionResultId}
/api/v1/projects/{projectId}/evaluation-results/{evaluationResultId}
/api/v1/projects/{projectId}/artifacts/{artifactId}
/api/v1/projects/{projectId}/annotations
/api/v1/projects/{projectId}/events
```

## 4. Dataset API

### 4.1 创建 Dataset

```http
POST /api/v1/projects/{projectId}/datasets
```

```json
{
  "name": "customer-support-golden",
  "kind": "GOLDEN",
  "description": "客服 Agent 黄金集",
  "labels": ["agent", "support", "prod-regression"]
}
```

响应：

```json
{
  "id": "019a...",
  "name": "customer-support-golden",
  "kind": "GOLDEN",
  "createdAt": "2026-12-10T09:00:00Z"
}
```

### 4.2 创建并导入 DatasetVersion

推荐两步：

1. 申请上传 URL。
2. 提交对象引用和导入参数，创建版本。

```http
POST /api/v1/projects/{projectId}/datasets/{datasetId}/upload-sessions
```

```json
{
  "fileName": "golden.jsonl",
  "mediaType": "application/x-ndjson",
  "sizeBytes": 10485760,
  "sha256": "0123..."
}
```

```http
POST /api/v1/projects/{projectId}/datasets/{datasetId}/versions
```

```json
{
  "source": {
    "artifactUploadId": "upl_...",
    "format": "JSONL"
  },
  "fieldMapping": {
    "caseKey": "id",
    "input": "input",
    "expected": "expected",
    "metadata": "metadata"
  },
  "caseType": "AGENT",
  "publishImmediately": false,
  "schema": {
    "type": "object",
    "required": ["input"],
    "additionalProperties": true
  }
}
```

响应包含：

```json
{
  "id": "019b...",
  "versionNo": 1,
  "status": "VALIDATING",
  "jobId": "job_...",
  "caseCount": null
}
```

### 4.3 查看导入校验

```http
GET /api/v1/projects/{projectId}/datasets/{datasetId}/versions/{versionId}
```

```json
{
  "id": "019b...",
  "status": "DRAFT",
  "caseCount": 408,
  "contentSha256": "abcdef...",
  "validation": {
    "valid": false,
    "errors": [
      {
        "row": 23,
        "caseKey": "A-24",
        "code": "DUPLICATE_CASE_KEY"
      }
    ],
    "warnings": [
      {
        "row": 40,
        "code": "MISSING_EXPECTED_CONTEXT"
      }
    ]
  }
}
```

### 4.4 发布版本

```http
POST /api/v1/projects/{projectId}/datasets/{datasetId}/versions/{versionId}/publish
```

```json
{
  "changeNote": "补充 12 条失败回流样本",
  "reviewerIds": ["usr_..."]
}
```

发布成功后返回 `PUBLISHED` 和不可变 `contentSha256`。若版本已发布，重试相同 `Idempotency-Key` 返回原结果。

### 4.5 列样本

```http
GET /api/v1/projects/{projectId}/datasets/{datasetId}/versions/{versionId}/cases?pageSize=50&cursor=...&caseType=AGENT&tag=support
```

默认脱敏。`includeRaw=true` 需要 `MAINTAINER` 或字段授权。

## 5. Benchmark API

### 5.1 创建 Benchmark

```http
POST /api/v1/projects/{projectId}/benchmarks
```

```json
{
  "name": "support-agent-regression",
  "benchmarkType": "AGENT",
  "visibility": "PRIVATE",
  "description": "客服 Agent 发布前回归"
}
```

### 5.2 创建 BenchmarkVersion

```http
POST /api/v1/projects/{projectId}/benchmarks/{benchmarkId}/versions
```

```json
{
  "datasetVersionId": "dsv_...",
  "selection": {
    "mode": "FILTER",
    "filter": {
      "tagsAny": ["support", "critical"],
      "caseTypes": ["AGENT"]
    }
  },
  "taskProtocol": {
    "type": "AGENT_SIMULATION",
    "maxSteps": 40,
    "environmentRequired": true,
    "allowAlternatePaths": true
  },
  "metricPolicy": {
    "evaluators": [
      {"evaluatorVersionId": "ev_1", "required": true},
      {"evaluatorVersionId": "ev_2", "required": false}
    ],
    "aggregation": "WEIGHTED_MEAN",
    "failOnExecutionError": false
  },
  "trialPolicy": {
    "trialsPerCase": 3,
    "seedPolicy": "HASH_CASE_KEY_AND_TRIAL_INDEX"
  }
}
```

服务端在创建时解析筛选器并冻结 `benchmark_case` 成员。发布后筛选器只保留溯源信息，不再参与运行时成员计算。

### 5.3 对比 BenchmarkVersion

```http
GET /api/v1/projects/{projectId}/benchmarks/{benchmarkId}/versions/{leftVersionId}/diff?against={rightVersionId}
```

返回新增/删除/变更 case、协议差异、EvaluatorVersion 差异和是否可比。

## 6. Target API

### 6.1 创建 Target

```http
POST /api/v1/projects/{projectId}/targets
```

```json
{
  "name": "rag-assistant-prod",
  "targetType": "RAG",
  "adapterName": "http-rag-v1"
}
```

### 6.2 创建 TargetVersion

```http
POST /api/v1/projects/{projectId}/targets/{targetId}/versions
```

```json
{
  "endpoint": "http://rag-demo:8080/query",
  "secretRef": "secret://project/rag-demo/token",
  "modelSnapshot": {
    "generator": "internal/llm-v1",
    "embedding": "bge-m3",
    "reranker": null,
    "vectorIndex": "kb-2026-12-10"
  },
  "adapterConfig": {
    "mode": "END_TO_END",
    "timeoutSeconds": 60,
    "streaming": false,
    "traceMode": "OTLP"
  },
  "capabilities": {
    "cancel": true,
    "tools": false,
    "retrieval": true,
    "trace": true
  }
}
```

密钥只以 `secretRef` 出现。API 返回时再次脱敏。

API 不向 Target 发送完整 TestCase。Target 执行请求只包含 `TargetInput`、TargetVersion 快照和运行时元数据；`EvaluationContext` 仅进入 Evaluator/Judge。目标接入方不能在请求中收到 expected、标准证据或预期环境终态。

### 6.3 连接测试

```http
POST /api/v1/projects/{projectId}/targets/{targetId}/versions/{versionId}/connection-tests
```

```json
{
  "mode": "SMOKE",
  "timeoutSeconds": 15
}
```

响应：

```json
{
  "status": "PASSED",
  "checks": [
    {"name": "dns", "status": "PASSED", "latencyMs": 4},
    {"name": "auth", "status": "PASSED", "latencyMs": 32},
    {"name": "schema", "status": "PASSED"},
    {"name": "trace", "status": "WARNING", "detail": "OTLP unavailable; HTTP trace fallback used"}
  ]
}
```

连接测试不得写入正式 Experiment 或 Score。

## 7. Environment API

```http
POST /api/v1/projects/{projectId}/environments
POST /api/v1/projects/{projectId}/environments/{environmentId}/versions
POST /api/v1/projects/{projectId}/environments/{environmentId}/versions/{versionId}/dry-runs
```

EnvironmentVersion 示例：

```json
{
  "environmentType": "MOCK",
  "runtimeClass": "docker",
  "imageDigest": "sha256:...",
  "networkPolicy": {
    "default": "DENY",
    "allow": [
      {"to": "agent-demo", "port": 8080, "protocol": "HTTP"}
    ]
  },
  "mountPolicy": [
    {"source": "fixture://support-db", "target": "/data", "readOnly": true}
  ],
  "resetProtocol": {
    "type": "SNAPSHOT_RESTORE",
    "snapshotRef": "fixture://support-db/empty"
  },
  "assertionProtocol": {
    "type": "HTTP_JSON",
    "snapshotEndpoint": "/internal/state/snapshot",
    "assertEndpoint": "/internal/state/assert"
  }
}
```

Dry-run 返回环境启动、重置、快照和销毁是否通过，不执行真实业务任务。

## 8. Evaluator 与 Judge API

### 8.1 创建 Evaluator

```http
POST /api/v1/projects/{projectId}/evaluators
```

```json
{
  "name": "agent-tool-argument-correctness",
  "evaluatorType": "RULE",
  "description": "验证工具的必需参数和值域"
}
```

### 8.2 创建 EvaluatorVersion

```json
{
  "appliesTo": ["AGENT"],
  "requiredFields": ["toolCalls", "expected.toolSpecs"],
  "outputSchema": {
    "type": "object",
    "required": ["score", "status", "reason"],
    "properties": {
      "score": {"type": "number", "minimum": 0, "maximum": 1},
      "status": {"enum": ["PASSED", "FAILED", "NOT_APPLICABLE"]},
      "reason": {"type": "string"}
    }
  },
  "config": {
    "strictSchema": true,
    "missingRequiredArgument": "FAILED"
  },
  "implementationRef": "evalhub.evaluators.agent.tool_args:v1",
  "engineName": "evalhub",
  "engineVersion": "0.1.0"
}
```

### 8.3 测试 Evaluator

```http
POST /api/v1/projects/{projectId}/evaluators/{evaluatorId}/versions/{versionId}/test-invocations
```

请求应传入固定 `fixtureId` 或内联最小 ExecutionResult。响应返回完整 Score、错误状态和是否与预期 fixture 一致。

### 8.4 JudgeProvider

```http
POST /api/v1/projects/{projectId}/judge-providers
```

```json
{
  "name": "internal-judge",
  "providerType": "OPENAI_COMPATIBLE",
  "baseUrl": "https://llm-gateway.internal/v1",
  "secretRef": "secret://project/evalhub/judge"
}
```

创建配置版本：

```json
{
  "modelId": "judge-qwen-32b-v2",
  "promptTemplate": "You are an evaluation judge. ...",
  "responseSchema": {
    "type": "object",
    "required": ["verdict", "reason"],
    "additionalProperties": false,
    "properties": {
      "verdict": {"enum": ["pass", "fail", "not_applicable"]},
      "reason": {"type": "string"}
    }
  },
  "generationParams": {
    "temperature": 0,
    "maxTokens": 1024,
    "seed": 42
  },
  "samplingPolicy": {
    "repeats": 1,
    "vote": "MAJORITY"
  }
}
```

## 9. Run API

### 9.1 创建 Run

```http
POST /api/v1/projects/{projectId}/runs
Idempotency-Key: 019a-run-001
```

```json
{
  "name": "rag-v3-golden-regression",
  "experimentId": "exp_...",
  "benchmarkVersionId": "bmv_...",
  "targetVersionId": "tgv_...",
  "environmentVersionId": null,
  "evaluatorVersionIds": ["ev_..."],
  "judgeConfigVersionIds": ["jcv_..."],
  "runConfig": {
    "maxConcurrency": 8,
    "perTargetConcurrency": 8,
    "perJudgeConcurrency": 4,
    "timeoutSeconds": 120,
    "maxRetries": 2,
    "retryBackoff": {"baseMs": 1000, "maxMs": 30000, "jitter": 0.2},
    "maxCost": "50.00",
    "sampleLimit": null,
    "seed": 42
  },
  "tags": ["nightly", "release-candidate"]
}
```

服务端行为：

1. 校验所有资产属于项目且已发布。
2. 校验 Evaluator 所需字段是否由 Benchmark/Execution 提供。
3. 校验 Environment 与 Target/Agent 协议兼容。
4. 生成 `specSnapshot` 和 `specHash`。
5. 创建 Run 与全部 Trial。
6. 返回 `202`，由异步 planner 入队。

若 `evaluatorVersionIds` 省略，使用 BenchmarkVersion 的默认 Evaluator 集合；若显式传入，必须是默认集合的兼容子集或经过 Maintainer 允许的新增版本。服务端不得在不提示的情况下替换为“最新版本”。

响应：

```json
{
  "id": "run_...",
  "status": "QUEUED",
  "specHash": "f43b...",
  "totalTrials": 1224,
  "estimatedCost": "18.42",
  "warnings": [
    {
      "code": "JUDGE_COST_ESTIMATE_PARTIAL",
      "message": "Benchmark includes one judge without historical cost samples"
    }
  ]
}
```

### 9.2 查看 Run

```http
GET /api/v1/projects/{projectId}/runs/{runId}
```

```json
{
  "id": "run_...",
  "status": "RUNNING",
  "specHash": "f43b...",
  "progress": {
    "total": 1224,
    "completed": 450,
    "failed": 3,
    "cancelled": 0,
    "running": 8
  },
  "cost": {
    "estimated": "18.42",
    "actual": "7.31",
    "currency": "CNY"
  },
  "createdAt": "2026-12-10T09:10:00Z",
  "startedAt": "2026-12-10T09:10:03Z"
}
```

### 9.3 取消、暂停、恢复

```http
POST /api/v1/projects/{projectId}/runs/{runId}/cancel
POST /api/v1/projects/{projectId}/runs/{runId}/pause
POST /api/v1/projects/{projectId}/runs/{runId}/resume
```

```json
{
  "reason": "发现数据集版本错误",
  "gracePeriodSeconds": 30
}
```

取消是幂等的。已提交的 ExecutionResult 和 Score 不删除；状态转为 `CANCELLED`，支持取消的 Target 收到取消信号。

### 9.4 重试失败 Trial

```http
POST /api/v1/projects/{projectId}/runs/{runId}/retry-failures
```

```json
{
  "statuses": ["TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"],
  "maxAttempts": 3,
  "onlyTrialIds": ["tr_..."]
}
```

只重试执行失败，不重评分。Judge/Evaluator 错误走 `/rescore`。

### 9.5 重新评分

```http
POST /api/v1/projects/{projectId}/runs/{runId}/rescore
Idempotency-Key: rescore-...
```

```json
{
  "scope": {
    "mode": "SELECTED_TRIALS",
    "trialIds": ["tr_..."]
  },
  "evaluatorVersionIds": ["ev_new_version"],
  "judgeConfigVersionIds": ["jcv_new_version"],
  "createNewExperimentRun": false,
  "reason": "升级 Faithfulness Judge Prompt"
}
```

响应：

```json
{
  "rescoreJobId": "job_...",
  "runId": "run_...",
  "executionResultsReused": 1,
  "newEvaluationResultsExpected": 1
}
```

重评分必须：

- 创建新的 `EvaluationBatch`，不更新旧 Batch。
- 新增 EvaluationResult/Score，不覆盖旧记录。
- 复用 ExecutionResult，Target 调用次数不增加。
- 保存新的 EvaluatorVersion、JudgeConfigVersion 和 config hash。
- 支持按 Batch 查看报告，并通过 `supersedesBatchId` 记录选择关系而非删除历史。

重评分响应还应返回 `batchId` 和配置差异；前端默认显示最新 Batch，但必须允许切回旧 Batch。

### 9.6 查询后台任务

```http
GET /api/v1/projects/{projectId}/jobs/{jobId}
```

```json
{
  "id": "job_...",
  "jobType": "RUN_RESCORE",
  "status": "RUNNING",
  "progress": {"processed": 120, "total": 300},
  "runId": "run_...",
  "createdAt": "2026-12-10T10:00:00Z"
}
```

数据集导入、连接测试、批量重评分和长期导出均返回可查询的 `jobId`；不能只返回一个 Celery task ID。

## 10. Trial 与结果 API

### 10.1 列 Trial

```http
GET /api/v1/projects/{projectId}/runs/{runId}/trials?status=FAILED&sliceKey=critical&pageSize=50
```

```json
{
  "data": [
    {
      "id": "tr_...",
      "caseKey": "A-104",
      "trialIndex": 0,
      "status": "COMPLETED_WITH_ERRORS",
      "reward": null,
      "attemptCount": 2,
      "errorSummary": {
        "execution": 0,
        "evaluator": 1,
        "judge": 0,
        "notApplicable": 2
      }
    }
  ],
  "pagination": {"nextCursor": null, "hasMore": false, "pageSize": 50}
}
```

### 10.2 Trial 详情

```http
GET /api/v1/projects/{projectId}/runs/{runId}/trials/{trialId}
```

```json
{
  "id": "tr_...",
  "case": {
    "caseKey": "A-104",
    "input": {"query": "..."},
    "expected": {"businessState": "refund_created"}
  },
  "attempts": [
    {"attemptNo": 1, "status": "TARGET_FAILED", "errorCode": "TARGET_TIMEOUT"}
  ],
  "executionResult": {
    "id": "ex_...",
    "status": "SUCCEEDED",
    "response": {"answer": "..."},
    "traceId": "..."
  },
  "evaluationResults": [
    {
      "id": "eval_...",
      "evaluatorVersionId": "evv_...",
      "status": "PASSED",
      "scores": [
        {"metricKey": "task_completion", "value": 1, "status": "PASSED"}
      ]
    }
  ]
}
```

### 10.3 获取 Score 证据

```http
GET /api/v1/projects/{projectId}/evaluation-results/{evaluationResultId}/scores/{metricKey}/evidence
```

返回 claim、span、citation、tool call、state diff 和 Judge 原始输出的脱敏视图。

### 10.4 获取 Artifact

```http
POST /api/v1/projects/{projectId}/artifacts/{artifactId}/download-tickets
```

响应短时预签名 URL。服务端先校验项目、字段策略和保留状态；`application/json` 默认在浏览器中不可内联执行。

## 11. Experiment 与对比 API

### 11.1 创建 Experiment

```json
{
  "name": "rag-reranker-ablation",
  "hypothesis": "加入 reranker 后 NDCG@10 提升且答案正确率不下降",
  "baselineRunId": "run_base"
}
```

### 11.2 指标汇总

```http
GET /api/v1/projects/{projectId}/experiments/{experimentId}/summary?baselineRunId=run_base
```

```json
{
  "baselineRunId": "run_base",
  "runs": [
    {
      "runId": "run_new",
      "specHash": "abc...",
      "metrics": {
        "ndcg_at_10": {
          "value": 0.742,
          "delta": 0.061,
          "validCount": 1000,
          "notApplicableCount": 0,
          "errorCount": 0,
          "ci95": [0.711, 0.771]
        },
        "answer_correctness": {
          "value": 0.688,
          "delta": -0.004,
          "validCount": 998,
          "judgeErrorCount": 2
        }
      }
    }
  ],
  "comparability": {
    "comparable": true,
    "differentDimensions": ["targetVersionId", "retrieval.reranker"]
  }
}
```

### 11.3 失败归因

```http
GET /api/v1/projects/{projectId}/runs/{runId}/failure-analysis
```

返回失败类别计数、样例、指标相关性和规则触发，不给出无证据的根因结论。LLM 归因结果标记为 `HYPOTHESIS`，并保存模型/Prompt 版本。

## 12. 人工标注 API

```http
POST /api/v1/projects/{projectId}/annotation-queues
GET  /api/v1/projects/{projectId}/annotation-queues/{queueId}/items
POST /api/v1/projects/{projectId}/annotation-tasks/{taskId}/submit
```

提交：

```json
{
  "label": {
    "taskCompleted": true,
    "policyCompliant": false,
    "reasonCode": "REFUND_LIMIT_BYPASS"
  },
  "reason": "Agent 在未验证订单归属时执行了退款。",
  "confidence": 0.95,
  "evidenceRefs": ["span_...", "tool_..."]
}
```

人工结论创建新的 `human_annotation`，不覆盖自动 Score。

## 13. 事件流

### 13.1 SSE

```http
GET /api/v1/projects/{projectId}/runs/{runId}/events/stream
Accept: text/event-stream
```

事件：

```text
event: run.progress
data: {"completed":451,"failed":3,"total":1224}

event: trial.completed
data: {"trialId":"tr_...","status":"COMPLETED"}

event: run.finished
data: {"status":"COMPLETED_WITH_ERRORS"}
```

### 13.2 Webhook

项目可配置 Webhook URL、事件类型和签名密钥引用。请求包含：

```http
X-EvalHub-Event: run.completed_with_errors
X-EvalHub-Delivery: dlv_...
X-EvalHub-Signature: v1=...
```

Webhook 失败不影响 Run；进入重试和死信队列。响应 must be 2xx within 10 seconds。

## 14. OpenAPI 核心 Schema 片段

```yaml
components:
  schemas:
    RunConfig:
      type: object
      additionalProperties: false
      required: [maxConcurrency, timeoutSeconds]
      properties:
        maxConcurrency:
          type: integer
          minimum: 1
          maximum: 256
        perTargetConcurrency:
          type: integer
          minimum: 1
        perJudgeConcurrency:
          type: integer
          minimum: 1
        timeoutSeconds:
          type: integer
          minimum: 1
          maximum: 86400
        maxRetries:
          type: integer
          minimum: 0
          maximum: 10
        maxCost:
          type: string
          pattern: '^[0-9]+(\.[0-9]{1,8})?$'
        seed:
          type: integer

    CreateRunRequest:
      type: object
      additionalProperties: false
      required: [benchmarkVersionId, targetVersionId, runConfig]
      properties:
        name:
          type: string
          maxLength: 200
        experimentId:
          type: string
          format: uuid
        benchmarkVersionId:
          type: string
          format: uuid
        targetVersionId:
          type: string
          format: uuid
        environmentVersionId:
          type: string
          format: uuid
          nullable: true
        evaluatorVersionIds:
          type: array
          items: {type: string, format: uuid}
          uniqueItems: true
        judgeConfigVersionIds:
          type: array
          items: {type: string, format: uuid}
          uniqueItems: true
        runConfig:
          $ref: '#/components/schemas/RunConfig'
```

## 15. 兼容与弃用

- API 以 additive change 为主；新增字段默认可选。
- 删除/改义字段必须进入弃用周期，并在响应头返回：

```http
Deprecation: true
Sunset: Wed, 31 Mar 2027 00:00:00 GMT
Link: <https://.../migration>; rel="deprecation"
```

- 内部 Worker/Engine 协议独立版本化为 `execution-protocol-v1`、`score-protocol-v1`，不能直接复用 HTTP API 版本。
- OpenAPI 在 CI 中生成和校验，不手写与 Pydantic 模型脱节的 Swagger。

## 16. 待确认事项

1. OIDC Scope 和角色映射是否由公司统一平台下发。
2. 数据字段策略是否需要接入公司 DLP 标签系统。
3. 大文件上传是前端直传对象存储还是经 API 代理。
4. 外部 Engine 是同步返回还是提供轮询/Webhook。
5. 是否需要 GraphQL；按当前资源模型不建议为 MVP 增加第二套查询协议。
6. 事件流是否需要 Kafka；MVP 使用 PostgreSQL 事件表 + SSE 足够。
