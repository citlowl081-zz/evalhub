# EvalHub Development Handoff

<!-- harness-meta
git_head: aed262b81e71c084ae6e79e70a55612e74cd31f4
worktree_fingerprint: 9a062a59a6f8f35c200ea21b85b5f228459c8d90dfb44566827ecbf5cf925789
db_head: a9d2e4f6b801
last_verified_at: 2026-12-11T02:25:04.246033+00:00
-->

## 1. 项目目标

建设可私有化部署的 RAG、Agent、Agentic RAG 和通用 LLM 应用统一评测中台。

## 2. 当前阶段

Phase 1A、1B、1C、Phase 2、Phase 3 和 Phase 4 工作台软件实现已完成。

- Phase 2：`IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`
- Phase 3：`COMPLETED_WITH_LIMITATIONS`
- Phase 4：`COMPLETED_WITH_LIMITATIONS`

## 3. 当前任务与验收标准

当前任务：Phase 4 评测工作台。Phase 3 已做接管复查，并修正 pass@k 分母。

验收标准：

- Agent 协议、Tool Calling Agent Loop、外部 Target、DeepEval、
  确定性指标、故障注入、稳定性、数据集、失败归因和 API 完成。
- 历史 RAG/Agent 回归、PostgreSQL、Ragas、DeepEval 契约和容器 E2E 通过。
- 真实模型不可用时不伪造结果。
- 文档、Known Issues、Lessons Learned、HANDOFF 和 CURRENT_TASK 同步。

## 4. 已完成任务

- Agent 多轮消息、LLM/Tool/Step/Handoff/Trace/环境前后状态协议。
- Phase 2 ExecutionResult 哈希向后兼容。
- OpenAI-compatible Tool Calling Agent Loop 和工具 Schema 校验。
- 配置化步数、工具调用数、Token 预算、超时和结束原因。
- HTTP 黑盒/白盒、Python Function、Offline Execution 接入。
- DeepEval 4.3.7 可选插件：Task Completion、Tool Correctness、
  Argument Correctness、Step Efficiency、GEval。
- Goal、Policy、Tool/Step/Efficiency/Recovery 等确定性指标。
- Mock Tool 故障注入、响应丢失幂等和恢复测试。
- 多 Trial、pass@k、pass^k、工具/Token/延迟分布。
- 40 条 `UNREVIEWED_SYNTHETIC` Agent 候选集。
- Agent Trace Tree、稳定性、失败归因、兼容性、环境配置和报告 API。
- 无数据库结构变化，未覆盖历史评分数据。
- Phase 4 工作台、评测查看接口、分页修正和 Cursor 项目规则。

## 5. 正在进行

Phase 4 工作台实现已停止扩张。真实模型验收和 Compose 镜像重建尚未做。

## 6. 下一步

1. 提供公司 Chat、Judge、Embedding 和可选 Reranker 配置。
2. 重建 API 与 `web` 镜像后再跑容器 E2E。
3. 由业务专家审核 RAG 和 Agent 候选集。
4. 不要自动进入 Phase 5。

## 7. 重要架构约束

- RAG、Agent 和 Agentic RAG 共用 Runner、Trial、ExecutionResult、
  EvaluationBatch、EvaluationResult 和 Score。
- TargetAdapter 不接收黄金答案、标准上下文和预期终态。
- ExecutionResult 提交后不可变；重新评分不调用 Target。
- Runner 独立读取环境终态，Target 自报终态不可信。
- 缺失可观测数据使用 `None`/`DATA_MISSING`，空列表表示已采集为空。
- DeepEval/Ragas 都是可选 Evaluator 插件，不进入 Domain/Runner 核心依赖。
- DeepEval Judge 调用必须经过平台 JudgeProvider 和 SecretRef。
- PostgreSQL 是事实源，Redis/Celery 不是账本。
- 同一 Trial 使用 PostgreSQL Advisory Slot，不使用进程内锁。

## 8. 环境与服务状态

- API：`http://127.0.0.1:58000`
- OpenAPI：`http://127.0.0.1:58000/docs`
- Compose：api、worker、dispatcher、recovery、postgres、redis 均 healthy。
- Phase 3 镜像：`evalhub-phase3-test`。
- 测试后已恢复安全默认：未保留私网放行和 Mock Judge Secret。
- 本地 Mock OpenAI 服务已停止。

## 9. 数据库迁移版本

```text
a9d2e4f6b801
```

Phase 3 使用既有 JSONB 负载，无新 Alembic revision。

## 10. 启动命令

```bash
docker compose up -d --wait --no-build
```

构建：

```bash
docker build --progress=plain -t evalhub-phase3-test .
docker tag evalhub-phase3-test evalhub-api:latest
docker tag evalhub-phase3-test evalhub-worker:latest
docker tag evalhub-phase3-test evalhub-dispatcher:latest
docker tag evalhub-phase3-test evalhub-recovery:latest
docker compose up -d --wait --no-build --force-recreate api worker dispatcher recovery
```

## 11. 测试命令

```bash
uv sync --group ragas --group deepeval
uv run ruff check .
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
uv run pytest -q -m ragas tests/unit/test_ragas_native.py
uv run pytest -q -m deepeval tests/unit/test_deepeval_adapter.py
uv lock --check
uv build
```

容器 E2E：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e \
  tests/e2e/test_phase1b_e2e.py \
  tests/e2e/test_phase2_rag.py
```

Mock Judge E2E 需要临时开启私网和测试 Secret，测试后必须恢复默认：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
EVALHUB_MOCK_OPENAI_URL=http://127.0.0.1:59090 \
EVALHUB_PROVIDER_MOCK_URL=http://host.docker.internal:59090 \
  uv run pytest -q -m e2e tests/e2e/test_worker_judge_e2e.py
```

## 12. 最近验证结果

2026-12-11 Phase 4：

```text
非 PostgreSQL/非 E2E:  134 passed, 24 deselected
PostgreSQL:            21 passed, 137 deselected
前端:                  typecheck/lint/build passed，11 tests
本机 API + Docker Worker 冒烟: RAG COMPLETED，Agent COMPLETED
浏览器:                项目创建和 RAG 候选集载入已核对
容器 E2E:              本轮未重跑
真实模型:              BLOCKED
```

本轮冒烟 Run 由 `scripts/phase4_workspace_smoke.py` 打到本机 Phase 4 API，
并由已经在运行的 Docker Worker 执行。RAG 指标为 recall/precision/mrr/ndcg。
Agent 样本是候选集第一条，任务成功率为 0，pass@k 为 0，validTrials 为 2。
这是实测结果，不是历史容器报告。

## 13. 当前已知问题

- 公司真实 Chat/Judge/Embedding/Reranker 凭据缺失。
- 真实 LLM Agent Tool Calling 未完成公司模型验收。
- DeepEval Judge 指标未完成真实模型稳定性/成本验证。
- 40 条 Agent 用例是合成候选，不是公司业务黄金集。
- 真实 RAG 黄金集仍待业务专家审核。
- DNS pinning、SSO/RBAC/RLS、对象存储和正式前端未实现。

详见 `docs/engineering/KNOWN_ISSUES.md`。

## 14. 阻塞项

真实模型验收 BLOCKED。当前缺少：

```text
EVALHUB_REAL_CHAT_MODEL
EVALHUB_REAL_JUDGE_MODEL
EVALHUB_REAL_MODEL_BASE_URL
EVALHUB_REAL_MODEL_API_KEY
```

Embedding 和 Reranker 配置是可选项，缺失只跳过对应能力，不阻塞非依赖任务。

## 15. 最近 Git 基线

接管基线：

```text
aed262b docs: finalize phase 2 handoff
```

Phase 3 变更当前位于 `main` 工作区，等待人工评审。最终提交状态以本文件
metadata 的 `git_head` 和实际 `git status` 为准。

## 16. 重要变更文件

- `src/evalhub/domain/models.py`
- `src/evalhub/runner/engine.py`
- `src/evalhub/demos/llm_agent.py`
- `src/evalhub/demos/agent.py`
- `src/evalhub/environments/mock.py`
- `src/evalhub/evaluators/agent.py`
- `src/evalhub/evaluators/deepeval_adapter.py`
- `src/evalhub/application/agent_stability.py`
- `src/evalhub/application/agent_attribution.py`
- `src/evalhub/application/agent_observability.py`
- `src/evalhub/adapters/http.py`
- `src/evalhub/adapters/offline.py`
- `src/evalhub/api/routes.py`
- `src/evalhub/services/evalhub.py`
- `src/evalhub/worker/factory.py`
- `data/agent_candidate.jsonl`
- `scripts/generate_agent_candidate_dataset.py`
- `scripts/verify_real_models.py`
- `docs/20-agent-evaluation-implementation.md`
- `docs/21-agent-experiment-and-validation.md`
- `docs/adr/ADR-008-agent-observability-and-evidence-first-failure-attribution.md`

## 17. 下一会话恢复说明

先读取：

1. `AGENTS.md`
2. `GOALS.md`
3. `CURRENT_TASK.md`
4. `HANDOFF.md`
5. `docs/engineering/KNOWN_ISSUES.md`
6. `docs/engineering/LESSONS_LEARNED.md`
7. `docs/20-agent-evaluation-implementation.md`
8. `docs/21-agent-experiment-and-validation.md`

然后执行：

```bash
docker compose ps
uv run python scripts/quality_gate.py --level task
```

不得把 Mock Judge、脚本 Agent 或 deterministic fixture 表述为真实模型结果。
Phase 4 工作台已经实现。不要自动进入 Phase 5。
