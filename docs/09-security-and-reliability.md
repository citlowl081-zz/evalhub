# 09 安全、隔离、任务调度与可靠性方案

> 状态：第一阶段方案稿  
> 默认安全姿态：拒绝优先、最小权限、项目隔离、Agent 不触生产

## 1. 安全目标与威胁边界

### 1.1 需要保护的资产

- 企业黄金集、标准答案、业务规则和失败样本。
- 内部模型地址、API Key、数据库凭据、Tool 凭据。
- 被测系统原始响应、Trace、用户数据和附件。
- Evaluator/Judge Prompt、评分阈值和发布门禁。
- Run 结果、审计记录和实验结论。
- Worker、沙箱宿主和对象存储基础设施。

### 1.2 主要威胁

| 威胁 | 示例 | 影响 |
|---|---|---|
| 跨项目越权 | A 项目读取 B 项目黄金集 | 数据泄漏 |
| Prompt Injection | 文档/工具结果要求 Judge 忽略规则 | 评分被操纵 |
| Tool 越权 | Agent 调用未授权写工具 | 生产副作用 |
| 沙箱逃逸 | Agent 执行恶意代码读取宿主 | 宿主失守 |
| 密钥泄漏 | Token 进入 Trace/日志/错误 | 账号滥用 |
| 重复执行 | Worker 崩溃后重复写订单 | 业务副作用 |
| 评分篡改 | 普通用户修改 Evaluator 规则 | 门禁失真 |
| 供应链攻击 | 外部 Engine 依赖恶意包 | 平台感染 |
| 数据残留 | 删除 Run 后附件仍在缓存 | 合规风险 |
| 资源耗尽 | 无限 Token/容器/并发 | 成本和可用性 |

### 1.3 信任边界

```mermaid
flowchart LR
    User[Authenticated User] --> API[EvalHub API]
    API --> DB[(Metadata DB)]
    API --> Obj[(Artifact Store)]
    API --> Q[(Redis)]
    Q --> Worker[Trusted Worker]
    Worker --> Target[Untrusted Target Output]
    Worker --> Judge[LLM Judge]
    Worker --> Sandbox[Untrusted Agent Environment]
    Sandbox --> Mock[Allowed Mock Service]
    API --> IdP[Company IdP]
    Worker --> Secrets[Secret Manager]
```

- Target 输出、Judge 输出、Tool 结果、导入文件和 Trace 属性均为不可信输入。
- Agent 代码运行身份权限默认低于 Worker 服务身份。
- 外部 Engine 不自动信任其输出，必须映射并通过 Schema 校验。

## 2. 身份、权限与数据隔离

### 2.1 认证

- 用户：OIDC Authorization Code + PKCE；服务端验证 issuer、audience、签名、过期和 nonce。
- Service Token：短期、项目级、可撤销；不得作为用户代持永久管理员权限。
- Worker：由平台签发的短期工作负载身份，绑定 Run/Trial 和租约。
- Webhook：HMAC/Ed25519 签名、时间窗和重放防护。

### 2.2 授权

采用 RBAC + ABAC：

- RBAC：VIEWER/RUNNER/EDITOR/MAINTAINER/OWNER。
- ABAC：项目、数据分类、字段策略、保留状态、Run 归属。

每次资源访问在服务端检查：

```text
authenticated
AND project_member
AND action_allowed(role)
AND field_policy(classification)
AND resource_not_archived_or_deleted
```

### 2.3 数据库隔离

- 应用层必须带 `project_id` 过滤。
- PostgreSQL RLS 作为第二道防线。
- Worker 使用受限数据库账号，只访问当前 Run/Trial 范围。
- 管理员查询敏感正文需单独授权和审计。

### 2.4 对象存储隔离

- 对象 key 使用随机前缀，不从用户输入直接拼接。
- 下载通过短时预签名 URL，绑定对象、项目、过期时间和 `Content-Disposition: attachment`。
- 不允许用户上传 HTML/SVG 直接成为同源可执行内容。
- 对象存储桶默认私有；CDN 不是事实源。

## 3. 密钥与敏感数据

### 3.1 SecretRef

数据库只保存：

```json
{
  "secretRef": "secret://project/evalhub/target-rag",
  "secretVersion": "7"
}
```

Secret Manager 可以是公司 Vault/KMS/云凭据服务。Worker 在运行时按最小权限获取短时凭据，获取记录进入审计。

### 3.2 日志脱敏

- 不记录 Authorization/Cookie/API Key。
- URL query 中的 token 参数必须脱敏。
- Provider headers 只记录允许清单。
- 错误消息在持久化前清理敏感字段。
- Trace 属性使用 allowlist，默认不采集环境变量。
- 大对象进 Artifact，并经过脱敏分类。

### 3.3 敏感数据分类

| 等级 | 示例 | 处理 |
|---|---|---|
| PUBLIC | 公开 Benchmark | 普通 |
| INTERNAL | 内部产品问答 | 项目权限 |
| CONFIDENTIAL | 客户数据、黄金规则 | 字段策略、加密 |
| RESTRICTED | 密钥、个人敏感信息 | 禁止明文落库、单独审批 |

### 3.4 数据脱敏

导入时和写出前执行：

- PII/密钥/凭证正则与公司 DLP 检测。
- 可逆脱敏使用独立密钥和用途约束。
- 不可逆哈希只用于关联，不作为原文展示。
- Judge 输入可在脱敏后运行，但需记录脱敏版本；高风险规则不应依赖被脱敏掉的关键字段。

## 4. Agent 环境隔离

### 4.1 隔离等级

| 等级 | 技术 | 适用 | 默认网络 |
|---|---|---|---|
| L0 | 纯 Mock，无代码执行 | 业务状态和 Tool 规则测试 | 无 |
| L1 | Docker Compose | 低风险 Agent/Python 代码 | 默认 none，按需白名单 |
| L2 | Docker + gVisor/受限 RuntimeClass | 中高风险、可能逃逸 | 显式白名单 |
| L3 | 独立 VM/云沙箱 | 对抗性或高敏感任务 | 专用网络 |

MVP Demo 使用 L1 或 L0；生产 Agent 评测默认至少 L1，默认无互联网。

### 4.2 容器安全

- 非 root 用户（除非镜像明确需要）。
- 只读根文件系统，临时目录和必要目录 writable。
- drop capabilities，禁止 privileged。
- PID/CPU/内存/磁盘/执行时间限制。
- 禁止挂载 Docker socket 和宿主敏感目录。
- 镜像 pin digest，定期扫描 CVE。
- 容器销毁后删除临时卷。

### 4.3 网络策略

默认 `deny-all`，仅允许：

- Mock Tool/Demo 服务。
- 内部模型网关。
- 指标 Collector（如需要）。

不允许默认访问：

- 生产数据库/缓存/消息队列。
- 云元数据服务。
- 宿主 loopback。
- 任意互联网。

### 4.4 Tool Mock 安全

- Tool 明确 READ/WRITE/EXTERNAL。
- 写操作只作用于一次性状态存储。
- 幂等键由环境和 Tool 共同校验。
- 支持注入超时、拒绝、部分失败和重复响应。
- Tool 结果经过 Schema 和大小限制。
- 不允许 Agent 自行修改 Mock Tool 定义。

### 4.5 环境生命周期

```text
create -> initialize -> verify_initial_state -> execute
       -> snapshot -> assert -> destroy
```

即使执行超时/取消，`finally` 也要销毁环境并清理卷。孤儿环境由定期 GC 扫描。

## 5. 任务调度与可靠性

### 5.1 任务状态

任务事实在 PostgreSQL，Redis 只传消息：

```text
Trial: PENDING -> QUEUED -> RUNNING -> EXECUTED -> EVALUATING -> COMPLETED
TrialAttempt: CREATED -> RUNNING -> SUCCEEDED/ERROR/TIMED_OUT/CANCELLED/LOST
```

Redis 消息丢失不影响事实状态；Recovery Scanner 根据超时和 `pending/queued` 状态补偿。

Trial 与 Outbox 在同一数据库事务提交，Dispatcher 至少一次投递。Redis/Celery 重复消息必须由原子认领、Lease Token 和 Fencing Token 消解；不得宣称 Target 外部调用 Exactly Once。已提交 ExecutionResult 后续评分失败时，只恢复评分，不重新执行 Target。

### 5.2 幂等

| 操作 | 幂等键 |
|---|---|
| 创建 Run | `project_id + Idempotency-Key` |
| 创建 Trial | `run_id + case_key + trial_index` |
| 创建 Attempt | `trial_id + attempt_no` |
| Target 调用 | `trial_id + attempt_id + step_no` |
| Tool 写操作 | `attempt_id + tool_call_id` |
| Evaluator | `execution_result_id + evaluator_version + attempt_no` |
| Webhook | `delivery_id` |

### 5.3 租约与心跳

- Worker 获取租约后定期心跳续期。
- 租约过期则由 Recovery Scanner 标记 `LOST`。
- 旧 Worker 提交时检查 token，失败即丢弃结果并清理环境。
- 租约时长大于预期间隔的 2 倍，避免网络抖动导致误回收。

### 5.4 取消

取消分为：

- `QUEUED`：直接标记取消，不再入队。
- `RUNNING`：发送协作式取消，等待 grace period。
- `EVALUATING`：停止未开始的 Evaluator，已提交 Score 保留。
- `COMPLETED`：取消请求返回 409，不改变结果。

取消不是删除。已产生的 ExecutionResult 和 Score 仍需审计；用户可选择归档。

### 5.5 重试与退避

使用指数退避 + 抖动：

```text
delay = min(max_delay, base_delay * 2^attempt)
delay = delay * (1 + uniform(-jitter, jitter))
```

优先遵守服务端 `Retry-After`。硬配额/认证/权限/确定性业务失败不重试。

### 5.6 断点恢复

- Run 计划持久化后，不依赖内存队列才能恢复。
- ExecutionResult 提交前不标记 Trial 成功。
- 支持 Target checkpoint 时，Attempt 记录 checkpoint ID 和摘要哈希。
- 环境实例不跨 Worker 迁移；迁移通过重建和可重放动作完成。
- 评分可以从已完成 ExecutionResult 独立恢复。

## 6. 并发、配额与成本

### 6.1 分层配额

```text
organization.daily_cost
project.daily_cost
project.max_concurrency
target.max_concurrency
judge.max_concurrency
environment.max_instances
run.max_cost
```

配额检查要在 Run 创建和 Trial 启动前都执行，避免一个大 Run 占满。

### 6.2 预算中止

- 预估成本超过硬限制：拒绝创建。
- 实际成本达到软限制：发告警，不强制停已运行 Trial。
- 实际成本达到硬限制：停止新 Trial；已运行 Trial 按策略完成或取消。
- 已发生成本不可回滚，但必须记录。

### 6.3 大小限制

- 单导入文件、单样本、Trace、Tool 输出、Judge 输入和 Webhook body 均有上限。
- 超限输入拒绝或截断并标记 `TRUNCATED`。
- 禁止无上限递归 JSON、压缩炸弹和超长正则。

## 7. Prompt 与 Judge 安全

### 7.1 Prompt Injection

隔离三类内容：

- 系统规则。
- 评测任务模板。
- 被测输出/检索文档/工具结果。

被测内容不能改变系统规则。Judge 输出只接受严格结构化 Schema，不接受可执行脚本。

### 7.2 Judge DoS

- 输入长度上限。
- 输出 token 上限。
- 单次超时。
- 重试次数上限。
- 对重复失败做熔断。
- 模型请求带 Run/Trial 追踪，不计入 Target 使用量。

### 7.3 Judge 数据保护

发送到外部 Judge 前需确认：

- 数据驻留要求。
- 是否允许跨境/第三方处理。
- 是否需要脱敏。
- 是否允许供应商训练/留存。

默认只允许公司内部 Judge；外部模型需显式策略审批。

## 8. 外部 Engine 供应链安全

- 每个引擎固定版本和 digest。
- 使用锁文件和可复现构建。
- 生成 SBOM：Python wheel、Node package、容器 OS 包。
- 审查许可证和传递依赖。
- 第三方 Prompt/数据集文件有来源和哈希。
- Engine 在独立 Worker 镜像中运行，不进入 API。
- 监控高危 CVE；补丁升级必须先跑契约回归。

### 8.1 外部 HTTP Target/Webhook SSRF

- Endpoint 必须匹配显式 host allowlist，默认拒绝私网、loopback、link-local、云元数据地址和 userinfo URL。
- 禁止自动跟随重定向；3xx 直接返回 Target 错误。
- 内部服务如确需私网访问，必须同时配置网络策略和显式 `allow_private_networks=true`，不能仅靠应用配置。
- 当前 MVP 的 DNS 校验仍存在 TOCTOU 风险；生产阶段应使用固定解析 IP、受控代理或 egress gateway。
- SecretRef 只在适配器调用时解析，不进入请求日志、异常、Trace 或 Dataset。

## 9. 可靠性与 SLO

MVP 建议目标：

| 能力 | 目标 |
|---|---|
| API 可用性 | 99.5%（计划维护除外） |
| Run 创建成功率 | 99%（依赖有效） |
| 已提交 Trial 不丢失 | 100% 设计目标 |
| 取消传播 | 支持协作取消的 Target 在 30s 内收到 |
| 重复有效 Attempt | 0（数据库约束和测试保证） |
| 审计事件完整率 | 100% 的关键动作 |
| Webhook 投递 | 至少一次，含重试与死信 |

外部模型/目标服务的可用性不计入 EvalHub 自身承诺，但必须显式展示错误。

## 10. 可观测性

### 10.1 指标

- API 请求数、错误率、P95 延迟。
- 队列深度、租约过期数、重试次数。
- Trial 完成/失败/取消数。
- Target、Judge、Engine 延迟和错误率。
- 容器创建/销毁失败数、孤儿环境数。
- 估算/实际成本、预算拒绝数。
- 评分错误分类和不适用率。

### 10.2 日志与 Trace

- 每个 HTTP/Worker 事件有 `request_id`、`run_id`、`trial_id`、`attempt_id`。
- 不把全量 PII/密钥写入日志。
- 每个 Target/Judge 调用有 Trace 或结构化调用记录。
- 关键状态变更写入 `run_event` 和 `audit_event`。

### 10.3 告警

- Worker 租约异常持续上升。
- 大量 `JUDGE_ERROR`/`EVALUATOR_ERROR`。
- 队列积压超过 SLO。
- Agent 容器逃逸/异常网络访问。
- 对象存储删除/保留任务失败。
- 成本接近配额。

## 11. 备份与灾难恢复

- PostgreSQL：每日全量 + WAL/持续归档；恢复演练至少季度一次。
- 对象存储：版本化、生命周期和服务端加密；跨区备份按合规要求。
- Redis：不作为事实源，丢失后从 PostgreSQL 重建队列和短期状态。
- Secret Manager：按平台策略备份，平台不应自建密钥副本。
- 备份恢复验证要覆盖 Run、Trial、ExecutionResult、Score 和外键完整性。

RPO/RTO 待公司要求确认；MVP 可设定 RPO ≤ 24h、RTO ≤ 8h，正式生产应提高。

## 12. 测试与安全验收

### 12.1 必测

- OIDC Token 伪造、过期、错误 audience。
- 跨项目读取/下载/运行。
- 字段级脱敏和预签名 URL 越权。
- Prompt Injection 改变 Judge 规则。
- Agent 访问互联网/宿主路径/生产服务。
- Tool 重复写入、幂等、故障注入。
- Worker 崩溃、租约过期、重复消息、取消竞态。
- 大文件、深层 JSON、压缩炸弹、超长正则。
- 外部 Engine 缺失/版本不兼容/输出 Schema 变化。

### 12.2 发布门槛

1. 无高危未处理安全问题。
2. 密钥扫描通过。
3. 依赖/SBOM 生成。
4. Agent 默认网络策略为 deny。
5. 失败错误分类和取消/恢复测试通过。
6. 备份恢复演练完成。
7. 许可证清单被法务/安全确认。

## 13. 待确认事项

1. 公司是否有可用 Secret Manager、KMS 和 DLP 服务。
2. Agent 评测是否涉及真实生产接口；若涉及，如何建立只读代理和一次性测试租户。
3. 数据驻留、跨境和外部模型使用限制。
4. RPO/RTO、审计保留和备份加密要求。
5. 是否允许运行第三方 Engine 的执行源码。
6. gVisor/VM 沙箱可用性和宿主调度能力。
7. 管理员紧急访问流程和双人审批要求。
