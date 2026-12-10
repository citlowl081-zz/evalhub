# 10 分阶段开发任务及验收标准

> 状态：第一阶段方案稿  
> 前置条件：本套 10 份文档评审通过后再初始化项目  
> 团队假设：3-5 名后端/平台工程师，1 名前端在 UI 阶段加入，另有兼职测试/安全/业务专家

> Phase 1A 修正：实际开发顺序与 MVP 收敛范围以 `docs/12-mvp-implementation-plan.md` 为准。本文件保留后续基础设施、前端和生产化路线。

## 1. 交付路线

```text
Phase 0  方案确认与约束冻结
   ↓
Phase 1  MVP 基座：领域模型 + API + Postgres + Redis + Worker
   ↓
Phase 2  RAG Demo 闭环
   ↓
Phase 3  Agent Demo + 统一引擎验证
   ↓
Phase 4  外部评测引擎与 Benchmark 接入
   ↓
Phase 5  企业治理、前端、可观测与生产加固
```

每个 Phase 必须有可运行产物和验收清单，不以“代码已写”当作完成。

## 2. Phase 0：方案确认

### 目标

把未确认需求、平台边界和外部依赖收敛，避免在代码中反复推翻核心模型。

### 任务

1. 评审 10 份文档，确认核心抽象、状态机、评分语义和 MVP 范围。
2. 确认现有 SSO、数据库、对象存储、模型服务、Sandbox 和 MLflow/Langfuse 资产。
3. 选定 Demo A 知识库和 Demo B Mock 业务域。
4. 确认许可证边界，尤其是 Langfuse EE 和公开 Benchmark 数据。
5. 为关键架构决策建立 ADR，至少覆盖：
   - 自研编排 + 外部引擎集成，不 fork 单平台。
   - PostgreSQL + Redis + 对象存储。
   - ExecutionResult 与 Score 分账。
   - Agent 多路径终态优先。
   - 默认 Sandbox/网络策略。

### 交付

- 已签字的架构方案/评审记录。
- 资产依赖清单。
- Demo 数据与业务规则样例。
- 风险登记表和 owner。
- 项目目录和分支规范。

### 验收

- 所有 P0 待确认项有结论或明确延期理由。
- 明确哪些外部能力“集成”而不“自研”。
- 确认两份 Demo 的共同协议和验收用例。

### 估算

1 周，包含评审和修订。

## 3. Phase 1：MVP 基座

### 目标

建立能承载 RAG/Agent 共用的最小控制面与执行面，不追求完整 UI。

### 建议仓库结构

```text
evalhub/
  pyproject.toml
  alembic.ini
  src/evalhub/
    api/
    application/
    domain/
    infrastructure/
    workers/
    plugins/
    protocols/
  tests/
    unit/
    integration/
    contract/
  demos/
    rag/
    agent/
  deploy/
    docker-compose.yml
    otel-collector.yml
  docs/
```

目录只是实现建议，领域边界不得因目录方便被破坏。

### 后端任务

| 编号 | 任务 | 交付 |
|---|---|---|
| P1-01 | 初始化 FastAPI、Pydantic、SQLAlchemy、Alembic | 本地启动和迁移可用 |
| P1-02 | 实现 Organization/Project/User 映射和基础 RBAC | 项目隔离 API |
| P1-03 | 实现 Dataset/DatasetVersion/TestCase | 导入、校验、发布 |
| P1-04 | 实现 Benchmark/BenchmarkVersion 和 case 冻结 | 固定 manifest |
| P1-05 | 实现 Target/TargetVersion/Adapter Registry | HTTP/OpenAI-compatible 最小 Adapter |
| P1-06 | 实现 Evaluator/JudgeProvider/版本模型 | 规则与结构化 Judge 原型 |
| P1-07 | 实现 Experiment/Run/Trial/Attempt 状态机 | 可创建和查询 Run |
| P1-08 | 实现 Redis/Celery Worker、租约和幂等 | Trial 可执行、可恢复 |
| P1-09 | 实现 ExecutionResult/Artifact/Trace 基础 | 原始结果持久化 |
| P1-10 | 实现 EvaluationResult/Score | 独立评分和重评分骨架 |
| P1-11 | 实现统一错误模型和 Run 事件 | SSE/轮询可见进度 |
| P1-12 | Docker Compose 和开发脚本 | 一条命令启动 |

### 前端任务

MVP 可只做最小 API/CLI 或简单开发页：

- Dataset 导入状态。
- Run 创建与进度。
- Trial 详情和原始/评分对照。
- Score 状态/错误/不适用统计。

### 测试

- 领域状态机单元测试。
- 数据库迁移和唯一约束测试。
- Postgres/Redis/Celery 集成测试。
- 租约过期和重复消息测试。
- API 权限/错误格式测试。

### 验收

1. 从空数据库执行迁移并启动服务。
2. 创建 DatasetVersion 和 BenchmarkVersion，发布后内容不可变。
3. 创建 Run、Trial，Worker 执行一个假 Target，并提交 ExecutionResult/Score。
4. 杀死 Worker 后同一 Trial 可恢复，不产生重复有效 Attempt。
5. 所有 Score 带 EvaluatorVersion 和错误/不适用状态。
6. API 返回稳定错误结构和分页。

### 估算

3-5 周（3 名后端 + 0.5 名测试）。

## 4. Phase 2：RAG Demo 闭环

### 目标

用真实文档、真实检索和真实生成验证平台不是“手工打分器”。

### 任务

| 编号 | 任务 | 交付 |
|---|---|---|
| P2-01 | 导入 Demo 文档与黄金问题 | DatasetVersion |
| P2-02 | 实现本地检索服务/向量库或混合检索 | 实际 chunk/rank/score |
| P2-03 | 实现 OpenAI-compatible 生成 Target | 真实答案与引用 |
| P2-04 | 实现 RAG ExecutionResult 映射 | 上下文、答案、引用、Trace |
| P2-05 | 接入 Recall/Precision/MRR/NDCG 的确定性实现 | 检索指标 |
| P2-06 | 接入 Ragas Context Precision/Recall/Faithfulness | 生成与上下文指标 |
| P2-07 | 实现 Answer Correctness/Answer Relevancy 版本化配置 | 指标配置与结果 |
| P2-08 | 实现标准上下文替换实验 | Generation-only 控制变量 |
| P2-09 | 实现 Judge Schema 与错误映射 | Judge 失败不产生 0 |
| P2-10 | 实现独立重评分 | 不改 ExecutionResult |
| P2-11 | 生成最小 RAG 报告 | 有效/错误/不适用统计 |

### 验收

1. 实际检索结果为空、模型超时、Judge 非法 JSON 分别显示错误，不显示伪造分数。
2. 每个回答能展示实际 retrieval、答案、引用和至少一条 Trace。
3. 至少三项指标可重复运行，指标版本和 Judge 配置可追溯。
4. 用标准上下文替换实际上下文后，系统能展示生成分变化，且不重新检索。
5. 重新评分不调用 Target，旧 Score 不删除，新 Score 可追溯。
6. 报告中不把 `NOT_APPLICABLE` 或错误样本算入有效分母。

### 估算

2-4 周（2 名后端 + 1 名检索/算法工程师）。

## 5. Phase 3：Agent Demo 与统一引擎验证

### 目标

证明 RAG 与 Agent 使用同一 Runner、Trial、ExecutionResult、EvaluationResult 和 Score，而不是两套系统。

### 任务

| 编号 | 任务 | 交付 |
|---|---|---|
| P3-01 | 建立 Mock 业务数据库与快照 | 可重置环境 |
| P3-02 | 实现 3-5 个 Mock Tools | READ/WRITE、Schema、错误注入 |
| P3-03 | 实现 Agent Target Adapter | 多轮 Tool 调用与 Trace |
| P3-04 | 实现 `AgentEnvironment` 生命周期 | create/reset/snapshot/assert/destroy |
| P3-05 | 实现终态断言 DSL/Evaluator | DB/JSON/业务规则 |
| P3-06 | 实现 Tool Selection/Argument Correctness | 过程评分 |
| P3-07 | 实现 Recovery/Efficiency/Stability | 诊断指标 |
| P3-08 | 实现不同路径同终态案例 | 验证非唯一轨迹 |
| P3-09 | 实现最终文字合理但终态失败案例 | 验证非文字判定 |
| P3-10 | 实现 Agent 取消/超时/容器清理 | 无孤儿环境 |
| P3-11 | 与 RAG 共用 Run 和评分表 | 统一数据协议验证 |

### 验收

1. Demo 每个 Trial 使用独立环境，初始状态 hash 可验证。
2. Agent 最终文字不作为唯一完成证据。
3. 两条不同工具路径得到同一业务终态时均可通过。
4. 最终文字看似正确但环境终态错误时必须失败。
5. Tool 错误可恢复时记录 Recovery，不可恢复时记录执行/环境错误。
6. 取消或 Worker 崩溃后环境能被清理，重复 Attempt 不重复计入。
7. RAG Demo 和 Agent Demo 的 Trial 在同一数据库表中可查询、对比和重评分。

### 估算

3-5 周（3 名后端/平台 + 1 名业务专家 + 1 名测试）。

## 6. Phase 4：Benchmark 与外部引擎接入

### 目标

从“两个 Demo”扩展到可配置的公开和私有评测资产。

### 任务

1. 实现 EngineAdapter 协议和 Sidecar Worker。
2. 接入 EvalScope 公开 Benchmark 适配器。
3. 接入 Inspect AI Task/Eval Log 适配器。
4. 接入 Promptfoo TestSuite 与 Result 适配器。
5. 接入 tau2 Task/Runner/Reward 适配器。
6. 将 Ragas/DeepEval 放到独立 evaluator extra/worker 镜像。
7. 建立版本兼容矩阵和 fixture。
8. 实现 Benchmark 导入预检、许可证元数据和来源追踪。
9. 实现 BenchmarkVersion diff 和 Run 可比性检查。
10. 失败样本回流到候选黄金集。

### 验收

1. 外部 Engine 不可用时不影响已有 Run 查询和重评分。
2. 外部输出映射后，执行错误/评分错误/不适用状态明确。
3. 同一 BenchmarkVersion 在新旧引擎版本下不会静默比较。
4. 公开 Benchmark 来源、许可证、数据 revision 和参数可查。
5. 至少一个公开 Benchmark 和一个私有黄金集完成无伪造结果的端到端 Run。
6. 外部引擎结果有原始 Artifact 和标准化结果双份证据。

### 估算

4-6 周（2-3 名工程师，按引擎逐个交付）。

## 7. Phase 5：企业治理与生产加固

### 目标

达到可试点的安全、可用性和运维标准，不追求全网全量上线。

### 任务

1. 完整 React + Ant Design + ECharts 管理界面。
2. OIDC/公司 RBAC、字段脱敏、审计与合规导出。
3. MinIO/S3 Artifact 生命周期和跨区备份。
4. Agent Sandbox gVisor/VM/远程沙箱选项。
5. 成本配额、项目预算、告警和账单视图。
6. OpenTelemetry Collector、指标、日志、Trace 看板。
7. MLflow 和 Langfuse 可选 exporter。
8. Run 对比、失败归因、回归门禁和审批。
9. 人工标注队列、多人仲裁和黄金样本发布流。
10. 生产级压测、故障注入、DR 演练和 SBOM。

### 验收

1. 公司 SSO 可完成认证和项目级授权。
2. 跨项目/字段越权测试通过。
3. Agent 默认无互联网和未授权写权限。
4. 关键审计动作可追溯，密钥不进入日志/对象/数据库。
5. Worker 故障、Redis 重连、容器孤儿清理、Webhook 死信测试通过。
6. 备份恢复后 Run/Trial/Score 可通过审计核对。
7. 首批业务团队完成一次真实回归和发布门禁。

### 估算

6-10 周，取决于公司基础设施和前端范围。

## 8. 里程碑与 DoD

| 里程碑 | 日期 | 必须包含 |
|---|---|---|
| M0 方案确认 | Phase 0 末 | 10 份文档和 ADR 签字 |
| M1 基座可跑 | Phase 1 末 | Run/Trial/Score 真实落库 |
| M2 RAG Demo | Phase 2 末 | 真实检索+生成+指标 |
| M3 Agent Demo | Phase 3 末 | Mock Tool+环境终态+统一表 |
| M4 外部引擎 | Phase 4 末 | 至少一个外部 Benchmark |
| M5 试点 | Phase 5 末 | SSO、隔离、审计、回归门禁 |

每个里程碑的 Definition of Done：

- 代码、迁移、配置和文档已提交。
- 单元/集成/契约测试通过。
- 失败路径和不适用状态有测试。
- Demo/运行命令可重复。
- 没有硬编码模拟分数。
- 许可证和依赖清单已更新。
- 已知限制和未完成项明确列出。

## 9. 测试与质量策略

### 9.1 测试金字塔

- 领域单元测试：纯逻辑、状态、公式、版本。
- Adapter 契约测试：统一 ExecutionResult。
- Engine 兼容测试：固定输入/输出 Schema。
- API 集成测试：真实 Postgres/Redis。
- Worker 故障注入：崩溃、超时、取消、重复消息。
- E2E：两个 Demo。
- 安全：越权、Prompt Injection、沙箱和脱敏。

### 9.2 不可省略的测试

1. `NOT_APPLICABLE` 不进入质量分母。
2. Judge 非法输出不成为 0 分。
3. `spec_hash` 变化阻止静默实验比较。
4. 已发布 DatasetVersion 不可编辑。
5. 同一 idempotency key 不重复创建 Run。
6. Attempt 过期后旧 Worker 提交被拒。
7. Environment 在成功/失败/取消三个分支均销毁。
8. RAG 和 Agent 均使用同一核心表。

## 10. 资源与估算

假设 3-5 人团队：

| 阶段 | 人力周（约） | 说明 |
|---|---:|---|
| Phase 0 | 4-6 | 评审、环境确认、业务样本准备 |
| Phase 1 | 12-20 | 后端和基础设施为主 |
| Phase 2 | 6-12 | RAG/算法/评测联调 |
| Phase 3 | 12-20 | Agent、Mock 环境、安全和恢复 |
| Phase 4 | 8-18 | 按外部引擎逐个接入 |
| Phase 5 | 18-40 | 前端、权限、运维和生产化 |

总周期取决于外部身份、对象存储、Sandbox 和 UI 的范围。第一阶段不应同时启动所有外部引擎；优先 Ragas/DeepEval 与一个公开执行引擎，避免团队在集成矩阵上失去主线。

## 11. 风险缓冲

| 风险 | 提前动作 |
|---|---|
| Judge 质量不稳 | 先做小规模人工校准和确定性规则 |
| RAG 知识库无稳定 ID | 先建立 chunk 标识规范和导入适配 |
| Agent 环境协议不统一 | 把 Environment/Tool 适配独立成 SDK，不塞进 Runner |
| 外部 Engine 版本漂移 | 锁版本、建 fixture、保留旧镜像 |
| 权限/合规审批慢 | Phase 0 就拉安全/法务参与 |
| UI 范围膨胀 | MVP 以 API/最小页面验证闭环，先做 Run/Trial 对比 |

## 12. 下一步决策门

在开始项目初始化前，需要确认：

1. 本文档的推荐路线 C 是否批准。
2. `ExecutionResult` 与 `EvaluationResult` 分账是否接受。
3. Agent 默认 Sandbox 等级和网络策略。
4. RAG/Agent 两个 Demo 的业务场景。
5. 外部 Judge 是否允许发送到内部模型网关。
6. 第一阶段是否只交付 API/CLI，还是包含最小 UI。
7. 公司已有 MLflow/Langfuse 的复用方式。

确认后进入 Phase 1，不在本阶段提前开发完整平台。
