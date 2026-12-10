# 11 架构评审修正记录

> 评审阶段：Phase 1A  
> 基准日期：2026-12-10  
> 结论：保留“自研统一评测中台 + 集成开源评测引擎”路线，完成 Engine First MVP 的关键边界修正。

## 1. 本轮发现的问题

| 编号 | 原问题 | 风险 | 修正 |
|---|---|---|---|
| AR-01 | TargetRequest 直接携带完整 TestCase | 黄金答案、标准上下文、预期终态可能泄漏给被测系统 | 拆成 TargetInput、EvaluationContext、EnvironmentInitialization |
| AR-02 | 同名评分状态混用执行错误与指标结果 | 空检索、数据缺失、执行失败可能被误判为 0 或不适用 | 拆出 ExecutionStatus、MetricStatus、ErrorClass |
| AR-03 | Runner 先创建 Attempt 再获取 Lease | 两个 Worker 可能获得同一 Attempt，产生竞态 | `claim_next_trial` 原子认领时同时分配 Attempt 与 fencing token |
| AR-04 | 仅靠 spec_hash 判断实验可比性 | 更换 TargetVersion 的合法 A/B 实验会被判定不可比 | 比较 required_equal、allowed_changes 和 undeclared_changes |
| AR-05 | 重新评分直接写 EvaluationResult | 会覆盖旧结论，无法区分评分批次 | 增加 EvaluationBatch，重评分只追加 Batch 和 Score |
| AR-06 | 标准证据只依赖 Chunk ID | 文档重新切分后黄金证据失效 | 支持 Document ID/Version/Chunk/Page/Section/Quote/Text Range |
| AR-07 | Agent 评测可能把最终文字或参考轨迹当正确性 | 产生错误通过或错误拒绝合法路径 | 环境终态优先，多路径允许组，参考轨迹只作诊断 |
| AR-08 | 运行时对象混入可序列化协议 | 无法跨进程持久化和测试 | Pydantic DTO 与 TargetRuntime/EvaluationRuntime/EnvironmentHandle 分离 |
| AR-09 | 简单 HTTP 项目需要重复写 Adapter | 接入成本高、协议不一致 | 增加 ConfigurableHTTPAdapter 字段映射 |
| AR-10 | HTTP 接入缺少 SSRF/重定向防护 | 可访问内网、云元数据或恶意跳转 | Host allowlist、私网默认拒绝、禁止自动重定向 |
| AR-11 | 数据库提交和队列投递之间存在双写窗口 | 任务已计划但未执行 | Transactional Outbox + Recovery Scanner |
| AR-12 | 正常空检索和执行异常容易混淆 | 检索质量被错误排除分母 | `retrieval=None` 表示未采集，空列表表示真实空结果 |
| AR-13 | Evaluator 重试只存在进程内 | 无法审计评分重试和超时 | 新增 EvaluationAttempt 账本 |
| AR-14 | 原设计可能信任 TargetAdapter 返回的环境快照 | Agent 可伪造终态 | Runner 从受控 Environment 重新快照并覆盖 |
| AR-15 | 内容哈希只在空值时生成 | 篡改 JSON 后可保留旧 hash | 所有版本/执行/状态 hash 重算并校验 |

## 2. 修改前后的关键差异

### 2.1 Target 数据边界

修改前：

```text
TargetAdapter(TestCase)
```

修改后：

```text
TargetAdapter(TargetInput, TargetVersion, TargetRuntime)
```

`EvaluationContext` 只传给 Evaluator/Judge。任何 HTTP payload、Prompt、Tool 定义、环境元数据和 Trace 属性都不得自动包含 expected、evidence、rubric 或预期终态。

Generation-only 控制变量实验允许显式注入标准上下文，但必须：

- TargetVersion 配置 `allow_gold_context_injection=true`。
- Runner 记录 `control_mode=GOLD`。
- 注入内容只来自显式协议，不从 TestCase 隐式复制。

### 2.2 评分状态

```text
ExecutionStatus:
  SUCCEEDED | PARTIAL | TARGET_FAILED | PLATFORM_FAILED | TIMED_OUT | CANCELLED

MetricStatus:
  PASSED | FAILED | NOT_APPLICABLE | DATA_MISSING
  | EVALUATOR_ERROR | JUDGE_ERROR | INFRASTRUCTURE_ERROR | CANCELLED
```

- 正常检索但空召回是 `FAILED=0`，不是执行错误。
- 未采集检索字段是 `DATA_MISSING`。
- Judge 非法 JSON/Schema/Timeout 是 `JUDGE_ERROR`，不是 0。
- Agent 自身循环/超步数/策略失败计入端到端失败。
- 平台基础设施故障独立统计。

### 2.3 认领与 Outbox

正式流程：

```text
Trial + Outbox commit
  -> Dispatcher
  -> queue message
  -> atomic claim + Attempt + fencing token
  -> heartbeat
  -> ExecutionResult commit
  -> EvaluationBatch/Score
  -> complete claim
```

外部队列是至少一次投递。重复消息通过原子认领消解，旧 Worker 提交由 fencing token 拒绝。已持久化 ExecutionResult 的评分失败只触发评分恢复，不重新调用 Target。

### 2.4 重新评分

`EvaluationBatch` 是正式评分批次。重新评分：

- 创建新 Batch。
- 复用 ExecutionResult。
- 追加新 EvaluationResult/Score。
- 不修改旧 Batch/Score。
- 保存新的 EvaluatorVersion、JudgeConfigVersion 和 config hash。
- 报告必须允许选择查看哪个 Batch。

### 2.5 实验可比性

不再用完整 `spec_hash` 是否相等判断可比性，而是比较：

- `required_equal`：实验必须一致的控制变量。
- `allowed_changes`：显式声明的自变量，默认至少允许 TargetVersion。
- `undeclared_changes`：未声明的变化，使实验不可比。
- `missing_factors`：缺少控制变量。

重评分比较以同一 ExecutionResult 为前提，只允许 Evaluator/Judge 集合变化。

## 3. 实际技术验证

### 3.1 核心环境

| 项目 | 结果 |
|---|---|
| Python | 3.13.14 |
| 包管理 | uv 0.11.28 |
| Pydantic | 2.14.4 |
| HTTPX | 0.29.0 |
| jsonschema | 4.26.0 |
| Pytest | 8.4.2 |
| Ruff | 0.17.6 |

核心引擎不依赖 Ragas、DeepEval、FastAPI、SQLAlchemy、Celery 或 Redis。

### 3.2 Ragas

在独立临时虚拟环境安装 `ragas==0.4.4`：

- 许可证：Apache-2.0。
- 安装包数量：92。
- 当前验证：`ragas.metrics.collections.ExactMatch.ascore(response="Paris", reference="Paris")`。
- 结果：`score=1.0`。
- 顶层 `ragas.metrics` 旧导入方式产生 DeprecationWarning。
- 部分 metric 需要额外可选包；例如 BleuScore 需要 `sacrebleu`。
- 当前未验证需要 LLM 的 Context Precision/Faithfulness 调用，因为没有真实模型凭据。

### 3.3 DeepEval

在独立临时虚拟环境安装 `deepeval==4.3.7`：

- 许可证：Apache-2.0。
- 安装包数量：81。
- 当前验证：`ExactMatchMetric.measure(LLMTestCase(...))`。
- 结果：`score=1.0`、`success=true`。
- `GEval` 构造尝试初始化 OpenAI client；未配置 API Key 时立即失败。
- 当前未验证真实 LLM Judge 质量。
- 完整传递依赖许可证清单尚未生成；正式接入前必须做 SBOM 和许可证审查。

### 3.4 模型接入

- OpenAI-compatible Judge 的 HTTP 请求、JSON/Schema 校验和错误映射通过本地 HTTP test double 验证。
- 没有公司内部模型 Base URL、Key 或模型凭据，因此真实模型评测未执行。
- Deterministic Demo 与真实 LLM 测试必须分开报告。

## 4. 已确认需求

- RAG、Agent、Agentic RAG、LLM 共享 Runner 和评分账本。
- Agentic RAG 不设为第四种 CaseType，而是 Agent Capability + Retrieval/Tool 数据组合。
- ExecutionResult 与 EvaluationResult 分离。
- Agent 默认 Mock/测试环境，终态优先。
- 外部评测引擎不进核心领域模型。
- 本阶段只做 Engine First MVP，不开发完整 Web/数据库/队列。

## 5. 未确认事项

1. 公司 OIDC/SSO 协议和项目角色映射。
2. PostgreSQL 版本、RLS 与 HA 运维要求。
3. 内部对象存储和 MinIO 选型。
4. 真实内部模型服务地址、模型名和私有 CA。
5. 向量/混合检索和 Reranker 的实际技术栈。
6. Agent 真实 Tool Schema 与测试环境 API。
7. 生产级 gVisor/VM 沙箱可用性。

## 6. 风险与延期

| 风险 | 当前处理 | 后续 |
|---|---|---|
| DNS 重绑定 TOCTOU | host allowlist + 私网判断 | 固定解析 IP、egress gateway |
| 文件 Repository 不支持并发 Worker | 单进程 CLI 使用 | PostgreSQL + Outbox |
| 无真实模型验证 | Judge transport test double | 内网模型集成测试 |
| Ragas/DeepEval 依赖重 | 独立临时环境 | 独立插件 Worker/镜像 |
| Agent Demo 是脚本化 | 明确标记 deterministic | 接入真实 LLM Agent |
| 人工标注和多裁判未实现 | 保留接口 | Phase 2+ |

## 7. 结论

关键架构边界已修正并落实为核心代码与自动化测试。当前实现可以作为 Phase 1B 的稳定起点，但不应被描述为生产级评测平台；数据库、队列、Web、真实模型和真实 Agent 仍是后续工作。
