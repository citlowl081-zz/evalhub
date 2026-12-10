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
