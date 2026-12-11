# EvalHub Development Handoff

<!-- harness-meta
git_head: 9eddec686d0f92f3a85c828243f82980871867c1
worktree_fingerprint: a47ddd38b508470732f1be738ddd44211d0bc4f87cc5d5661327db3aec21f8ed
db_head: a9d2e4f6b801
last_verified_at: 2026-12-11T09:05:56.898387+00:00
-->

## 1. 项目目标

建设可私有化部署的 RAG、Agent、Agentic RAG 和通用 LLM 应用统一评测中台。

## 2. 当前阶段

Phase 1A、1B、1C、Phase 2、Phase 3 和 Phase 4 工作台软件实现已完成。

- Phase 2：`IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`
- Phase 3：`COMPLETED_WITH_LIMITATIONS`
- Phase 4：`NEEDS FIX`
- P4-FIX-01 / KI-018：`READY_FOR_REVIEW`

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
- 工作台导航、总览和 Trace Explorer 已按参考布局调整；示例轨迹与真实执行分开标记。

## 5. 正在进行

P4-FIX-01（F-01 / KI-018）实现完成，状态 `READY_FOR_REVIEW`。尚未经过 Codex 复核。
F-02 至 F-05 未开始。Phase 4 总体仍是 `NEEDS FIX`。

## 6. 下一步

1. 等待 Codex 复核 F-01。通过前不得把 KI-018 写成已通过审查。
2. 复核通过后再处理 F-02 至 F-05。
2. 提供公司 Chat、Judge、Embedding 和可选 Reranker 配置。
3. 重建 API 与 `web` 镜像后再跑容器 E2E。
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

2026-12-11 工作区冻结轮次，只记录本轮实际执行的命令：

```text
cd frontend && npm run typecheck   passed
cd frontend && npm test            3 files, 11 passed
cd frontend && npm run lint        passed
cd frontend && npm run build       passed
生产包告警：dist/assets/index-DxrC6Z-M.js 2,298.02 kB，gzip 741.30 kB
```

本轮没有运行容器 E2E、真实模型验证、Phase Gate 或浏览器验收。

2026-12-11 P4-FIX-01 实际执行：

```text
uv run pytest -q tests/unit/test_security_policy.py
  9 passed
uv run pytest -q -m 'not postgres and not e2e'
  141 passed, 25 deselected, 1 warning
uv run pytest -q -m postgres
  22 passed, 144 deselected
```

```text
uv run ruff check .                              passed
uv run python scripts/architecture_check.py      PASS
uv run python scripts/security_check.py          PASS
uv run python scripts/quality_gate.py --level task
  2026-12-11T08:53:56Z PASS
  6 PASS / 0 FAIL / 0 SKIP / 0 BLOCKED
  task_tests: 141 passed, 25 deselected, 1 warning
```

这不是 Phase Gate，也不是 Codex 对 F-01 的审查通过。
冻结轮次的前端检查和当时的 Task Gate 记录留在提交 `0e0b7e1`，不作为本次复跑。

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
