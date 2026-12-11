# EvalHub Goals

> 本文件只记录已批准目标、验收边界和路线图。建议功能与未来规划不得自动视为当前范围。

## 最终产品目标

EvalHub 是公司内部可私有化部署的 RAG、Agent、Agentic RAG 与通用 LLM 应用统一评测中台，负责：

- 冻结数据集、Benchmark、Target、Evaluator、Judge 和运行配置版本。
- 使用统一 Runner、PostgreSQL 账本、Redis/Celery Worker 和 Transactional Outbox 执行评测。
- 分离原始执行结果与评分结果，支持独立重评分、实验对比和失败归因。
- 支持黑盒/白盒、RAG/Agent、规则/LLM Judge/人工评测。
- 提供企业级项目隔离、安全边界、可靠性和可审计能力。

## 当前批准阶段

```text
Phase 1C + Phase 2
```

### Phase 1C 目标

建设 Development Harness、真实 Codex Hooks、Quality Gate、持久化开发上下文、自审循环和 Handoff 机制。

验收：

- 本地 Git 基线与项目级 Hooks 可用。
- AGENTS、GOALS、HANDOFF、Lessons Learned、Known Issues、ADR 齐全。
- Quick/Task/Phase/Release Gate 均为真实可执行脚本。
- 隔离 fixture 能证明质量门禁可发现测试失败、Handoff 过期和架构违规。
- Hooks 有明确执行上限，不会无限触发。
- Phase 1A/1B 回归测试通过。

### Phase 2 目标

在现有平台上实现真实 RAG 评测能力：

- 独立 Target/Judge/Embedding 模型 Provider 配置与能力查询。
- Worker JudgeProvider 编排和独立并发限制。
- Ragas 可选插件及五个首批 RAG 指标。
- Retrieval-only、Generation-only、End-to-End 三种评测模式。
- 企业 RAG HTTP/离线 Trace 接入和字段兼容性检查。
- 轻量真实 RAG Demo：BM25、Embedding、Hybrid、RRF、可选 Reranker。
- 30-50 条可审查 RAG 候选黄金集。
- 控制变量实验、基础失败归因和报告扩展。
- 真实模型测试入口及明确 BLOCKED/SKIPPED 状态。

Phase 2 完整完成条件：确定性测试、真实 PostgreSQL/Redis/Celery E2E 和真实模型验收均通过。缺少公司模型凭据时，状态只能标记为：

```text
IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION
```

当前实现进度：

- 已完成 Model Provider、Worker JudgeProvider、Ragas 0.4.4 Adapter、RAG 三模式契约。
- 已完成 BM25/向量/Hybrid RRF/可选 Reranker RAG Demo、实际上下文和 Trace 持久化。
- 已完成 40 条 `UNREVIEWED_CANDIDATE` RAG 候选集、控制变量实验和确定性失败归因。
- 已完成 PostgreSQL Trial/Run/Judge Provider Advisory Slot、评分幂等与租约丢失恢复测试。
- 已通过真实 PostgreSQL/Redis/Celery 的 RAG、Agent 和 Mock Judge E2E。
- 真实公司 Chat/Embedding/Reranker 凭据仍缺失，Phase 2 保持 `IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`。

## 当前阶段非目标

- 完整 React 正式前端。
- DeepEval 全量 Agent 指标。
- 真实多 Agent 编排或 Coding Agent 沙箱。
- Agent-as-a-Judge。
- 全量 EvalScope Benchmark。
- Kubernetes。
- 企业级 SSO、OIDC、RBAC、RLS。
- 完整知识库、OCR、文档管理平台。
- 大规模公开 Benchmark 平台。

## 路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 0 | 技术调研和架构方案 | 已完成 |
| Phase 1A | 统一 Runner 与确定性 Demo | 已完成 |
| Phase 1B | PostgreSQL/API/Worker/Compose | 已完成 |
| Phase 1C | Development Harness 与质量门禁 | 已完成 |
| Phase 2 | 真实 RAG 评测与 Ragas/Model Provider | 软件实现完成，待真实模型验证 |
| Phase 3 | 正式前端、企业治理、真实 Agent 扩展 | 未批准 |
| Phase 4 | 更多公开 Benchmark、生产可观测性和规模化 | 未来规划 |

## 变更原则

- 只有用户明确批准，才能新增阶段目标或降低验收标准。
- 当前阶段发现的问题先记录，不得用范围扩张掩盖。
- 真实模型、PostgreSQL、Redis、Celery 和测试替身必须分别报告。
- 不把计划功能写成已完成，不把替代验证写成真实验证。
