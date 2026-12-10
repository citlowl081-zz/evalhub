# 04 数据库 ER 图及表结构

> 状态：第一阶段方案稿  
> 数据库：PostgreSQL 16+  
> ORM/迁移：SQLAlchemy 2.x + Alembic  
> 设计目标：版本不可变、执行与评分分账、Run/Trial 可恢复、项目级数据隔离

## 1. 设计约定

- 主键使用应用侧生成的 UUIDv7，便于时间局部性和分布式 Worker。
- 所有业务时间存 `timestamptz`，数据库默认 `now()`；外部证据时间单独保存来源时间。
- 业务表带 `project_id`，除全局平台表和受控审计表外均按项目过滤。
- 业务 JSON 使用 `jsonb`，但查询/约束常用的字段提升为独立列。
- 发布版本不可更新；修正通过新版本产生。
- 大对象、Trace 全文、原始响应、附件放对象存储；数据库存 `artifact_id`、大小、SHA-256、媒体类型和脱敏状态。
- 硬删除仅用于合规清理；业务记录默认软删除或归档。
- 不使用 `float` 保存金额。模型成本用 `numeric(18,8)`，指标分数用 `double precision` 或 `numeric` 按聚合精度需求选择。
- 所有可重试任务有稳定 `idempotency_key`，唯一约束由数据库兜底。

## 2. 状态枚举

建议使用 PostgreSQL enum 或带 CHECK 的 text。为减少迁移锁，MVP 可采用 `text + CHECK`，应用层用 Python Enum 映射。

```text
asset_status:
  DRAFT | VALIDATING | PUBLISHED | DEPRECATED | ARCHIVED

run_status:
  QUEUED | RUNNING | PAUSING | PAUSED | CANCELLING | CANCELLED
  | COMPLETED | COMPLETED_WITH_ERRORS | FAILED

trial_status:
  PENDING | QUEUED | RUNNING | EXECUTED | EVALUATING
  | COMPLETED | COMPLETED_WITH_ERRORS | FAILED | CANCELLED | TIMED_OUT

attempt_status:
  CREATED | RUNNING | SUCCEEDED | TARGET_FAILED | PLATFORM_FAILED
  | TIMED_OUT | CANCELLED | LOST

evaluation_status:
  PENDING | RUNNING | PASSED | FAILED | NOT_APPLICABLE
  | DATA_MISSING | EVALUATOR_ERROR | JUDGE_ERROR
  | INFRASTRUCTURE_ERROR | CANCELLED | MANUAL_REQUIRED

score_value_type:
  NUMERIC | BOOLEAN | CATEGORICAL | JSON

artifact_kind:
  RAW_RESPONSE | REQUEST | RETRIEVAL | TRACE | TOOL_EVENT | SCREENSHOT
  | LOG | DIFF | STATE_SNAPSHOT | DATASET_FILE | ATTACHMENT | REPORT

annotation_status:
  PENDING | ASSIGNED | COMPLETED | DISPUTED | RESOLVED | SKIPPED
```

## 3. ER 图

```mermaid
erDiagram
    ORGANIZATION ||--o{ PROJECT : owns
    PROJECT ||--o{ PROJECT_MEMBER : grants
    USER_SUBJECT ||--o{ PROJECT_MEMBER : participates

    PROJECT ||--o{ DATASET : contains
    DATASET ||--o{ DATASET_VERSION : versions
    DATASET_VERSION ||--o{ TEST_CASE : contains
    TEST_CASE ||--o{ TEST_CASE_ASSET : references

    PROJECT ||--o{ BENCHMARK : contains
    BENCHMARK ||--o{ BENCHMARK_VERSION : versions
    BENCHMARK_VERSION ||--o{ BENCHMARK_CASE : selects
    TEST_CASE ||--o{ BENCHMARK_CASE : included

    PROJECT ||--o{ TARGET : contains
    TARGET ||--o{ TARGET_VERSION : versions
    PROJECT ||--o{ ENVIRONMENT : contains
    ENVIRONMENT ||--o{ ENVIRONMENT_VERSION : versions

    PROJECT ||--o{ EVALUATOR : contains
    EVALUATOR ||--o{ EVALUATOR_VERSION : versions
    PROJECT ||--o{ JUDGE_PROVIDER : contains
    JUDGE_PROVIDER ||--o{ JUDGE_CONFIG_VERSION : versions

    PROJECT ||--o{ EXPERIMENT : contains
    EXPERIMENT ||--o{ EVALUATION_RUN : groups
    BENCHMARK_VERSION ||--o{ EVALUATION_RUN : benchmark
    TARGET_VERSION ||--o{ EVALUATION_RUN : target
    ENVIRONMENT_VERSION o|--o{ EVALUATION_RUN : environment
    EVALUATION_RUN ||--|| RUN_SPEC_SNAPSHOT : freezes
    EVALUATION_RUN ||--o{ TRIAL : plans

    TEST_CASE ||--o{ TRIAL : instantiates
    TRIAL ||--o{ TRIAL_ATTEMPT : attempts
    TRIAL ||--|| TRIAL_OUTBOX : dispatches
    TRIAL_ATTEMPT ||--o| EXECUTION_RESULT : produces
    EXECUTION_RESULT ||--o{ EVALUATION_BATCH : scored_by
    EVALUATION_BATCH ||--o{ EVALUATION_ATTEMPT : retries
    EVALUATION_BATCH ||--o{ EVALUATION_RESULT : contains
    EXECUTION_RESULT ||--o{ TRACE : traced_by
    EXECUTION_RESULT ||--o{ TOOL_CALL : calls
    TRACE ||--o{ SPAN : contains
    EVALUATOR_VERSION ||--o{ EVALUATION_RESULT : versioned
    JUDGE_CONFIG_VERSION o|--o{ EVALUATION_RESULT : judged_by
    EVALUATION_RESULT ||--o{ SCORE : yields
    TRIAL ||--o{ HUMAN_ANNOTATION : reviewed
    EVALUATION_RUN ||--o{ RUN_EVENT : emits
    EXECUTION_RESULT ||--o{ ARTIFACT : owns
    DATASET_VERSION ||--o{ ARTIFACT : source_file
```

## 4. 组织、项目与权限

### 4.1 `organization`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 组织 ID |
| `slug` | varchar(64) | UNIQUE | 稳定短名 |
| `name` | varchar(200) | NOT NULL | 名称 |
| `status` | varchar(32) | NOT NULL | ACTIVE/SUSPENDED |
| `created_at` | timestamptz | NOT NULL | 创建时间 |
| `updated_at` | timestamptz | NOT NULL | 更新时间 |

### 4.2 `project`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 项目 ID |
| `organization_id` | uuid | FK organization | 组织 |
| `slug` | varchar(64) | UNIQUE(org, slug) | 项目短名 |
| `name` | varchar(200) | NOT NULL | 项目名 |
| `data_class` | varchar(32) | NOT NULL | PUBLIC/INTERNAL/CONFIDENTIAL/RESTRICTED |
| `settings` | jsonb | NOT NULL | 保留期、默认成本上限等 |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 4.3 `user_subject`

不保存公司 SSO 密码，只保存外部身份映射。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 内部用户 ID |
| `issuer` | varchar(255) | UNIQUE(issuer, subject) | OIDC issuer |
| `subject` | varchar(255) | NOT NULL | OIDC subject |
| `display_name` | varchar(200) |  | 显示名 |
| `email_hash` | varchar(128) |  | 可选，避免默认保存明文 |
| `status` | varchar(32) | NOT NULL | ACTIVE/DISABLED |

### 4.4 `project_member`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `project_id` | uuid | PK/FK | 项目 |
| `user_id` | uuid | PK/FK | 用户 |
| `role` | varchar(32) | NOT NULL | OWNER/MAINTAINER/EDITOR/RUNNER/VIEWER/ANNOTATOR |
| `field_policy` | jsonb | NOT NULL | 可选字段级可见性 |
| `created_at` | timestamptz | NOT NULL |  |

## 5. 数据集与样本

### 5.1 `dataset`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | Dataset |
| `project_id` | uuid | FK | 项目 |
| `name` | varchar(200) | UNIQUE(project_id, name) | 名称 |
| `kind` | varchar(32) | NOT NULL | GOLDEN/REGRESSION/FAILURE/PUBLIC/CUSTOM |
| `description` | text |  |  |
| `owner_user_id` | uuid | FK user_subject | 负责人 |
| `labels` | text[] | NOT NULL | 标签 |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 5.2 `dataset_version`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 版本 |
| `dataset_id` | uuid | FK | 所属 Dataset |
| `version_no` | integer | UNIQUE(dataset_id, version_no) > 0 | 单调版本 |
| `status` | varchar(32) | NOT NULL | asset_status |
| `schema_json` | jsonb | NOT NULL | 输入/期望/元数据字段 Schema |
| `content_sha256` | char(64) | NOT NULL | 规范化样本内容哈希 |
| `source_artifact_id` | uuid | FK artifact | 原始 CSV/JSONL/Parquet |
| `case_count` | integer | NOT NULL >= 0 | 样本数 |
| `statistics` | jsonb | NOT NULL | 字段分布/脱敏摘要 |
| `created_by` | uuid | FK user_subject |  |
| `published_at` | timestamptz |  | 发布后不可改 |
| `deprecated_at` | timestamptz |  |  |
| `created_at` | timestamptz | NOT NULL |  |

发布约束：

- `PUBLISHED` 后禁止更新样本和 Schema。
- 任何修订创建新的 `version_no`。
- `content_sha256` 由排序后的 `case_key` + canonical JSON 计算。

### 5.3 `test_case`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 全局样本 ID |
| `dataset_version_id` | uuid | FK | 所属版本 |
| `case_key` | varchar(200) | UNIQUE(dataset_version_id, case_key) | 稳定键 |
| `ordinal` | integer | NOT NULL | 版本内顺序 |
| `case_type` | varchar(32) | NOT NULL | RAG/AGENT/LLM |
| `input_json` | jsonb | NOT NULL | query/messages/attachments |
| `expected_json` | jsonb | NOT NULL DEFAULT '{}' | answer/context/tools/claims |
| `metadata_json` | jsonb | NOT NULL DEFAULT '{}' | 标签、风险、来源 |
| `environment_spec_json` | jsonb | NOT NULL DEFAULT '{}' | Agent 初始环境引用 |
| `assertions_json` | jsonb | NOT NULL DEFAULT '[]' | 确定性规则/断言 |
| `is_enabled` | boolean | NOT NULL DEFAULT true | 版本内启用 |
| `content_hash` | char(64) | NOT NULL | 单样本规范哈希 |
| `created_at` | timestamptz | NOT NULL |  |

### 5.4 `test_case_asset`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `test_case_id` | uuid | PK/FK | 样本 |
| `artifact_id` | uuid | PK/FK | 附件 |
| `role` | varchar(32) | NOT NULL | DOCUMENT/IMAGE/EXPECTED_JSON/MOCK_STATE |
| `ordinal` | integer | NOT NULL | 顺序 |

## 6. Benchmark

### 6.1 `benchmark`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid | FK |  |
| `name` | varchar(200) | UNIQUE(project_id, name) |  |
| `benchmark_type` | varchar(32) | NOT NULL | RAG/AGENT/LLM |
| `visibility` | varchar(32) | NOT NULL | PRIVATE/ORG/PUBLIC |
| `description` | text |  |  |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 6.2 `benchmark_version`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `benchmark_id` | uuid | FK |  |
| `version_no` | integer | UNIQUE(benchmark_id, version_no) |  |
| `status` | varchar(32) | NOT NULL | asset_status |
| `dataset_version_id` | uuid | FK | 主数据集 |
| `selection_json` | jsonb | NOT NULL | 过滤器/显式切片 |
| `task_protocol_json` | jsonb | NOT NULL | RAG/Agent 执行协议 |
| `metric_policy_json` | jsonb | NOT NULL | 指标、阈值、聚合 |
| `trial_policy_json` | jsonb | NOT NULL | 重复次数、种子策略 |
| `content_sha256` | char(64) | NOT NULL | 用例集合/协议/策略哈希 |
| `created_by` | uuid | FK |  |
| `published_at` | timestamptz |  |  |

### 6.3 `benchmark_case`

冻结版本实际包含的样本，而不是在运行时重新执行筛选器。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `benchmark_version_id` | uuid | PK/FK |  |
| `test_case_id` | uuid | PK/FK |  |
| `ordinal` | integer | NOT NULL | 固定顺序 |
| `slice_key` | varchar(200) | NOT NULL | subset/category |
| `weight` | numeric(10,6) | NOT NULL DEFAULT 1 | 聚合权重 |
| `case_overrides_json` | jsonb | NOT NULL DEFAULT '{}' | 版本级覆盖 |

索引：`(benchmark_version_id, slice_key, ordinal)`。

## 7. Target 与 Environment

### 7.1 `target`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid | FK |  |
| `name` | varchar(200) | UNIQUE(project_id, name) |  |
| `target_type` | varchar(32) | NOT NULL | RAG/AGENT/LLM/ENGINE/HUMAN |
| `adapter_name` | varchar(100) | NOT NULL | 注册键 |
| `owner_user_id` | uuid | FK |  |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 7.2 `target_version`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `target_id` | uuid | FK |  |
| `version_no` | integer | UNIQUE(target_id, version_no) |  |
| `status` | varchar(32) | NOT NULL | asset_status |
| `endpoint_ref` | varchar(500) |  | 非密钥 endpoint 或内部服务名 |
| `secret_ref` | varchar(500) |  | 指向 Secret Manager |
| `model_snapshot` | jsonb | NOT NULL | 模型/Prompt/检索参数 |
| `code_revision` | varchar(200) |  | Git/构建号 |
| `image_digest` | varchar(200) |  | 容器 digest |
| `adapter_config_json` | jsonb | NOT NULL | 超时、协议、能力 |
| `capabilities_json` | jsonb | NOT NULL | 流式、工具、Trace、取消等 |
| `config_sha256` | char(64) | NOT NULL |  |
| `published_at` | timestamptz |  |  |

### 7.3 `environment`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid | FK |  |
| `name` | varchar(200) | UNIQUE(project_id, name) |  |
| `environment_type` | varchar(32) | NOT NULL | MOCK/DOCKER/VM/K8S/REMOTE |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 7.4 `environment_version`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `environment_id` | uuid | FK |  |
| `version_no` | integer | UNIQUE(environment_id, version_no) |  |
| `status` | varchar(32) | NOT NULL | asset_status |
| `image_digest` | varchar(200) |  | 容器/VM 镜像 |
| `runtime_class` | varchar(100) |  | runc/runsc/microVM |
| `network_policy_json` | jsonb | NOT NULL | 默认 deny-all |
| `mount_policy_json` | jsonb | NOT NULL | 只读/可写目录 |
| `resource_policy_json` | jsonb | NOT NULL | CPU/内存/PID/时限 |
| `reset_protocol_json` | jsonb | NOT NULL | 初始化/重置/销毁 |
| `assertion_protocol_json` | jsonb | NOT NULL | snapshot/assert |
| `spec_sha256` | char(64) | NOT NULL |  |

## 8. Evaluator 与 Judge

### 8.1 `evaluator`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid |  | 系统内置可为空 |
| `name` | varchar(200) |  |  |
| `evaluator_type` | varchar(32) | NOT NULL | RULE/SCHEMA/RAGAS/DEEPEVAL/JUDGE/RUBRIC/HUMAN/SCRIPT |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 8.2 `evaluator_version`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `evaluator_id` | uuid | FK |  |
| `version_no` | integer | UNIQUE(evaluator_id, version_no) |  |
| `status` | varchar(32) | NOT NULL | asset_status |
| `applies_to` | text[] | NOT NULL | RAG/AGENT/LLM |
| `required_fields` | text[] | NOT NULL | 输入契约 |
| `output_schema_json` | jsonb | NOT NULL | 评分协议 |
| `config_json` | jsonb | NOT NULL | 阈值、指标参数 |
| `implementation_ref` | varchar(300) | NOT NULL | Python module/engine task |
| `engine_name` | varchar(100) |  | RAGAS/DEEPEVAL/... |
| `engine_version` | varchar(100) |  | 固定版本 |
| `implementation_digest` | varchar(200) |  | wheel/image digest |
| `judge_config_version_id` | uuid | FK | 可空 |
| `config_sha256` | char(64) | NOT NULL |  |
| `published_at` | timestamptz |  |  |

### 8.3 `judge_provider`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid |  | 系统级可空 |
| `name` | varchar(200) |  |  |
| `provider_type` | varchar(32) | NOT NULL | OPENAI_COMPATIBLE/MANUAL_ENDPOINT |
| `base_url` | varchar(500) | NOT NULL | 非密钥 |
| `secret_ref` | varchar(500) | NOT NULL | 密钥引用 |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 8.4 `judge_config_version`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `judge_provider_id` | uuid | FK |  |
| `version_no` | integer | UNIQUE(judge_provider_id, version_no) |  |
| `status` | varchar(32) | NOT NULL | asset_status |
| `model_id` | varchar(200) | NOT NULL | 内网模型名 |
| `prompt_template` | text | NOT NULL | 完整 Prompt 快照 |
| `response_schema_json` | jsonb | NOT NULL | JSON Schema/Pydantic 结构 |
| `generation_params` | jsonb | NOT NULL | temperature、max_tokens 等 |
| `retry_policy` | jsonb | NOT NULL | 超时与重试 |
| `sampling_policy` | jsonb | NOT NULL | 次数、投票、位置交换 |
| `prompt_sha256` | char(64) | NOT NULL |  |
| `config_sha256` | char(64) | NOT NULL |  |

## 9. Experiment 与 Run

### 9.1 `experiment`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid | FK |  |
| `name` | varchar(200) | NOT NULL |  |
| `hypothesis` | text |  | 对比假设 |
| `baseline_run_id` | uuid | FK evaluation_run | 可空 |
| `tags` | text[] |  |  |
| `created_by` | uuid | FK |  |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 9.2 `evaluation_run`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid | FK |  |
| `experiment_id` | uuid | FK | 可空 |
| `name` | varchar(200) | NOT NULL |  |
| `status` | varchar(32) | NOT NULL | run_status |
| `benchmark_version_id` | uuid | FK |  |
| `target_version_id` | uuid | FK |  |
| `environment_version_id` | uuid | FK NULL | Agent |
| `spec_snapshot_id` | uuid | FK UNIQUE |  |
| `spec_hash` | char(64) | NOT NULL | canonical manifest |
| `total_trials` | integer | NOT NULL |  |
| `success_trials` | integer | NOT NULL DEFAULT 0 |  |
| `error_trials` | integer | NOT NULL DEFAULT 0 |  |
| `cancelled_trials` | integer | NOT NULL DEFAULT 0 |  |
| `estimated_cost` | numeric(18,8) |  |  |
| `actual_cost` | numeric(18,8) |  |  |
| `created_by` | uuid | FK |  |
| `started_at/finished_at` | timestamptz |  |  |
| `cancelled_at` | timestamptz |  |  |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 9.3 `run_spec_snapshot`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `canonical_json` | jsonb | NOT NULL | 完整 manifest |
| `canonical_sha256` | char(64) | NOT NULL |  |
| `secret_refs_json` | jsonb | NOT NULL | 只存引用/版本号 |
| `engine_versions_json` | jsonb | NOT NULL | 引擎包/镜像 |
| `created_at` | timestamptz | NOT NULL |  |

### 9.4 `trial`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `run_id` | uuid | FK |  |
| `test_case_id` | uuid | FK |  |
| `case_key` | varchar(200) | NOT NULL | 快照键 |
| `trial_index` | integer | NOT NULL | 0..n-1 |
| `seed` | bigint | NOT NULL | 冻结随机种子 |
| `slice_key` | varchar(200) | NOT NULL |  |
| `status` | varchar(32) | NOT NULL | trial_status |
| `active_attempt_id` | uuid | FK trial_attempt |  |
| `final_execution_result_id` | uuid | FK execution_result |  |
| `final_reward` | double precision |  | 聚合后 0..1 或 NULL |
| `error_code` | varchar(100) |  |  |
| `started_at/finished_at` | timestamptz |  |  |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

唯一约束：`UNIQUE(run_id, case_key, trial_index)`。

### 9.5 `trial_attempt`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `trial_id` | uuid | FK |  |
| `attempt_no` | integer | UNIQUE(trial_id, attempt_no) |  |
| `status` | varchar(32) | NOT NULL | attempt_status |
| `worker_id` | varchar(200) |  | 执行 Worker |
| `lease_token` | uuid |  | 租约令牌 |
| `fencing_token` | bigint | NOT NULL | 单调 fencing 值 |
| `lease_expires_at` | timestamptz |  |  |
| `idempotency_key` | varchar(200) | UNIQUE | 重试幂等 |
| `queue_name` | varchar(100) |  |  |
| `celery_task_id` | varchar(200) |  | 仅用于关联 |
| `started_at/finished_at` | timestamptz |  |  |
| `error_class` | varchar(64) |  | EXECUTION/JUDGE/INFRA |
| `error_code` | varchar(100) |  |  |
| `error_detail` | text |  | 可脱敏 |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

认领必须在单事务中完成：`SELECT ... FOR UPDATE SKIP LOCKED` 选中 PENDING Trial，递增 Trial 最大 Attempt 号和 fencing token，写入 Attempt，再把 Trial 改为 RUNNING。Attempt 不得先于 Lease 创建。Worker 提交 ExecutionResult/EvaluationResult 时必须同时匹配 `lease_token` 和 `fencing_token`，否则拒绝旧 Worker 的迟到提交。

### 9.6 `trial_outbox`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `trial_id` | uuid | UNIQUE | 一个 Trial 当前只保留一条待投递记录 |
| `queue_name` | varchar(100) | NOT NULL |  |
| `status` | varchar(32) | NOT NULL | READY/DISPATCHED/DONE/DEAD |
| `available_at` | timestamptz | NOT NULL | 延迟重试 |
| `attempt_count` | integer | NOT NULL DEFAULT 0 | Dispatcher 投递次数 |
| `last_error` | text |  | 不含密钥 |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

Trial 与 Outbox 在同一数据库事务提交。Dispatcher 投递失败不影响 Trial 持久化；Recovery Scanner 根据 `READY` 和超时状态补偿。队列重复投递由原子认领消解。

## 10. 执行结果、Trace 与 Tool

### 10.1 `execution_result`

每次已成功进入 Target 的执行最多一条正式结果。失败但已有部分证据的 Attempt 可保存 `partial` 结果。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `attempt_id` | uuid | UNIQUE FK trial_attempt |  |
| `execution_status` | varchar(32) | NOT NULL | SUCCEEDED/PARTIAL/ERROR/TIMED_OUT |
| `request_json` | jsonb | NOT NULL | 规范化请求 |
| `response_json` | jsonb |  | LLM 最终回答/业务响应 |
| `retrieval_json` | jsonb |  | 实际检索上下文、排序和分数 |
| `tool_summary_json` | jsonb |  | 调用数量、错误、工具统计 |
| `environment_snapshot_json` | jsonb |  | 终态摘要/hash |
| `usage_json` | jsonb | NOT NULL DEFAULT '{}' | tokens/cost/model usage |
| `latency_ms` | integer |  | 总耗时 |
| `trace_id` | varchar(64) |  | 主要 Trace |
| `raw_response_artifact_id` | uuid | FK artifact | 原始响应 |
| `content_sha256` | char(64) | NOT NULL | canonical hash |
| `recorded_at` | timestamptz | NOT NULL | 结果生成时间 |
| `created_at` | timestamptz | NOT NULL |  |

### 10.2 `trace`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 内部 Trace ID |
| `execution_result_id` | uuid | FK |  |
| `external_trace_id` | varchar(64) |  | OTel/外部平台 ID |
| `trace_schema` | varchar(32) | NOT NULL | OTEL/OPENINFERENCE/CUSTOM |
| `started_at/ended_at` | timestamptz | NOT NULL |  |
| `status` | varchar(32) | NOT NULL | OK/ERROR/CANCELLED |
| `root_span_name` | varchar(300) |  |  |
| `artifact_id` | uuid | FK artifact | 完整 Trace JSON |
| `attributes_json` | jsonb | NOT NULL DEFAULT '{}' | 可检索摘要 |

索引：`(execution_result_id)`、`(external_trace_id)`、`GIN(attributes_json)`。

### 10.3 `span`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `trace_id` | uuid | FK |  |
| `parent_span_id` | uuid | FK span |  |
| `span_type` | varchar(32) | NOT NULL | LLM/TOOL/RETRIEVER/AGENT/DB/HTTP |
| `name` | varchar(300) | NOT NULL |  |
| `started_at/ended_at` | timestamptz |  |  |
| `status` | varchar(32) | NOT NULL |  |
| `input_artifact_id` | uuid | FK artifact | 大输入 |
| `output_artifact_id` | uuid | FK artifact | 大输出 |
| `attributes_json` | jsonb | NOT NULL DEFAULT '{}' | 可检索字段 |
| `usage_json` | jsonb | NOT NULL DEFAULT '{}' | token/cost |

### 10.4 `tool_call`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `execution_result_id` | uuid | FK |  |
| `span_id` | uuid | FK span | 可空 |
| `sequence_no` | integer | NOT NULL | 轨迹顺序 |
| `tool_name` | varchar(200) | NOT NULL |  |
| `tool_version` | varchar(100) |  |  |
| `arguments_json` | jsonb | NOT NULL | 参数 |
| `result_json` | jsonb |  | 结果/摘要 |
| `status` | varchar(32) | NOT NULL | OK/ERROR/DENIED/TIMEOUT |
| `side_effect_class` | varchar(32) | NOT NULL | READ/WRITE/EXTERNAL |
| `latency_ms` | integer |  |  |
| `error_code` | varchar(100) |  |  |
| `arguments_artifact_id` | uuid | FK artifact | 大参数 |
| `result_artifact_id` | uuid | FK artifact | 大结果 |

唯一约束：`UNIQUE(execution_result_id, sequence_no)`。

## 11. EvaluationBatch、EvaluationResult 与 Score

### 11.1 `evaluation_batch`

一条 EvaluationBatch 表示“同一 ExecutionResult 上的一次正式评分批次”。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `execution_result_id` | uuid | FK | 原始执行 |
| `trial_id` | uuid | FK |  |
| `status` | varchar(32) | NOT NULL | COMPLETED/PARTIAL/INCOMPLETE/FAILED/CANCELLED |
| `evaluator_version_ids` | uuid[] | NOT NULL | 评分批次冻结集合 |
| `judge_config_version_ids` | uuid[] | NOT NULL DEFAULT '{}' | Judge 集合 |
| `is_official` | boolean | NOT NULL DEFAULT true | 是否作为新建 Run 的正式批次 |
| `supersedes_batch_id` | uuid | FK evaluation_batch | 可空，不修改旧批次 |
| `config_sha256` | char(64) | NOT NULL | 评分配置快照哈希 |
| `created_at` | timestamptz | NOT NULL |  |
| `finished_at` | timestamptz |  |  |

约束：同一 ExecutionResult 可以有多个 Batch；旧 Batch 不得被重新评分流程更新。`supersedes_batch_id` 仅表示 UI/报告选择关系。

### 11.2 `evaluation_attempt`

一次 Evaluator/Judge 调用的基础设施尝试。Retry 产生新 Attempt，不覆盖旧 Attempt。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `evaluation_batch_id` | uuid | FK |  |
| `evaluator_version_id` | uuid | FK |  |
| `attempt_no` | integer | UNIQUE(evaluation_batch_id, evaluator_version_id, attempt_no) |  |
| `status` | varchar(32) | NOT NULL | RUNNING/SUCCEEDED/ERROR/TIMEOUT/CANCELLED |
| `error_class` | varchar(64) |  |  |
| `error_code` | varchar(100) |  |  |
| `error_detail` | text |  | 可脱敏 |
| `started_at/finished_at` | timestamptz |  |  |
| `created_at` | timestamptz | NOT NULL |  |

### 11.3 `evaluation_result`

一条 EvaluationResult 表示“一个 EvaluatorVersion 对一条 ExecutionResult/Trace 的一次评分执行”。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `evaluation_batch_id` | uuid | FK evaluation_batch | 评分批次 |
| `evaluation_attempt_id` | uuid | FK evaluation_attempt NULL | 最终有效/失败尝试 |
| `execution_result_id` | uuid | FK | 原始执行 |
| `evaluator_version_id` | uuid | FK |  |
| `judge_config_version_id` | uuid | FK NULL |  |
| `attempt_no` | integer | NOT NULL >= 1 | Judge/Evaluator 重试批 |
| `status` | varchar(32) | NOT NULL | evaluation_status |
| `applicable` | boolean | NOT NULL | 是否适用 |
| `error_class` | varchar(64) |  |  |
| `error_code` | varchar(100) |  |  |
| `error_detail` | text |  |  |
| `reason` | text |  | 汇总理由 |
| `judge_trace_id` | varchar(64) |  | 裁判调用 Trace |
| `usage_json` | jsonb | NOT NULL DEFAULT '{}' | Judge 成本 |
| `input_artifact_id` | uuid | FK artifact | 评分输入快照 |
| `output_artifact_id` | uuid | FK artifact | 原始 Evaluator 输出 |
| `started_at/finished_at` | timestamptz |  |  |
| `created_at` | timestamptz | NOT NULL |  |

唯一约束：`UNIQUE NULLS NOT DISTINCT (evaluation_batch_id, evaluator_version_id, judge_config_version_id, attempt_no)`。无 Judge 的评分结果也必须只创建一次；PostgreSQL 15+ 可用 `NULLS NOT DISTINCT`，低版本需用表达式唯一索引替代。

重新评分不会覆盖旧记录，而是插入新的 EvaluationResult 批次。

### 11.4 `score`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `evaluation_result_id` | uuid | FK |  |
| `metric_key` | varchar(200) | UNIQUE(evaluation_result_id, metric_key) | 稳定指标键 |
| `metric_name` | varchar(200) | NOT NULL | 展示名 |
| `value_type` | varchar(32) | NOT NULL | score_value_type |
| `numeric_value` | double precision |  | 数值 |
| `boolean_value` | boolean |  | 布尔 |
| `categorical_value` | varchar(200) |  | 分类 |
| `json_value` | jsonb |  | 结构化 |
| `normalized_value` | double precision |  | 0..1，可空 |
| `status` | varchar(32) | NOT NULL | evaluation_status |
| `threshold_op` | varchar(8) |  | GTE/LTE/EQ |
| `threshold_value` | double precision |  |  |
| `weight` | numeric(10,6) | NOT NULL DEFAULT 1 | 聚合权重 |
| `is_required` | boolean | NOT NULL DEFAULT false | 缺失是否阻断 |
| `reason` | text |  |  |
| `evidence_json` | jsonb | NOT NULL DEFAULT '{}' | claim/span/citation 引用 |
| `created_at` | timestamptz | NOT NULL |  |

CHECK：不同 `value_type` 至少有一个对应 value 非空，除非状态不是有效评分。

### 11.5 `human_annotation`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `trial_id` | uuid | FK |  |
| `execution_result_id` | uuid | FK |  |
| `rubric_version_id` | uuid | FK evaluator_version |  |
| `annotator_user_id` | uuid | FK |  |
| `status` | varchar(32) | NOT NULL | annotation_status |
| `label_json` | jsonb | NOT NULL | 人工结论 |
| `reason` | text |  |  |
| `started_at/completed_at` | timestamptz |  |  |
| `supersedes_id` | uuid | FK human_annotation | 修订 |
| `created_at` | timestamptz | NOT NULL |  |

人工结论追加记录，不修改原 Score；可在查询层选择“人工优先”视图，但必须显示两套结论。

## 12. 后台任务、事件、审计与 Artifact

### 12.1 `background_job`

用于数据集导入、校验、连接测试、批量重评分、归因和导出等长任务。

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | Job ID |
| `project_id` | uuid | FK |  |
| `run_id` | uuid | FK NULL | 关联 Run |
| `job_type` | varchar(64) | NOT NULL | DATASET_IMPORT/RUN_RESCORE/EXPORT/... |
| `status` | varchar(32) | NOT NULL | QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED |
| `idempotency_key` | varchar(200) | UNIQUE(project_id, idempotency_key) | HTTP 重试 |
| `request_json` | jsonb | NOT NULL | 不含明文密钥 |
| `progress_json` | jsonb | NOT NULL DEFAULT '{}' | 进度/已处理数 |
| `result_json` | jsonb |  | 小型结果；大结果进 Artifact |
| `error_json` | jsonb |  | 结构化错误 |
| `celery_task_id` | varchar(200) |  | 仅关联 |
| `created_by` | uuid | FK user_subject |  |
| `started_at/finished_at` | timestamptz |  |  |
| `created_at/updated_at` | timestamptz | NOT NULL |  |

### 12.2 `run_event`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | bigserial | PK | 高吞吐追加 |
| `run_id` | uuid | FK |  |
| `trial_id` | uuid | FK NULL |  |
| `event_type` | varchar(100) | NOT NULL | run.started/trial.failed/... |
| `severity` | varchar(16) | NOT NULL | INFO/WARN/ERROR |
| `payload_json` | jsonb | NOT NULL | 脱敏事件 |
| `trace_id` | varchar(64) |  |  |
| `created_at` | timestamptz | NOT NULL |  |

索引：`(run_id, created_at)`、`(trial_id, created_at)`。按时间分区可选。

### 12.3 `upload_session`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK | 上传会话 |
| `project_id` | uuid | FK |  |
| `dataset_id` | uuid | FK NULL | 数据集导入 |
| `expected_sha256` | char(64) | NOT NULL | 客户端声明哈希 |
| `expected_size_bytes` | bigint | NOT NULL | 大小 |
| `media_type` | varchar(200) | NOT NULL |  |
| `object_key` | varchar(1000) | NOT NULL | 临时对象 |
| `status` | varchar(32) | NOT NULL | CREATED/UPLOADED/VERIFIED/EXPIRED |
| `expires_at` | timestamptz | NOT NULL | 预签名过期 |
| `created_by` | uuid | FK user_subject |  |
| `created_at` | timestamptz | NOT NULL |  |

### 12.4 `artifact`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | uuid | PK |  |
| `project_id` | uuid | FK |  |
| `kind` | varchar(32) | NOT NULL | artifact_kind |
| `object_key` | varchar(1000) | NOT NULL | 对象存储键 |
| `media_type` | varchar(200) | NOT NULL |  |
| `size_bytes` | bigint | NOT NULL >= 0 |  |
| `sha256` | char(64) | NOT NULL | 内容哈希 |
| `encryption_key_ref` | varchar(300) |  | KMS/密钥版本 |
| `is_redacted` | boolean | NOT NULL DEFAULT false |  |
| `retention_class` | varchar(32) | NOT NULL |  |
| `expires_at` | timestamptz |  |  |
| `created_at` | timestamptz | NOT NULL |  |

唯一约束：`UNIQUE(project_id, sha256, kind)` 可避免相同内容重复存储；若业务要求对象级隔离，则保留多键并共享 blob。

### 12.5 `audit_event`

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | bigserial | PK |  |
| `organization_id` | uuid | NOT NULL |  |
| `project_id` | uuid |  |  |
| `actor_type` | varchar(32) | NOT NULL | USER/SERVICE/SYSTEM |
| `actor_id` | varchar(200) | NOT NULL |  |
| `action` | varchar(100) | NOT NULL | dataset.publish/run.cancel/... |
| `resource_type` | varchar(100) | NOT NULL |  |
| `resource_id` | varchar(200) | NOT NULL |  |
| `before_hash` | char(64) |  |  |
| `after_hash` | char(64) |  |  |
| `request_id` | varchar(100) |  |  |
| `ip_hash` | varchar(128) |  | 隐私处理 |
| `metadata_json` | jsonb | NOT NULL DEFAULT '{}' | 不含敏感正文 |
| `created_at` | timestamptz | NOT NULL |  |

审计表只追加。生产环境应同步到 SIEM 或 WORM 存储。

## 13. 关键索引与约束

1. `trial(status, created_at)` 用于调度补偿。
2. `trial_attempt(lease_expires_at)` 用于回收丢失租约。
3. `evaluation_run(project_id, created_at DESC)`。
4. `execution_result(trace_id)` 和 `trace(external_trace_id)`。
5. `score(metric_key, status)`；跨 Run 分析建议另建读模型/物化视图。
6. `artifact(expires_at)` 用于清理任务。
7. `run_event(run_id, id)` 用于增量流。
8. 分区候选：`run_event`、`span`、`tool_call`、`audit_event`；MVP 数据量不大可先不分区。

数据库级保护：

- 已发布版本表建立 `BEFORE UPDATE/DELETE` 触发器，拒绝直接修改核心内容。
- `trial_attempt.idempotency_key` 唯一。
- `evaluation_result` 允许多个评分批次，但同一批次唯一。
- 任何 `Score` 必须关联已有 `EvaluationResult`。
- 任何 `ExecutionResult` 必须关联成功/失败 Attempt，不能孤立创建。

## 14. 数据隔离与权限

MVP 在应用层强制项目过滤，并启用 PostgreSQL Row-Level Security 作为第二道防线：

- 请求上下文注入 `project_id` 和角色。
- `dataset`、`benchmark`、`target`、`run` 等表启用 RLS。
- Service Worker 使用限定到 Run 的短期数据库身份或服务账号，不拥有跨项目全表权限。
- 标注员只能读取被分配 Trial 的脱敏视图。
- 对象存储采用短期预签名 URL，URL 绑定项目/对象和有效期。

## 15. 保留与删除

| 数据 | 默认保留 | 说明 |
|---|---|---|
| 发布资产版本 | 长期 | 历史 Run 依赖 |
| Run/Trial 元数据 | 2 年，可配置 | 合规与对比 |
| ExecutionResult 正文 | 180 天，可配置 | 可依据数据分类缩短 |
| Trace 原件 | 90-180 天 | 保留摘要和哈希 |
| Artifact | 按 `retention_class` | 到期异步清理 |
| 审计 | 至少 1 年，按公司政策 | 不随业务删除 |
| 人工标注 | 与评测证据同生命周期 | 需保留修订链 |

删除申请必须处理“证据最小保留”和“用户删除权”的冲突；建议对原始敏感内容删除并保留不可逆哈希、状态和审计元数据。

## 16. 待确认事项

1. 公司是否已有统一身份和项目模型，能否复用。
2. PostgreSQL 版本、HA 方式和 RLS 运维能力。
3. 对象存储是否已有 MinIO/S3；是否需要客户自管密钥。
4. 原始响应和 Trace 的法定/业务保留期。
5. 是否需要跨项目共享公开 Benchmark，以及共享时的 RLS 例外。
6. 分数精度和成本币种/汇率策略。
7. 是否允许业务代码扩展数据库 Schema；原则应禁止，扩展数据放 JSONB 或插件表。
