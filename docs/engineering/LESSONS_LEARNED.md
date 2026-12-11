# EvalHub Lessons Learned

> 只记录可在代码、测试或历史文档中核实的长期问题。每条必须有根因和防复发规则。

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
