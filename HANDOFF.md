# EvalHub Development Handoff

<!-- harness-meta
git_head: 4cedf91c6eecee3aa5002ee1ebb7ca55a209b61d
worktree_fingerprint: 327e03cd06f9f191f04372acfbff163f2b6dbfebe3d210ee8c3d9e803d8c5400
db_head: a9d2e4f6b801
last_verified_at: 2026-12-11T01:32:58.319581+00:00
-->

## 1. 项目目标

建设可私有化部署的 RAG、Agent、Agentic RAG 和通用 LLM 应用统一评测中台。

## 2. 当前阶段

Phase 1A、Phase 1B、Phase 1C 和 Phase 2 软件实现完成。Phase 2 状态：

```text
IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION
```

不允许在缺少真实模型凭据时标记 Phase 2 完全完成，也不进入 Phase 3。

## 3. 当前任务与验收标准

当前任务：完成 Phase 2 最终回归、独立评审、文档、容器验收和 Handoff 收口。

验收标准：

- 非 PostgreSQL/非 E2E、PostgreSQL、Ragas 契约、Ruff、lock、build 通过。
- 真实 PostgreSQL + Redis + Celery 下 RAG/Agent/Mock Judge E2E 通过。
- 最终容器构建、Compose healthy、容器 E2E 通过。
- Critical/Important Review findings 清零或明确记录。
- 文档、Known Issues、Lessons Learned 和 Handoff 同步。

## 4. 已完成任务

- ModelProvider/Purpose/Capability 和不可变 ProviderVersion。
- OpenAI-compatible Chat、Embedding、Rerank Gateway。
- Worker JudgeProvider 注入、SecretRef、私网策略和并发槽位。
- RAG 三模式、检索各阶段上下文、实际生成上下文、Citations 和 Trace。
- Ragas 0.4.4 五个指标 Adapter 与 fake model 契约测试。
- BM25、Vector、Hybrid RRF、可选 Reranker 和确定性 Extractive Fallback。
- 40 条 RAG 候选黄金集及 SHA256 可复现生成脚本。
- 控制变量实验、失败归因、报告 token/latency/failureCategories。
- Trial/Run/Judge Provider Advisory Slot。
- 修复并发 MAIN Batch、租约二次异常、Trace flush、N/A incomplete 和 Provider hash 跨进程不稳定。
- `docs/18-rag-evaluation-implementation.md`、`docs/19-rag-experiment-and-validation.md`。

## 5. 正在进行

Phase 2 最终独立 Review 和文档指纹收口。无功能扩张。

## 6. 下一步

1. 处理独立 Reviewer 的 Critical/Important findings。
2. 重新运行相关检查和 Handoff metadata。
3. 提交 Phase 2 Git commit。
4. 提供真实公司模型凭据后执行 Phase 2 真实验收。

## 7. 重要架构约束

- RAG、Agent 和 LLM 共用 Runner、Trial、ExecutionResult、EvaluationBatch 和 Score。
- TargetAdapter 不接收黄金答案或标准上下文。
- PostgreSQL 是唯一事实源；Redis/Celery 不是账本。
- 同一 Trial 的执行/评分必须获取 PostgreSQL Advisory Slot。
- 租约丢失由 Recovery Scanner 补偿，不使用过期 Claim 二次 retry。
- 私网模型需要全局开关和 Provider 显式参数双重允许。
- Ragas 是可选 Evaluator 插件，不进入核心 Domain/Runner 依赖。
- 第三方指标异常不得转换为 0 分。

## 8. 环境与服务状态

- API：`http://127.0.0.1:58000`
- OpenAPI：`http://127.0.0.1:58000/docs`
- Compose：api、worker、dispatcher、recovery、postgres、redis 均为 healthy。
- 最终镜像：`evalhub-phase2-test`，已 tag 到 Compose 四个服务镜像名。
- 本地临时 API/Worker/Mock 服务已停止，无重复消费者。

## 9. 数据库迁移版本

当前 Head：

```text
a9d2e4f6b801
```

禁止清空 PostgreSQL 卷或删除历史评测数据。

## 10. 启动命令

```bash
docker compose up -d --wait --no-build
```

原生 Docker build：

```bash
docker build --progress=plain -t evalhub-phase2-test .
docker tag evalhub-phase2-test evalhub-api:latest
docker tag evalhub-phase2-test evalhub-worker:latest
docker tag evalhub-phase2-test evalhub-dispatcher:latest
docker tag evalhub-phase2-test evalhub-recovery:latest
docker compose up -d --wait --no-build --force-recreate api worker dispatcher recovery
```

## 11. 测试命令

```bash
uv run ruff check .
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
uv run pytest -q -m ragas tests/unit/test_ragas_native.py
uv lock --check
uv build
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e \
  tests/e2e/test_phase1b_e2e.py \
  tests/e2e/test_phase2_rag.py
```

Mock Judge E2E 需要本地 API、Worker、Dispatcher、Mock Server 和：

```text
EVALHUB_ALLOW_PRIVATE_TARGETS=true
EVALHUB_ALLOWED_MODEL_HOSTS=127.0.0.1
EVALHUB_MOCK_JUDGE_KEY=test-token
```

## 12. 最近验证结果

2026-12-10：

```text
非 PostgreSQL/非 E2E:  83 passed, 23 deselected
PostgreSQL:            20 passed, 86 deselected
Ragas 原生契约:         6 passed
本地 RAG/Agent E2E:     2 passed
Mock Judge E2E:         1 passed
最终容器 E2E:           2 passed
Ruff:                  passed
uv lock --check:       passed
uv build:              passed
架构检查:               passed
安全检查:               passed
```

最终容器 Run：

- RAG：`39c3e5cd-b744-415f-917b-061ce897523c`。
- Agent：`532e4108-bdff-4eee-93a9-c1fdeb04962e`。
- Phase 2 BM25：`3d5f4124-d056-4195-83d5-85c3bdbdc873`。

Mock Judge Run：

```text
2e38aa70-a6a6-4238-bbbd-62d0dfddc8c6
```

## 13. 当前已知问题

- 真实公司模型、Embedding、Reranker 凭据缺失。
- Ragas 只完成 fake model 契约验证。
- 40 条黄金集仍为 `UNREVIEWED_CANDIDATE`。
- DNS pinning、SSO/RBAC/RLS、对象存储和正式前端未实现。
- 大规则集公平调度和大规模多项目配额仍属于 Phase 3。

详见 `docs/engineering/KNOWN_ISSUES.md`。

## 14. 阻塞项

真实模型验收 BLOCKED。`scripts/verify_real_models.py` 当前明确返回缺少：

```text
EVALHUB_REAL_MODEL_BASE_URL
EVALHUB_REAL_JUDGE_MODEL
```

## 15. 最近 Git 基线

Phase 1C 归档基线：

```text
4cedf91 docs: archive Phase 1C handoff
```

Phase 2 提交将在最终检查通过后创建。

## 16. 重要变更文件

- `src/evalhub/domain/models.py`
- `src/evalhub/models/gateway.py`
- `src/evalhub/evaluators/ragas_adapter.py`
- `src/evalhub/evaluators/rag.py`
- `src/evalhub/demos/advanced_rag.py`
- `src/evalhub/application/rag_attribution.py`
- `src/evalhub/persistence/postgres.py`
- `src/evalhub/persistence/tables.py`
- `src/evalhub/worker/factory.py`
- `src/evalhub/worker/tasks.py`
- `migrations/versions/e2a4c6d8f901_phase2_model_and_rag_contracts.py`
- `migrations/versions/f7b9c1d2e304_repair_phase2_frozen_hashes.py`
- `migrations/versions/a9d2e4f6b801_finalize_result_uniqueness.py`
- `data/rag_golden_candidate.jsonl`
- `docs/18-rag-evaluation-implementation.md`
- `docs/19-rag-experiment-and-validation.md`

## 17. 下一会话恢复说明

先读取 `AGENTS.md`、`GOALS.md`、`HANDOFF.md`、Known Issues 和 Lessons Learned，再运行：

```bash
docker compose ps
uv run python scripts/quality_gate.py --level task
```

不要清空 PostgreSQL 卷，不要删除历史评测数据，不要在缺少真实模型凭据时宣称 Phase 2 完成，也不要进入 Phase 3。
