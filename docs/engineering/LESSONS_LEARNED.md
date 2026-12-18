# EvalHub Lessons Learned

> 只记录可在代码、测试或历史文档中核实的长期问题。每条必须有根因和防复发规则。

## LL-036 默认零与实测零不能混用

- Phase 4 P4-F02：默认 0、`or 0`、按配置路径标记已采集，以及用正数判断存在性，分别制造虚假零和丢失真实零。序列化后无法靠字段是否出现恢复旧记录的意图。
- 防复发：按字段保存 null；空列表需要采集证据；仅在有观测时计算统计量；旧格式保留原哈希验证规则。不要把 LLM 调用时长之和当目标延迟。兼容规则应结合旧记录来源，不可只依据缺失标志猜测；Runner 仅在标志为 None 时推断采集，不得覆盖采集方显式 false。
- 回归：`test_telemetry_only_counts_observed_values`、`test_agent_telemetry_round_trip`、`test_execution_hash_remains_compatible_with_phase2_payload`、`test_legacy_http_empty_mapping_is_unknown_and_immutable`、`test_agent_repeated_trials_report_observed_stability`、`AgentTelemetry.test.tsx`。F-02 为 NEEDS FIX；P4-F02-FIX-01 状态 READY_FOR_REVIEW。

## LL-001 Claim 时误锁共享 Run 行

- 发生阶段：Phase 1B。
- 问题描述：并发认领不同 Trial 时，一个 Worker 的 Claim 被 `SKIP LOCKED` 跳过，只能等待 orphan recovery。
- 复现方式：加锁共享 `evaluation_runs` 行后，从另一连接认领未锁定 Trial；错误实现返回 `None`。
- 根本原因：`SELECT ... JOIN evaluation_runs ... FOR UPDATE` 默认同时锁定 Trial 和 Run 行。
- 修复方法：改为 `FOR UPDATE OF trials SKIP LOCKED`。
- 涉及文件：`src/evalhub/persistence/postgres.py`。
- 回归测试：`test_claim_does_not_skip_when_sibling_run_row_is_locked`。
- 防复发规则：带 JOIN 的认领查询必须显式声明锁定的表。
- 当前状态：已解决。

## LL-002 Summary 先查后插导致并发主键冲突

- 发生阶段：Phase 1B。
- 问题描述：多个 Worker 同时 finalize 最后几个 Trial 时，一个任务因 `run_summaries` 主键冲突失败。
- 复现方式：多个 Worker 并发保存同一 RunSummary。
- 根本原因：`save_summary` 使用“先查询是否存在，再插入/更新”的竞态写法。
- 修复方法：改为 PostgreSQL `INSERT ... ON CONFLICT DO UPDATE`。
- 涉及文件：`src/evalhub/persistence/postgres.py`。
- 回归测试：`test_concurrent_run_summary_save_is_idempotent`。
- 防复发规则：多 Worker 可能同时写入的聚合结果必须使用原子 Upsert 或显式行锁。
- 当前状态：已解决。

## LL-003 TargetVersion 扩大全局 Host Allowlist

- 发生阶段：Phase 1B。
- 问题描述：TargetVersion 自带 `allowed_hosts` 可覆盖环境全局允许清单。
- 复现方式：全局允许 A Host，Target 配置声明 B Host；旧逻辑使用 B Host。
- 根本原因：配置合并逻辑采用“Target 配置存在就替换全局值”。
- 修复方法：`effective_allowed_hosts()` 将全局清单设为不可扩张上界。
- 涉及文件：`src/evalhub/adapters/http.py`、Services、Worker factory。
- 回归测试：`test_target_hosts_can_only_narrow_the_global_allowlist`。
- 防复发规则：安全允许清单只能由更受信任层级扩张，业务配置只能收窄。
- 当前状态：已解决。

## LL-004 Target/Judge 配置写入明文密钥

- 发生阶段：Phase 1B。
- 问题描述：配置 Schema 接受任意字典，可能把 API Key/Authorization 写入数据库和 Snapshot。
- 复现方式：提交 `adapterConfig.api_key` 或 `generationParams.api_key`。
- 根本原因：缺少结构化 SecretRef 边界校验。
- 修复方法：递归拒绝常见明文密钥字段，允许 `*_ref`/`*Ref`。
- 涉及文件：`src/evalhub/secrets.py`、`src/evalhub/services/evalhub.py`。
- 回归测试：`test_inline_secrets_are_rejected_but_secret_refs_are_allowed`。
- 防复发规则：所有模型/HTTP 配置写入前执行统一敏感字段校验。
- 当前状态：已解决，非穷举 DLP 仍需生产 Secret Manager。

## LL-005 已完成 Run 可以被取消

- 发生阶段：Phase 1B。
- 问题描述：`cancel_run` 无条件将 Run 改为 `CANCELLED`，可覆盖完成状态。
- 复现方式：将 Run 标记为 `COMPLETED` 后调用 cancel API。
- 根本原因：缺少终止状态条件更新和状态冲突错误。
- 修复方法：仅 QUEUED/RUNNING 可取消；终止状态返回 409；CANCELLED 幂等。
- 涉及文件：PostgreSQL/InMemory Repository、API Route。
- 回归测试：API 完成态取消测试。
- 防复发规则：状态机写入必须校验当前状态，终止状态默认不可回退。
- 当前状态：已解决。

## LL-006 EvaluatorVersion 缺少 required_fields

- 发生阶段：Phase 1B。
- 问题描述：评测器无法声明所需输入字段，兼容性检查只能依赖名称和自定义 config。
- 复现方式：查询内置 Evaluator API，旧结果没有 `requiredFields`。
- 根本原因：领域模型和数据库 Schema 未落实评测器输入契约。
- 修复方法：新增 `required_fields` 领域字段、数据库列、内置声明和迁移回填。
- 涉及文件：Domain、Persistence、Worker factory、Migration `c4a1d2e8f903`。
- 回归测试：Evaluator API requiredFields 测试。
- 防复发规则：新增 Evaluator 必须同时声明适用类型、能力、所需字段和错误映射。
- 当前状态：已解决。

## LL-007 未知评分批次对比返回错误

- 发生阶段：Phase 1B。
- 问题描述：`compare-batches` 对未知批次返回 500，`sample-diff` 返回空列表。
- 复现方式：请求不存在的 left/right batch ID。
- 根本原因：Route/Service 未把 Repository 缺失错误映射为统一 404。
- 修复方法：路由使用 `_not_found`，sample diff 先验证两个 Batch 存在。
- 涉及文件：`src/evalhub/api/routes.py`、`src/evalhub/services/evalhub.py`。
- 回归测试：`test_experiment_batch_endpoints_return_404_for_unknown_batch`。
- 防复发规则：资源型 API 不得把缺失资源伪装为成功空结果。
- 当前状态：已解决。

## LL-008 Judge 连接测试 API 缺失

- 发生阶段：Phase 1B。
- 问题描述：可创建 JudgeConfig，但无法独立验证 Base URL、SecretRef 和结构化输出。
- 复现方式：创建 JudgeConfig 后没有连接测试端点。
- 根本原因：Phase 1B 首版只完成 Provider 和单测替身，没有补齐服务端验证入口。
- 修复方法：新增 `POST /judge-configs/{id}/connection-tests`；未配置返回 `NOT_CONFIGURED`。
- 涉及文件：Services、API Route、Judge tests。
- 回归测试：`test_judge_connection_reports_not_configured` 和 API 测试。
- 防复发规则：外部模型配置必须提供不产生正式 Score 的独立连通性验证。
- 当前状态：已解决；真实模型连接仍 BLOCKED。

## LL-009 ExecutionResult、Trace、Span 同事务顺序错误

- 发生阶段：Phase 2。
- 问题描述：40 Trial E2E 中 Trace/Span 外键失败，Run 无法完成。
- 复现方式：在同一事务中同时写入 ExecutionResult、Trace 和 Span，不显式 flush 父行。
- 根本原因：SQLAlchemy 未保证跨表插入顺序满足外键依赖。
- 修复方法：在 ExecutionResult、Trace、Span 之间显式 `session.flush()`。
- 涉及文件：`src/evalhub/persistence/postgres.py`。
- 回归测试：PostgreSQL execution commit 测试断言 Trace Span 可回读。
- 防复发规则：同一事务内存在多级数据库外键时，必须显式控制父行写入顺序。
- 当前状态：已解决。

## LL-010 黄金候选 Case ID 跨项目碰撞

- 发生阶段：Phase 2。
- 问题描述：重复导入同一候选黄金集时，不同项目得到相同 Case ID。
- 复现方式：同一 JSONL 导入两个项目并比较 TestCase ID。
- 根本原因：导入逻辑只按 Case Key 生成 ID，未包含 Project/DatasetVersion 作用域。
- 修复方法：使用 `uuid5(project, dataset, version, caseKey)` 派生稳定 ID。
- 涉及文件：导入服务与候选数据集脚本。
- 回归测试：`tests/contract/test_rag_candidate_dataset.py`。
- 防复发规则：可导出资产的稳定 ID 必须包含租户和资产版本作用域。
- 当前状态：已解决。

## LL-011 NOT_APPLICABLE 被误计为 Run Incomplete

- 发生阶段：Phase 2。
- 问题描述：无答案 RAG 样本的指标不适用，导致 Run 被错误标记为 incomplete。
- 复现方式：仅返回 `NOT_APPLICABLE` 的 Trial 聚合后检查 Run Summary。
- 根本原因：Aggregator 把不适用与数据缺失、评分错误合并统计。
- 修复方法：`NOT_APPLICABLE` 不计入 incomplete，但保留数量。
- 涉及文件：`src/evalhub/aggregators/default.py`。
- 回归测试：`test_not_applicable_only_does_not_make_run_incomplete`。
- 防复发规则：不适用、缺失、错误和零分必须分开聚合。
- 当前状态：已解决。

## LL-012 ProviderVersion 哈希依赖 Set 遍历顺序

- 发生阶段：Phase 2。
- 问题描述：API 进程保存的 ModelProviderVersion 在 Worker 进程读取时 hash mismatch。
- 复现方式：使用不同 `PYTHONHASHSEED` 创建含多个 allowed hosts/capabilities 的 ProviderVersion。
- 根本原因：直接对 `model_dump` 结果哈希，集合序列顺序受进程 Hash Seed 影响。
- 修复方法：哈希使用 snake_case payload，并对 allowed hosts 和 capabilities 排序。
- 涉及文件：`src/evalhub/domain/models.py`。
- 回归测试：`test_model_provider_hash_is_stable_across_python_hash_seeds`。
- 防复发规则：冻结配置哈希前必须递归规范化集合与 JSON 键顺序。
- 当前状态：已解决。

## LL-013 重复评分并发创建 MAIN Batch

- 发生阶段：Phase 2。
- 问题描述：旧 Worker 与 lease recovery 产生的 `SCORE_EXISTING` 同时处理同一 Trial，出现 `trial already has a MAIN evaluation batch`，随后旧 Claim 再次重试触发 `LeaseError`。
- 复现方式：让同一 Trial 的执行和评分消息并发进入 Worker。
- 根本原因：缺少跨进程 Trial 级临界区；租约丢失后仍尝试 `retry_claim`。
- 修复方法：为 Trial 获取 PostgreSQL Advisory Slot；LeaseError 交给 Recovery Scanner 处理，不再二次使用过期 Claim。
- 涉及文件：`src/evalhub/worker/tasks.py`、`src/evalhub/runner/engine.py`。
- 回归测试：`test_execution_slots_serialize_duplicate_trial_work`、`test_lease_loss_does_not_raise_secondary_claim_error`。
- 防复发规则：同一业务聚合的阻塞任务必须有数据库级单 Owner 或串行化机制。
- 当前状态：已解决。

## LL-014 Judge 私网策略没有传入调用期

- 发生阶段：Phase 2 Mock Judge E2E。
- 问题描述：Provider 配置显式允许私网，但 Judge 调用仍返回 `JUDGE_ENDPOINT_BLOCKED`。
- 复现方式：使用 `127.0.0.1` Judge 和 `extraParams.allow_private_networks=true`。
- 根本原因：EndpointPolicy 初始化时允许私网，但 `invoke()` 调 `validate()` 时未传入 Provider 配置。
- 修复方法：JudgeProvider 保存 `policy_config`，调用期传给 EndpointPolicy。
- 涉及文件：`src/evalhub/judges/openai_compatible.py`、`src/evalhub/worker/factory.py`。
- 回归测试：`test_judge_honors_explicit_private_network_policy`。
- 防复发规则：安全策略的“配置期”和“调用期”必须使用同一份冻结配置。
- 当前状态：已解决。

## LL-015 Phase 2 哈希字段升级未回填旧数据

- 发生阶段：Phase 2 独立评审。
- 问题描述：旧 JudgeConfig 和 RunSpecSnapshot 在升级后因新增哈希字段与 RagMode manifest 无法读取。
- 复现方式：从 `c4a1d2e8f903` 播种旧配置，升级到 Phase 2 Head 后读取。
- 根本原因：只做 Schema 加法，没有数据回填和旧 revision 迁移测试。
- 修复方法：新增 `f7b9c1d2e304` 修复迁移，重算 Judge/Provider/Run 哈希并回填 manifest。
- 回归测试：`test_phase2_migration_repairs_existing_judge_and_run_hashes`。
- 防复发规则：冻结协议的字段进入哈希时，迁移必须包含旧数据回填和升级测试。
- 当前状态：已解决。

## LL-016 Provider extraParams 可写明文密钥

- 发生阶段：Phase 2 独立评审。
- 问题描述：`extraParams` 可写入 `api_key` 并随 ProviderVersion 持久化，同时还可覆盖请求保留字段。
- 复现方式：创建含 `extraParams.api_key` 的 ProviderVersion。
- 根本原因：只检查 Target/Judge 配置，没有检查新增模型 Provider 配置。
- 修复方法：服务层递归拒绝敏感键和保留字段；Gateway 构造时二次校验并过滤控制参数。
- 回归测试：API inline provider secret 测试、Gateway reserved field 测试。
- 防复发规则：新增任何外部服务配置入口都必须复用 SecretRef 安全校验。
- 当前状态：已解决。

## LL-017 Evaluator 实例版本 ID 与冻结版本不一致

- 发生阶段：Phase 2 独立评审。
- 问题描述：内置 Evaluator 构造器生成随机 Version ID，导致 EvaluationAttempt 与 Result 的 EvaluatorVersion 血缘不一致。
- 复现方式：查询真实 E2E 的 Attempt 和 Result EvaluatorVersion ID。
- 根本原因：工厂创建实例后没有回绑数据库冻结版本。
- 修复方法：`evaluator_from_version()` 统一将实例 `version` 指向持久化版本。
- 回归测试：冻结版本身份测试及 Attempt/Result ID 一致性断言。
- 防复发规则：运行时实例必须引用版本化配置对象，不得在工厂内创建新的隐式版本。
- 当前状态：已解决。

## LL-018 Result attempt_no 脱离实际 Attempt

- 发生阶段：Phase 2 最终评审。
- 问题描述：并发评分时 Attempt 编号已递增，但 Result 行仍固定写 `attempt_no=1`，触发唯一键冲突或血缘错误。
- 复现方式：两个 PostgreSQL Runner 并发评分同一 ExecutionResult 并重试 Evaluator。
- 根本原因：Result 行号没有从关联 EvaluationAttempt 读取。
- 修复方法：提交 Result 时查询对应 Attempt 的编号；已有 Result 时复用，不再次覆盖。
- 回归测试：PostgreSQL Result/Attempt 编号一致性检查、崩溃续号测试。
- 防复发规则：Result 的外键和冗余血缘列必须在同一事务内从父记录派生。
- 当前状态：已解决。

## LL-019 Worker 初始化失败提前终结多 Trial Run

- 发生阶段：Phase 2 最终评审。
- 问题描述：一个 Trial 初始化失败后，Run 聚合忽略其它 PENDING Trial，提前标记 `COMPLETED_WITH_ERRORS`。
- 复现方式：两个 Trial，其中一个配置失败、另一个仍 PENDING。
- 根本原因：失败聚合没有检查 Run/Trial 终态，也没有区分状态是否实际变更。
- 修复方法：`fail_trial_initialization()` 返回 changed；仅在所有 Trial 终止且 Run 非终态时聚合。
- 回归测试：多 Trial 初始化失败测试。
- 防复发规则：终态聚合必须同时检查父 Run 和全部子 Trial 状态。
- 当前状态：已解决。

## LL-020 新增 ExecutionResult 字段破坏历史内容哈希

- 发生阶段：Phase 3 Agent 协议扩展。
- 问题描述：直接给 `ExecutionResult`、`ToolCallRecord`、`ChatMessage` 增加默认字段后，Phase 2 历史 JSONB payload 重新校验会出现 hash mismatch。
- 触发条件：读取 Phase 2 已保存 ExecutionResult，或新版本重新加载旧文件状态。
- 根本原因：内容哈希包含 Pydantic 新增默认字段，而历史 payload 和旧 hash 不包含这些字段。
- 修复措施：新增证据字段为空时从兼容 hash payload 中递归剔除；有实际证据时仍参与哈希；`resultSchemaVersion` 不参与兼容 hash。
- 涉及文件：`src/evalhub/domain/models.py`。
- 回归测试：`test_execution_hash_remains_compatible_with_phase2_payload`。
- 防复发规则：扩展自校验 hash DTO 时必须提供旧 payload 回读测试，并定义默认字段的哈希兼容策略。
- 当前状态：已解决。

## LL-021 写操作响应丢失后重复执行副作用

- 发生阶段：Phase 3 故障注入。
- 问题描述：模型重试相同写工具但未显式传 `_idempotency_key` 时，环境会再次执行 handler，产生重复副作用。
- 触发条件：`WRITE_SUCCEEDED_RESPONSE_LOST` 后 Agent 用相同工具名和参数重试。
- 根本原因：幂等缓存只在调用方显式提供键时启用。
- 修复措施：Mock Environment 可声明幂等写工具，并自动根据工具名和排序规范化参数派生键；响应丢失路径先保存成功结果再返回丢包错误。
- 涉及文件：`src/evalhub/environments/mock.py`、`src/evalhub/demos/agent.py`。
- 回归测试：`test_lost_write_response_preserves_side_effect_and_idempotency`。
- 防复发规则：故障注入中的写操作不能假设模型会提供幂等键；测试环境必须自身保护已知写副作用。
- 当前状态：已解决。

## LL-022 可选评测依赖错误被误判为业务零分

- 发生阶段：Phase 3 DeepEval 插件。
- 问题描述：DeepEval 未安装、Judge Secret 缺失或 Judge JSON 非法时，如果直接返回数值，会污染业务质量分布。
- 触发条件：未安装 `deepeval`，Judge 返回 `INVALID_JSON`/`SCHEMA_ERROR`/`TIMEOUT`。
- 根本原因：第三方 metric API 的可选依赖和异常状态没有映射到平台 `MetricStatus`。
- 修复措施：懒加载依赖；缺包返回 `EVALUATOR_ERROR`，Judge 问题返回 `JUDGE_ERROR`，score numeric 保持 `None`。
- 涉及文件：`src/evalhub/evaluators/deepeval_adapter.py`、`src/evalhub/worker/factory.py`。
- 回归测试：`test_missing_optional_dependency_is_isolated`、`test_deepeval_judge_failure_remains_judge_error`。
- 防复发规则：第三方 Adapter 必须显式映射依赖缺失、Judge 失败、Schema 失败和不适用，不得转换为 0。
- 当前状态：已解决；真实模型验证仍待完成。

## LL-023 InMemory Repository 混存 Evaluator 实例和版本

- 发生阶段：Phase 3 兼容性测试。
- 问题描述：`save_evaluator` 假定传入运行时 Evaluator 对象，直接保存普通 `EvaluatorVersion` 时访问整数 `.version.id`。
- 触发条件：测试或服务直接用 `EvaluatorVersion` 写入 InMemory Repository。
- 根本原因：仓储接口语义与 MVP 内部调用历史上混用了 wrapper 和 version。
- 修复措施：同时接受运行时 Evaluator wrapper 和 EvaluatorVersion，统一保存版本对象。
- 涉及文件：`src/evalhub/repositories/memory.py`。
- 回归测试：`tests/unit/test_agent_compatibility.py`。
- 防复发规则：Repository Protocol 声明的输入类型必须在所有实现中一致，兼容逻辑只保留在边界。
- 当前状态：已解决。

## LL-024 部分评分证据错误仍被算入 pass@k

- 发生阶段：Phase 3 独立评审。
- 问题描述：`task_completion=PASSED` 但同 Batch 存在 `JUDGE_ERROR` 时，稳定性仍把 Trial 视为成功。
- 触发条件：Trial 为 `INCOMPLETE`，或 MAIN Batch/任一评分结果为错误状态。
- 根本原因：稳定性只读取 task_completion 单一结果，没有遵循 Runner 的完整证据语义。
- 修复措施：先检查 Trial、MAIN Batch 和全部结果特殊状态；任何评分证据错误排除出有效 Trial；同 Batch 任一过程指标失败也不能算任务成功。
- 涉及文件：`src/evalhub/application/agent_stability.py`。
- 回归测试：`test_stability_excludes_trial_with_partial_scoring_evidence`、`test_failed_process_metric_prevents_task_success_even_if_completion_passes`。
- 防复发规则：稳定性分母必须复用与 RunSummary 一致的成功/失败/不完整语义。
- 当前状态：已解决。

## LL-025 HTTP Agent 缺少隔离测试环境门禁

- 发生阶段：Phase 3 独立评审。
- 问题描述：`configurable-http` Agent 可向任意 allowlist 地址发送写请求，Host 白名单不能证明目标是隔离测试环境。
- 触发条件：创建带 TOOLS/TRACE 的 HTTP Agent Target，或 Run 使用未声明沙箱模式的 Agent HTTP Target。
- 根本原因：没有业务流程层的 Mock/Test/Sandbox 显式声明。
- 修复措施：TargetVersion 创建和 Agent 兼容性检查均要求 `agent_execution_mode` 为 `MOCK`、`TEST` 或 `SANDBOX`。
- 涉及文件：`src/evalhub/services/evalhub.py`。
- 回归测试：`test_agent_http_target_requires_explicit_isolated_execution_mode`。
- 防复发规则：任何可能产生外部写副作用的 Agent Target 必须有显式隔离环境声明，不能只依赖网络白名单。
- 当前状态：已解决。

## LL-026 Agent API 对 JSON 字符串和环境状态漏脱敏

- 发生阶段：Phase 3 独立评审。
- 问题描述：统一脱敏只处理字典/列表；工具 `arguments` 若为 JSON 字符串，内部 password/token 可原样返回。环境初始/终态也未脱敏。
- 触发条件：Trace、Execution、Agent environment 或报告包含 JSON 字符串或敏感环境键。
- 根本原因：脱敏函数没有解析 JSON 字符串，且部分新端点未走统一清洗。
- 修复措施：`sanitize_value` 解析 JSON Object/Array 后清洗；环境、fault config、Trace、Execution、Batch、Report 和 sample diff 均走统一清洗；Token usage 字段保持可读。
- 涉及文件：`src/evalhub/application/agent_observability.py`、`src/evalhub/api/routes.py`。
- 回归测试：`test_trace_view_builds_tree_timeline_links_and_redacts_secrets`。
- 防复发规则：API 边界脱敏必须覆盖字典、列表、JSON 字符串和新增响应端点。
- 当前状态：已解决。

## LL-027 Ragas 绕过平台 JudgeProvider

- 发生阶段：Phase 3 独立评审，追溯到 Phase 2 插件。
- 问题描述：Ragas 直接创建 `AsyncOpenAI`，Judge 错误统一降级为 `EVALUATOR_ERROR`。
- 触发条件：Ragas 指标使用 Judge；Provider 返回非法 JSON、Schema 错误、超时或鉴权错误。
- 根本原因：Ragas LLM Factory 绕过统一 JudgeProvider。
- 修复措施：实现 `InstructorBaseRagasLLM` 平台桥接，调用冻结 JudgeProvider；Judge 异常链保留 `JUDGE_ERROR`，Embedding 仍使用冻结平台 Provider/SecretRef。
- 涉及文件：`src/evalhub/evaluators/ragas_adapter.py`、`src/evalhub/worker/factory.py`。
- 回归测试：`test_ragas_judge_errors_preserve_judge_semantics`、`test_ragas_platform_llm_bridges_structured_output_through_judge_provider`。
- 防复发规则：第三方 Eval Engine 的 LLM/Judge 调用必须经过统一 Provider 边界。
- 当前状态：已解决。

## LL-028 Agent Target 并发和 RESCORE Trial 槽位缺失

- 发生阶段：Phase 3 独立评审。
- 问题描述：Agent Provider 的 `max_concurrency` 未进入 Worker 槽位；RESCORE 只获取 Run/Judge 槽，未与同 Trial 的执行/评分串行化。
- 触发条件：多个 Agent Trial 并发调用同一 Target Provider；重评分与执行/评分消息并发。
- 根本原因：槽位编排只覆盖 Run、Judge Provider 和可选 Trial，没有覆盖 Agent Target Provider；RESCORE 未反查 Trial。
- 修复措施：Agent Target Provider 增加独立 advisory slot；RESCORE 按 ExecutionResult 反查 Trial，并获取 trial slot，但不占用 Target Provider 槽。
- 涉及文件：`src/evalhub/worker/tasks.py`。
- 回归测试：`test_execution_slots_include_target_provider_and_trial`、`test_rescore_slots_skip_target_provider_but_keep_trial`。
- 防复发规则：所有有冻结并发上限的外部模型 Provider 都必须在 Worker 槽位层生效；重评分仍需与同 Trial 串行。
- 当前状态：已解决。

## LL-029 已证实的任务失败被不完整证据移出 pass@k 分母

- 发生阶段：Phase 3 接管复查。
- 问题描述：`task_completion` 已经是 FAILED 时，只要同批另有指标为 DATA_MISSING，整次试验就被标成无效。
- 触发条件：任务终态已判定失败，同时 Trace 或其他过程指标证据不完整。
- 根本原因：证据错误检查早于已证实的任务失败判断，分母被缩小。
- 修复措施：先保留已证实的 `task_completion=FAILED` 为有效失败；Judge/数据缺失只在没有已证实失败时排除试验。
- 涉及文件：`src/evalhub/application/agent_stability.py`。
- 回归测试：`test_confirmed_task_failure_stays_in_denominator_when_trace_is_incomplete`。
- 防复发规则：已发生的 Agent/任务失败不能仅因 Trace 或其他指标不完整而离开任务成功率分母。
- 当前状态：已解决。

## LL-030 列表接口先切片再分页导致第二页为空

- 发生阶段：Phase 4 工作台联调。
- 问题描述：Trial 和数据集样本接口先按页切开，`_paginate` 又按同一页码切开，第 2 页返回空列表。
- 触发条件：`page > 1` 的 Trial 或 TestCase 查询。
- 根本原因：SQL/切片分页和内存分页叠用，且响应没有 total。
- 修复措施：Run 和样本使用一次分页并返回 total；Trial 对完整列表分页一次。
- 涉及文件：`src/evalhub/api/routes.py`、`src/evalhub/persistence/postgres.py`。
- 回归测试：`test_workspace_queries_keep_hidden_context_and_real_pagination`。
- 防复发规则：一个列表响应只能有一处分页，并返回 total。
- 当前状态：已解决。

## LL-031 Judge 只看到截断的报告和无用的附件编码

- 发生阶段：Phase 4 海关 Target 联调。
- 问题描述：海关报告约 30 万字，适配器只存前 2 万字，Judge 一直只评了约 6.6% 的报告；同时 `{input}` 带着 7 万多字符的审计报告 PDF base64。把完整数据放进 `output` 后，Judge 提示词达到 1.4 MB，返回 HTTP 400，Trial 变成 INCOMPLETE。
- 触发条件：Target 返回大报告或用例带附件，且使用通用 `rubric_judge`。
- 根本原因：适配器用字符数截断代替内容处理；报告 93% 是内联样式 HTML；Judge 把整个 `target_input` 和 `output` 原样序列化。
- 修复措施：`output.report` 存去样式后的完整正文（约 2.2 万字）；原始报告和结构化结果放业务终态；Judge 省略 `contentBase64`，提示词超过预算时按 `##` 章节分段评分并按字数加权汇总，任一段失败即 JUDGE_ERROR。Judge 输入从 62,924 token 降到 16,214 token，且覆盖完整报告。
- 涉及文件：`src/evalhub/adapters/customs.py`、`src/evalhub/evaluators/judge_backed.py`。
- 回归测试：`tests/unit/test_rubric_judge_report.py`、`test_intake_cases_submit_the_form_and_start_the_analysis`。
- 防复发规则：不要按字符数截断要评测的内容；先确认 Judge 实际收到的提示词大小和内容。
- 当前状态：已解决。

## LL-032 页面改动反复构建镜像，把 Docker 虚拟磁盘撑满

- 发生阶段：Phase 4 工作台联调。
- 问题描述：每次改页面都 `docker compose up --build web`。BuildKit 留下约 1.25GB 的依赖层，缓存堆到几十 GB。`docker_data.vhdx` 只增不减，并且当时不是稀疏文件，引擎在构建时内存不足后停止，工作台打不开。
- 触发条件：为了看前端改动而重建 web 镜像。
- 根本原因：镜像构建把 `npm ci` 和 `vite build` 放进 BuildKit；虚拟磁盘的高水位不会随缓存删除下降。
- 修复措施：页面用宿主机 `npm run build`，`compose.override.yaml` 把 `frontend/dist` 只读挂进 web。构建缓存已清空，虚拟磁盘压缩后约 16.7GB。本机 `daemon.json` 把 BuildKit 保留量限在 8GB。
- 涉及文件：`AGENTS.md`、`.cursor/rules/docker-dev.mdc`、本机 `compose.override.yaml`（不入库）。
- 回归测试：无自动化测试。核对 `docker system df` 的 Build Cache 为 0，且 `58080` 返回宿主机包名。
- 防复发规则：改 `frontend/` 不重建镜像。只有 Python、Dockerfile 或锁文件变了才重建对应服务，并设置 `COMPOSE_BAKE=false`。禁止 `docker system prune -a` 和删除数据卷。
- 当前状态：已解决。

## LL-033 空项目的实验对比没有去处，切换项目还会留下上一次的选择

- 发生阶段：Phase 4 实验对比页。来自 `wz` 分支，合入时没有改本仓库的页面配色。
- 问题描述：项目没有评测任务时，两个 Run 下拉框是空的，页面仍提示去选择。切换 Run 后，上一次的批次选择还在；切换项目后，页面本地状态也可能留在上一个项目。
- 触发条件：空项目打开实验对比，或选中 Run 后切换 Run、切换右上角项目。
- 根本原因：只处理了比较结果，没有处理 Run 列表为空；上游选择变化时没有清空批次；页面没有按项目重新挂载。
- 修复措施：没有任务时给出创建入口；左右 Run 不能选同一条；更换 Run 时清空对应批次；项目变化时按 `projectId` 重新挂载页面。
- 涉及文件：`frontend/src/pages/ExperimentsPage.tsx`、`frontend/src/layout/AppShell.tsx`。
- 回归测试：`frontend/src/pages/ExperimentsPage.test.tsx`。
- 防复发规则：远端数据驱动的控件要写明没有数据时怎么办；上游选择一变就清空下游；项目切换要隔离页面本地状态。
- 当前状态：已解决。

## LL-034 重复 Bootstrap 会撞上同名数据集的唯一约束

- 发生阶段：Phase 4 Agent Golden Path。来自 `wz` 分支。
- 问题描述：同一项目第二次请求 `agent_demo` Bootstrap 时，再插入同名 Dataset，触发 `datasets_project_id_name_key`。
- 触发条件：同一项目重复执行 Workspace Bootstrap。
- 根本原因：Bootstrap 每次都新建父资产，没有把“名称唯一的父资产”和“可以追加的冻结版本”分开。
- 修复措施：先按名称复用 Dataset、Target、Benchmark，再创建新的版本。旧版本保持不变。
- 涉及文件：`src/evalhub/services/evalhub.py`。
- 回归测试：`tests/integration/test_api.py::test_agent_demo_bootstrap_creates_frozen_matching_assets`。
- 防复发规则：可以重复点的引导只能追加新版本或返回已有快照，不能再插入同名父资产，也不能覆盖旧版本。
- 当前状态：已解决。

## LL-035 重新评分没有写回运行汇总

- 发生阶段：Phase 4 海关报告。
- 问题描述：指标已经重新评出分数，页面上的评测覆盖仍按最初那次计算，试用状态也停在不完整。
- 触发条件：对已有执行做 RESCORE，主批次里同一指标仍是 DATA_MISSING。
- 根本原因：汇总每个试用只保留一个评分批次，后一次重评分会盖住主批次；重评分结束时也不回写试用状态和汇总。
- 修复措施：分母沿用主批次的指标清单，同名指标取最新一次结果。重评分结束后更新试用状态并保存汇总。
- 涉及文件：`src/evalhub/aggregators/default.py`、`src/evalhub/runner/engine.py`。
- 回归测试：`tests/unit/test_rescore_coverage.py`。
- 防复发规则：后补的分数必须替换同一指标的旧结果，不能另算一套覆盖率，也不能改试用状态。
- 当前状态：已解决。

## LL-036 外部知识库空会话复用导致并发 Trial 串话

- 发生阶段：电气知识库 RAG 真实联调。
- 问题描述：电气知识库 `POST /conversations/` 会复用标题为默认值且尚无消息的空会话；两个 Worker 并发创建 Trial 会话时拿到同一 conversation id，后续问答可能共享上下文。
- 触发条件：同一账号并发执行多个 `electric-kb` Trial，且首次创建与绑定知识库之间发生重叠。
- 根本原因：外部会话接口的“复用空会话”语义与评测要求的 Trial 隔离冲突；只绑定知识库不改变默认标题，下一次创建仍可复用该会话。
- 修复措施：适配器把会话标题改为包含 `run_id`、`trial_id`、`attempt_id` 的唯一标题，绑定后等待稳定窗口并通过会话搜索确认标题仍归本 Trial 所有；冲突时重新创建，最多 3 次，无法取得独占会话则失败关闭。
- 涉及文件：`src/evalhub/adapters/electric.py`、`tests/unit/test_electric_adapter.py`。
- 回归测试：`test_shared_conversation_is_replaced_before_asking_the_question`；真实后端 3 路并发验证得到 3 个不同 conversation id。
- 防复发规则：外部系统提供“获取或复用”对象语义时，评测适配器必须在发送业务输入前验证对象为本次 Trial 独占；不得假定创建接口每次都返回新对象。
- 当前状态：已解决。

## LL-037 分支切换后旧 schema 数据不可读导致历史 Run 返回 500

- 发生阶段：从 `codex/phase4-convergence` 切回 `main/ljc` 基线后，打开截图项目的历史 `PL-0001` Trace。
- 问题描述：历史 TargetVersion 因哈希包含 Phase 4 的 `implementation_version=evalhub-v1` 而校验失败；195 条 schema v4 ExecutionResult 带有 `evidenceCoverage`、`evidenceProvenance` 字段，当前模型 `extra=forbid` 直接拒绝，API 返回 Internal Server Error。
- 触发条件：当前代码读取由另一条分支写入、随后数据库迁移被降级掉字段的历史记录。
- 根本原因：哈希协议和持久化 schema 演进后，没有保留旧分支数据的只读兼容路径；数据库对齐不能代替应用层兼容校验。
- 修复措施：TargetVersion 仅接受当前哈希和精确的 `evalhub-v1` 历史变体；ExecutionResult 保留可选证据字段并按 Phase 4 同一规则校验历史哈希；不修改数据库账本历史，新记录仍按当前默认 schema 写入。
- 涉及文件：`src/evalhub/domain/models.py`、`tests/unit/test_models.py`。
- 回归测试：`test_target_version_accepts_phase4_catalog_hash`、`test_execution_result_accepts_phase4_evidence_fields`；只读校验当前库 172 个 TargetVersion、195 条 schema v4 ExecutionResult 全部通过，`PL-0001` 报告与 Trace 接口返回 200。
- 防复发规则：修改冻结哈希或持久化字段前，必须同时设计跨分支只读兼容验证；不得静默重写历史账本行，也不得在降级后假设旧数据不存在。
- 当前状态：已解决。

## LL-038 外部 Trace 的 Span ID 超过持久化字段长度

- 发生阶段：Modular RAG 本地真实联调。
- 问题描述：桥接服务把包含完整 `toolCallId` 的字符串用作 `spanId`，HTTP 返回 200 后，Worker 在写入 PostgreSQL `spans.id varchar(36)` 时触发 `StringDataRightTruncation`，5 个 Trial 全部变成 `PLATFORM_FAILED`。
- 触发条件：外部适配器生成超过 36 字符的 Span ID，且目标执行本身成功。
- 根本原因：桥接契约只按 Pydantic 字符串接受了指标，没有对齐 PostgreSQL 主键长度；目标响应映射错误没有在外部边界提前暴露。
- 修复措施：桥接以 `uuid5` 生成 36 字符根/阶段 Span ID，保留真实父子关系；契约测试同时验证 Span ID 长度、父 Span 引用和 ConfigurableHTTPAdapter 映射。
- 涉及文件：`scripts/modular_rag_bridge.py`、`tests/contract/test_modular_rag_bridge.py`。
- 回归测试：`test_query_trace_maps_native_stages_tool_call_and_retrieval`、真实 PostgreSQL Run `95104ed1-5948-44bd-8881-399fdc6d5370`。
- 防复发规则：外部 Trace 入口生成的所有 ID 必须满足 Domain/数据库约束，并在真实持久化前做契约验证；不能把 HTTP 200 当成 Trace 已保存。
- 当前状态：已解决。

## LL-039 历史 EvaluatorVersion 集合顺序被误判为不可变冲突

- 发生阶段：截图项目 Modular RAG 评测创建。
- 问题描述：历史 EvaluatorVersion 把 `required_fields`、`supported_modes` 以旧顺序存入 JSONB；`save_evaluator` 按列表顺序比较，导致 `/evaluators` 返回 500、BenchmarkVersion 创建返回 422。
- 触发条件：读取由旧基线写入、集合内容相同但 JSON 数组顺序不同的内置评测器版本。
- 根本原因：不可变校验比较了序列化顺序，而不是集合语义；历史行不能被改写。
- 修复措施：内置评测器版本存在时按集合内容比较 `required_fields` 和 `supported_modes`，语义相同时只读复用，不改写历史行；语义不同仍拒绝覆盖。
- 涉及文件：`src/evalhub/persistence/postgres.py`、`tests/integration/test_postgres_repository.py`。
- 回归测试：`test_legacy_unsorted_evaluator_sets_remain_read_only_compatible`；截图项目 `/evaluators` 返回 200，真实评测可创建。
- 防复发规则：冻结集合字段的比较必须先归一化为集合；跨基线读取保持只读兼容，禁止为了通过校验重写历史账本。
- 当前状态：已解决。

## LL-040 显式列宽在 Ant Design 自动表格布局下仍会被长文本挤扁

- 发生阶段：Phase 4 测评流水线、被测系统和 Trace 列表的 1366/1600 宽度检查。
- 问题描述：代码里已经给列分配了宽度，但“名称/数据集/评测运行”等长文本列仍把“进度”“状态”等列挤成竖排。
- 触发条件：Ant Design/rc-table 未设置 `tableLayout="fixed"`，浏览器按 `table-layout: auto` 重新分配列宽。
- 根本原因：`scroll.x` 只决定表格最小宽度，不保证自动布局遵循列宽；长单元格会扩张，短列会被压缩。
- 修复措施：流水线、被测系统、Trace、数据集和指标表显式设置 `tableLayout="fixed"`，为每列定义宽度，并让 `scroll.x` 等于或略高于列宽总和；长文本在单元格内省略并保留完整标题。
- 涉及文件：`frontend/src/pages/RunsPage.tsx`、`frontend/src/pages/TargetsPage.tsx`、`frontend/src/pages/TraceRecordsPage.tsx`、`frontend/src/pages/DatasetsPage.tsx`、`frontend/src/pages/EvaluatorsPage.tsx`。
- 回归测试：`RunsPage.test.tsx`、`TargetsPage.test.tsx`、`TraceRecordsPage.test.tsx`；浏览器在 1600、1366、768、390 检查表格列宽与页面溢出。
- 防复发规则：带显式列宽和内部滚动的表格必须同时设置 `tableLayout="fixed"`，并在真实浏览器检查渲染后的列宽；单元测试断言列宽常量不能替代浏览器列宽检查。
- 当前状态：已解决。

## LL-041 自动化测试项目混入正式项目选择器，正式评测集像“消失”了

- 发生阶段：Phase 4 工作台多轮 E2E/调试之后。
- 问题描述：项目下拉中有 130 多个 `phase1b-e2e-*`、`debug-*`、`pytest-e2e-*` 等自动化记录，按创建时间倒序排在正式项目前面；登录后的最近项目还可能是旧测试项目，用户找不到「电气知识库检索评测」中的 50 题集。
- 触发条件：长期本地联调积累大量测试项目，且测试项目没有与正式项目分开呈现。
- 根本原因：项目列表直接展示数据库中的全部历史名称和顺序，没有面向用户的项目分类、默认收起策略或自动化记录命名规则。
- 修复措施：集中建立前端展示模型：正式项目优先，自动化测试项目默认收起并按“类别 · 月日时分”命名；原始项目名保留给搜索和调试；最近记录若是自动化项目，不再抢占登录入口，而是回到正式项目选择页并提示原因。没有删除或改写历史项目。
- 涉及文件：`frontend/src/projects/groupProjects.ts`、`frontend/src/layout/AppShell.tsx`、`frontend/src/pages/ProjectCatalogPage.tsx`。
- 回归测试：`groupProjects.test.ts`、`ProjectCatalogPage.test.tsx`、`AppShell.test.tsx`；真实浏览器确认默认只显示 2 个正式项目、130 个自动化记录可展开且名称不截断，旧 ID 仍可搜索。
- 防复发规则：测试生成的项目必须与正式项目在展示层隔离；不要把内部 ID、epoch 时间戳和测试夹具名直接暴露为主要导航标签。
- 当前状态：已解决。

## LL-042 通用运行报告漏返回逐题指标，知识库概览显示“没有算出指标”

- 发生阶段：66 题电气知识库复检 Run `PL-0009`（`6f8977df-dc6e-474b-8351-580b0531d33e`）展示核对。
- 问题描述：报告顶部已有 Recall@3、Precision@3、MRR、NDCG@3 的 66 题汇总值，但下方“检索指标”、综合分析和分析助手显示没有可用指标；数据库中的 Trial、ExecutionResult、Trace 和评分结果均完整存在。
- 触发条件：知识库或通用 LLM Run 使用通用 `run_report()` 接口，而前端 `LaneReport` 通过报告里的逐题 `metricResults` 构建热力图和总体指标。
- 根本原因：`run_agent_report()` 已经返回 `metricResults`，通用 `run_report()` 只返回了 `metrics` 汇总，没有把仓库中已有的最新逐题指标结果带入同一报告契约。
- 修复措施：在 `EvalHubService.run_report()` 返回现有 `_latest_metric_results(run_id)`；不重新评分、不修改历史评分批次或数据库数据，并让报告卡片标题保持单行、说明文字在空间不足时换行。
- 涉及文件：`src/evalhub/services/evalhub.py`、`tests/unit/test_kb_review.py`、`frontend/src/styles.css`。
- 回归测试：`test_electric_kb_report_uses_the_shared_knowledge_review` 先复现 `metricResults` 缺失并断言逐题指标；真实 API 核对 `PL-0009` 返回 264 条结果（4 个指标 × 66 个样本），浏览器确认 KPI、热力图、各指标总体/状态、综合分析和分析助手均恢复。
- 防复发规则：凡是使用共享 `LaneReport` 的报告接口，都必须同时提供 `metrics` 汇总和逐题 `metricResults`；新增报告分支时用同一契约测试覆盖，不得让汇总页与逐题页读取两套不兼容的数据形状。
- 当前状态：已解决。

## LL-043 项目类型只过滤了部分页面，配置页仍跨类型混排

- 发生阶段：用户要求“选中知识库就全部展示知识库、选中 Agent 就全部展示 Agent”，并反馈部分按钮点击没有反应。
- 问题描述：总览、流水线和创建表单已经按项目类型过滤，但数据集、被测系统、评测方案、评测指标、模型配置、提示词管理、Trace 记录和实验对比仍展示全部类型；RAG/LLM 空项目还显示 Agent 示例入口。历史分类 `Agent Demo` 被直接当成 `AGENT DEMO` 传给接口，触发 `query.lane` 校验失败并回退到混合内容。
- 触发条件：切换知识库/Agent 项目，或在 `Agent Demo` 历史项目打开流水线与 Trace；页面级过滤未覆盖分页接口时还会出现总数和页面数据不一致。
- 根本原因：项目类型没有作为全站唯一作用域读取，各页面各自决定是否过滤；后端 Trace 列表没有类型过滤参数；部分异步按钮只写页面底部结果或只发请求，没有 loading、成功和错误反馈。
- 修复措施：所有项目页面统一使用 `projectPlatform(session.category)` 归一为 `RAG`、`AGENT` 或 `LLM`；数据集、目标、方案、指标、模型、提示词、实验对比和创建表单按当前类型过滤，未分类项目才保留跨类型选择；Trace 服务端增加 `lane` 过滤后再分页；取消运行、模型连接测试、候选集载入等按钮增加可见 loading、弹窗或 toast 反馈。
- 涉及文件：`frontend/src/projects/platform.ts`、`frontend/src/pages/DatasetsPage.tsx`、`TargetsPage.tsx`、`BenchmarksPage.tsx`、`EvaluatorsPage.tsx`、`ModelsPage.tsx`、`StandardsPage.tsx`、`TraceRecordsPage.tsx`、`ExperimentsPage.tsx`、`RunCreatePage.tsx`、`RunDetailPage.tsx`、`OverviewPage.tsx`、`frontend/src/targets/ConnectWizard.tsx`、`src/evalhub/services/evalhub.py`、`src/evalhub/api/routes.py`。
- 回归测试：`platform.test.ts`、`evaluators/catalog.test.ts`、`scoringLanes.test.ts`、`DatasetsPage.test.tsx`、`EvaluatorsPage.test.tsx`、`ModelsPage.test.tsx`、`StandardsPage.test.tsx`、`TargetsPage.test.tsx`、`BenchmarksPage.test.tsx`、`OverviewPage.test.tsx`、`TraceRecordsPage.test.tsx`、`RunCreatePage.test.tsx`、`RunDetailPage.test.tsx`；真实浏览器分别在知识库与 Agent 项目检查全部 10 个工作台页面。
- 防复发规则：项目作用域只能从统一归一后的平台值派生；所有分页列表必须在后端过滤类型；异步按钮必须给出 loading 和可观察的成功/失败结果。未分类项目才允许展示跨类型分类。
- 当前状态：已解决。

## LL-044 两个分支重做同一前端流程时，直接二选一会丢失已经验收的能力

- 发生阶段：将 `origin/ljc` 的通用报告、Benchmark 和实验对比重构合入 `codex/rag-evaluation`。
- 问题描述：双方都重写了评测方案、实验对比、报告、流水线和 Trace 页面；直接保留任一侧都会丢掉一侧已完成的项目类型过滤、知识库检索报告、完整诊断或新的 Benchmark 总览/整批 Trace 分析。合并后还出现两个真实集成缺陷：`Trace` 分析把可空 Token 直接相加，实验自动配对标成了已取消运行。
- 触发条件：两个分支从同一分叉点各自实现完整页面后，再进行普通 Git merge；页面都重新挂载同一路由，但 API 字段契约存在差异。
- 根本原因：冲突解决只按文本块选择一边，没有同时核对功能清单、路由入口和共享 API 字段；两个页面各自定义了“可用运行”的集合，自动配对与列表过滤没有共用同一语义。
- 修复措施：以我们的 `5ff7a54` 为保护点，合并 `ljc` 的 `c39b6de`；保留现有 `/runs`、`/trace-records` 和分类作用域，接入 `Benchmark` 总览、`CaseGrid`、`RunProgress`、`Experiment factors/metrics`、`TracePage` 整批分析及后端只读接口。修复可空 Usage 加总、自动配对排除 `CANCELLED`，并把 `/reports` 保留为重定向、`/reports/:runId` 兼容到现有 Run 详情。
- 涉及文件：`frontend/src/pages/BenchmarksPage.tsx`、`ExperimentsPage.tsx`、`RunDetailPage.tsx`、`TracePage.tsx`、`LaneReport.tsx`、`frontend/src/App.tsx`、`src/evalhub/services/evalhub.py`、`src/evalhub/application/trace_analysis.py`。
- 回归测试：`ExperimentsPage.test.tsx`（6 项）、`BenchmarksPage.test.tsx`（2 项）、`test_trace_analysis.py`（6 项）、原有项目类型和报告测试；真实 API/浏览器验证覆盖知识库与 Agent 项目。
- 防复发规则：分支页面重做冲突必须以“功能清单 + 路由 + API 字段”逐项合并验证，不能简单保留一侧；合并后重新运行类型检查、前后端测试、真实 API 和关键浏览器页面。
- 当前状态：已解决。
