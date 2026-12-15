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

## LL-031 旧 Vite 代理到退役 API 导致登录 404

- 发生阶段：Phase 4 工作台本地联调。
- 问题描述：登录页对 `admin / admin` 返回 `Not Found`，但 Compose API 同一账号可以正常登录。
- 触发条件：`5173` 上残留的 Vite 进程带有 `VITE_PROXY_TARGET=http://127.0.0.1:58010`，而 `58010` 是缺少登录路由的旧开发 API。
- 根本原因：开发服务器生命周期长于其代理目标；页面源码和 API 进程不是同一轮启动，错误被前端统一显示成登录失败。
- 修复措施：停止旧 Vite，确认 `58000` 的 `/api/v1/login` 成功，再用 `VITE_PROXY_TARGET=http://127.0.0.1:58000` 重启 `5173`。
- 涉及文件：本地运行状态；前端登录逻辑无需修改。
- 验证方式：`curl http://127.0.0.1:5173/api/v1/login` 返回管理员 token；浏览器实际登录并打开项目总览。
- 防复发规则：重启前端前先核对 Vite 进程的实际 `VITE_PROXY_TARGET`，代理目标必须与当前 Compose API 端口一致。
- 当前状态：已解决。

## LL-032 数据依赖选择器缺少空状态且跨项目残留旧选择

- 发生阶段：Phase 4 实验对比页。
- 问题描述：当前项目没有评测任务时，两个 Run 下拉框为空但页面仍展示选择提示和大块空白；切换 Run 或项目后，旧批次的本地选择仍可能保留。
- 触发条件：空项目打开实验对比，或选中 Run/Batch 后切换 Run 或右上角项目。
- 根本原因：只处理了比较结果查询，没有处理 Run 列表的 loading/error/empty；依赖选择没有在输入变化时清空；页面本地状态未按项目隔离。
- 修复措施：增加 Run 列表空状态和创建入口；左右 Run 互斥；Run 变化时清空对应 Batch；项目变化时按 `projectId` 重新挂载 Outlet。
- 涉及文件：`frontend/src/pages/ExperimentsPage.tsx`、`frontend/src/layout/AppShell.tsx`、`frontend/src/styles.css`。
- 回归测试：`frontend/src/pages/ExperimentsPage.test.tsx`。
- 防复发规则：由远端数据驱动的控件必须显式建模 loading/error/empty；上游选择变化时清空依赖状态；项目切换必须隔离页面本地状态。
- 当前状态：已解决。

## LL-033 创建评测依赖下拉把未选状态显示成空白

- 发生阶段：Phase 4 创建评测页。
- 问题描述：Benchmark、Benchmark 版本、被测系统和被测系统版本在没有选择时都显示为空框；用户无法判断是尚未选择、正在加载、读取失败，还是项目没有数据。
- 触发条件：首次进入创建评测页，或切换 Benchmark/Target 父项。
- 根本原因：依赖选择组件没有 placeholder、loading/error/empty 状态；版本框在父项未选时仍可用；父项变化后没有清空旧版本值，隐藏 parent 字段还使用了不会更新的 initialValue。
- 修复措施：补明确 placeholder 和 not-found 文案；父项未选时禁用版本框；父项变化时清空版本字段；读取失败和项目缺少资产时显示带跳转入口的 Alert；移除无效 hidden parent 字段。
- 涉及文件：`frontend/src/pages/RunCreatePage.tsx`、`frontend/src/styles.css`。
- 回归测试：`frontend/src/pages/RunCreatePage.test.tsx`。
- 防复发规则：级联表单必须表达 loading/error/empty 和依赖先后关系；依赖变化必须清理下游值；未提交字段不能依赖只初始化一次的 hidden initialValue。
- 当前状态：已解决。

## LL-034 重复 Bootstrap 直接创建同名父资产触发唯一约束

- 发生阶段：Phase 4 Agent Golden Path Bootstrap。
- 问题描述：同一项目第二次请求 `agent_demo` Bootstrap 时，直接插入同名 Dataset 触发 `datasets_project_id_name_key` 唯一约束。
- 触发条件：同一项目重复执行 Workspace Bootstrap。
- 根本原因：Bootstrap 只考虑了“每次创建新资产”，没有区分父资产名称唯一与冻结版本可追加。
- 修复措施：Bootstrap 先按名称复用 Dataset/Target/Benchmark 父资产，再创建新的 DatasetVersion/TargetVersion/BenchmarkVersion；旧冻结版本保持不变。
- 涉及文件：`src/evalhub/services/evalhub.py`。
- 回归测试：`tests/integration/test_api.py::test_agent_demo_bootstrap_creates_frozen_matching_assets`。
- 防复发规则：可重复触发的资产引导必须明确父资产复用规则；重复操作只能追加新版本或返回既有冻结快照，不得覆盖旧版本或触发父表唯一约束。
- 当前状态：已解决。

## LL-035 RAG 示例必须同时验证语料、证据版本和评分输入

- 原因：独立维护的候选集和固定 BM25 语料不共享证据，只有执行成功不足以证明评测有效。
- 修复：从同一语料构造定位信息与参考答案，仅把问题传给 Target；基线与可选 Ragas 分开冻结。
- 回归：`test_rag_demo_matches_advanced_corpus`、`test_rag_quick_assets_and_compatibility` 和 `test_mock_judge_matches_native_prompts`。真实 Worker 验证 8 条中 7 条命中，错误注入未污染确定性指标。

### 2026-12-15 · 检索快照回放

原 Trace/Span 主键不能作为第二次写入的主键。保留源 Trace 的关联，生成新的回放主键，并用相同快照连续提交两次验证 PostgreSQL。区分采集 K 和回放评分 K，不能将回放耗时解释为在线延迟。

### 2026-12-15 电气检索：严格来源与内容分开核对

相同文字可能来自不同版本、不同文件。同分排序使副本排在前面时，保留来源排名和逐字匹配排名，不自动认定等价。候选题来自索引本身时，不能把命中率外推为线上业务准确率。

- 只检索任务没有 Judge 分数不代表未评测。按冻结任务模式选择展示口径，以有效观测为分母；无分母不显示 0%。

- 同一表格的多种提问会集中放大切片和副本差异。应在检索前跨文档冻结证据，并将副本复核与正式计分分开。

- 轨迹详情以服务端记录确定任务，不能要求用户必须经带参数的报告链接进入。切换页面需重置实际滚动容器。

2026-12-15：排序指标在截断前验证原始 rank；DCG、IDCG 和召回分母共享证据单位。不要用列表位置修补采集缺口或在展示层过滤正常空列表。迁移回归同时核对 revision 和表列。
