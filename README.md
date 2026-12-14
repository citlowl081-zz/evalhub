# EvalHub

EvalHub 是面向 RAG、Agent、Agentic RAG 和通用 LLM 应用的可私有化统一评测中台。

当前完成 Phase 1A、Phase 1B、Phase 1C、Phase 2、Phase 3 和 Phase 4 工作台软件实现。
Phase 2 状态为：

```text
IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION
```

Phase 3 状态为：

```text
COMPLETED_WITH_LIMITATIONS
```

Phase 4 工作台状态为：

```text
IMPLEMENTED_PENDING_REVIEW_FIXES
```

真实 PostgreSQL、Redis、Celery、Outbox、Dispatcher 和 Recovery 闭环已验证；
公司真实 Chat、Judge、Embedding 和 Reranker 凭据尚未提供，因此不能宣称
真实模型验收完成。

Codex 首次接管审查发现 Host Allowlist 失败开放、未采集稳定性字段显示为 0、
Ragas 可选依赖错误分类、Phase Gate 覆盖不足和 Trace Tree 层级失真，Phase 4
当前为 `NEEDS FIX`。详见 `docs/reviews/2026-12-11-phase4-takeover.md`。

## 当前能力

- RAG、Agent 和通用 LLM 共用同一 Runner、Trial、ExecutionResult、EvaluationBatch、Score 和 RunSummary。
- TargetInput 与 EvaluationContext 隔离，黄金答案和标准上下文不传给普通 TargetAdapter。
- DatasetVersion、BenchmarkVersion、TargetVersion、EvaluatorVersion、JudgeConfigVersion、ModelProviderVersion 和 RunSpec 冻结。
- PostgreSQL 原子 Claim、Lease、Heartbeat、FencingToken、Transactional Outbox 和 Recovery。
- ExecutionResult 与评分持久化分离，重新评分不调用 Target、不覆盖旧 Score。
- `RETRIEVAL_ONLY`、`GENERATION_ONLY`、`END_TO_END` 三种 RAG 评测模式。
- BM25、向量检索、Hybrid RRF、可选 Reranker 和确定性 Extractive Fallback。
- Ragas 0.4.4 可选插件：Context Precision、Context Recall、Faithfulness、Answer Correctness、Answer Relevancy。
- DeepEval 4.3.7 可选 Agent 插件：Task Completion、Tool Correctness、Argument Correctness、Step Efficiency、GEval。
- OpenAI-compatible Tool Calling Agent Loop，保留脚本 Agent 作为确定性基线。
- Agent LLM/Tool/Step/Handoff/Trace、初始/终态环境和状态 Diff。
- HTTP 黑盒/白盒、Python Function 和 Offline Execution 接入。
- Tool/Step/Goal/Policy/Recovery 指标、隔离故障注入和隐式写幂等。
- 每 Case 多 Trial、pass@k、pass^k、工具/Token/延迟分布。
- 40 条未审核合成 Agent 候选集。
- Agent Trace Tree、稳定性、失败归因、兼容性和实验报告 API。
- OpenAI-compatible Chat、Embedding、Rerank Gateway，以及 Worker JudgeProvider。
- 40 条未审核 RAG 候选黄金集、控制变量实验、失败归因和报告扩展。
- Trial 级 PostgreSQL Advisory Slot，防止重复消息并发评分同一 Trial。
- FastAPI 项目级 Token、幂等、分页、OpenAPI 和统一错误协议。
- 非 root Docker Compose 部署，包含 API、Worker、Dispatcher、Recovery、PostgreSQL 和 Redis。

Phase 4 已包含 React 评测工作台，但独立审查仍为 `NEEDS FIX`。当前不包含生产
SSO/RBAC/RLS、Kubernetes、完整知识库平台、Multi-Agent 产品编排、
Agent-as-a-Judge 和 EvalScope/BFCL/tau-bench 全量集成。

## 快速开始

要求 Python 3.11-3.13、uv、Docker 和 Docker Compose。

```bash
uv sync --group ragas --group deepeval
uv run pytest -q -m 'not postgres and not e2e'
uv run ruff check .
```

启动完整后端：

```bash
docker compose up -d --build --wait
docker compose ps
```

入口：

- Swagger：`http://127.0.0.1:58000/docs`
- Health：`http://127.0.0.1:58000/api/v1/health`
- PostgreSQL：`127.0.0.1:55432`
- Redis：`127.0.0.1:56379`

开发默认 Admin Token 为 `dev-admin-token`，只用于本地环境。

## 评测工作台

前端在 `frontend/`。开发时由 Vite 把 `/api` 代理到 API，浏览器不直连公司模型。

```bash
cd frontend
npm ci
VITE_PROXY_TARGET=http://127.0.0.1:58010 npm run dev
```

本机如果要使用尚未打进 Compose 镜像的 Phase 4 接口，在仓库根目录另起 API，并继续使用已有 Worker：

```bash
uv run uvicorn evalhub.api.main:app --host 127.0.0.1 --port 58010
```

工作台地址是 `http://127.0.0.1:5173/`。Compose 中的 `web` 服务会在镜像重建后监听 `http://127.0.0.1:58080/`。本地登录账号是 `admin`，密码是 `admin`。这只是本机入口，不是企业账号体系。登录后按分类选择项目，项目里的会话记录来自已保存的评测任务。管理员令牌仍只用于接口创建项目，不写入浏览器。

前端检查：

```bash
cd frontend
npm run typecheck
npm test
npm run lint
npm run build
```

## 创建项目

```bash
curl -sS -X POST http://127.0.0.1:58000/api/v1/projects \
  -H 'X-Admin-Token: dev-admin-token' \
  -H 'Content-Type: application/json' \
  -d '{"name":"demo-project"}'
```

响应中的 Project Token 只返回一次，后续请求使用：

```bash
export PROJECT_ID='<project-id>'
export PROJECT_TOKEN='<project-token>'

curl -sS "http://127.0.0.1:58000/api/v1/projects/$PROJECT_ID" \
  -H "Authorization: Bearer $PROJECT_TOKEN"
```

## RAG + Agent E2E

容器化真实后端链路：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
uv run pytest -q -m e2e \
  tests/e2e/test_phase1b_e2e.py \
  tests/e2e/test_phase2_rag.py
```

该测试覆盖：

```text
FastAPI
  -> PostgreSQL Run/Trial/Outbox
  -> Dispatcher
  -> Redis/Celery
  -> shared EvaluationRunner
  -> ExecutionResult / Trace
  -> EvaluationBatch / Score
  -> RunSummary / Report
```

Phase 1B 使用真实本地 BM25 风格检索和隔离 Mock Tool Agent。Phase 2 使用
40 条候选 RAG 集。Phase 3 Agent E2E 每条 Case 运行 2 次 Trial，验证 Tool
Calling/Trace、稳定性、失败归因、DeepEval Tool Correctness 和重评分。

## Mock Judge E2E

Mock Judge 用于验证 Worker Provider 编排，不代表真实模型质量。在本地启动 API、Worker、Dispatcher 和 Mock OpenAI 服务：

```bash
uv run python scripts/mock_openai_server.py --port 59090
```

API/Worker 环境：

```bash
export EVALHUB_ALLOW_PRIVATE_TARGETS=true
export EVALHUB_ALLOWED_MODEL_HOSTS=127.0.0.1
export EVALHUB_MOCK_JUDGE_KEY=test-token
```

测试：

```bash
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58001 \
EVALHUB_MOCK_OPENAI_URL=http://127.0.0.1:59090 \
uv run pytest -q -m e2e tests/e2e/test_worker_judge_e2e.py
```

私网模型必须同时满足全局 `EVALHUB_ALLOW_PRIVATE_TARGETS=true` 和 ProviderVersion 的 `extraParams.allow_private_networks=true`。

## Ragas 可选组

```bash
uv sync --group ragas
uv run pytest -q -m ragas
```

Ragas 只作为 Evaluator 插件存在，不进入 Domain/Runner 核心依赖。未安装时确定性指标仍可运行。

## DeepEval 可选组

```bash
uv sync --group deepeval
uv run pytest -q -m deepeval tests/unit/test_deepeval_adapter.py
uv run python scripts/verify_optional_engines.py deepeval
```

DeepEval 只作为 Evaluator 插件存在，所有 Judge 调用必须经过现有
`JudgeProvider`，不能绕过平台 SecretRef 和 Host 策略。

## 数据库迁移

```bash
export EVALHUB_DATABASE_URL='postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub'
uv run alembic upgrade head
uv run alembic current
```

当前 Head：

```text
d4f8a1c63b20
```

禁止清空现有 PostgreSQL 卷。迁移前必须备份并确认回滚方案。

## 真实模型验证

```bash
EVALHUB_REAL_MODEL_BASE_URL=https://internal.example/v1 \
EVALHUB_REAL_CHAT_MODEL=chat-v1 \
EVALHUB_REAL_JUDGE_MODEL=judge-v1 \
EVALHUB_REAL_MODEL_API_KEY='<secret-from-authorized-source>' \
uv run python scripts/verify_real_models.py
```

Embedding 和 Reranker 有独立可选变量，缺失只跳过对应能力。当前无凭据时
脚本明确返回 `BLOCKED`，不会伪造通过。

## CLI 兼容

Phase 1A 文件状态 CLI 保留用于离线开发：

```bash
uv run evalhub run-rag --state .evalhub/state.json
uv run evalhub run-agent --state .evalhub/state.json
uv run evalhub list-runs --state .evalhub/state.json
uv run evalhub show-run --state .evalhub/state.json --run-id <run-id>
```

文件 Repository 只适用于单进程开发，不提供 PostgreSQL 分布式语义。

## 架构

```text
src/evalhub/
  domain/        领域 DTO、状态、哈希
  protocols/     Adapter/Evaluator/Judge/Environment/Repository
  runner/        统一执行、评分、聚合
  adapters/      HTTP、Python、Offline
  evaluators/    确定性指标、Judge 指标、Ragas/DeepEval Adapter
  judges/        OpenAI-compatible JudgeProvider
  models/        Chat/Embedding/Rerank Gateway
  persistence/   SQLAlchemy 模型与 PostgreSQL Repository
  services/      应用服务与事务编排
  api/           FastAPI
  worker/        Celery、Outbox、Recovery
  application/   Agent Trace、稳定性、实验比较与失败归因
  demos/         RAG/脚本 Agent/LLM Tool Calling Agent Demo
  repositories/  InMemory/File
```

核心约束：

- Runner 不依赖 FastAPI、SQLAlchemy、Celery、Redis、Ragas 或 DeepEval。
- Redis 只承担 Broker/短期协调，不承担正式账本。
- PostgreSQL 是唯一事实源。
- 不宣称对任意外部 Target 实现 Exactly Once。
- 同一 Trial 的执行/评分由 PostgreSQL Advisory Slot 串行化。
- 租约丢失后由 Recovery Worker 补偿，不重复使用过期 Claim。

## 最近验证结果

2026-12-11 Codex 接管审查：

```text
非 PostgreSQL/非 E2E:  134 passed, 24 deselected
PostgreSQL:            21 passed, 137 deselected
完整非 E2E:            155 passed, 3 deselected
前端 typecheck/test/lint/build: passed，11 tests
Phase Gate:            PASS 13/13，但未覆盖前端与镜像新鲜度
Compose E2E:           2 passed, 1 skipped；运行 API 不含 Phase 4 路由
浏览器:                总览与带“示例轨迹”标识的 Trace 页面已核对
```

正在运行的 Compose API 镜像还不包含 Phase 4 路由，真实模型验收仍然 BLOCKED。
Phase Gate 的 `PASS` 不能视为 Phase 4 完整容器验收。

## 已知限制

- 真实公司模型、Embedding、Reranker 凭据未提供，Phase 2 仍为待真实模型验证。
- 40 条 RAG 黄金集是 `UNREVIEWED_CANDIDATE`，需要业务专家审核。
- 40 条 Agent 用例是 `UNREVIEWED_SYNTHETIC`，不是公司业务黄金集。
- DeepEval Judge 指标和真实 LLM Agent 尚未完成真实模型验证。
- 无生产 SSO/RBAC/RLS。
- DNS pinning 尚未实现，私网访问仍依赖 Allowlist 和受控网络。
- Trace 与大响应仍存 PostgreSQL JSONB，未接入对象存储。
- Phase 4 工作台存在审查整改项 F-01 至 F-05，详见 Codex 接管报告。
- Multi-Agent 产品编排、Agent-as-a-Judge 和公开 Benchmark 执行器未实现。

详细设计与验证：

- `docs/18-rag-evaluation-implementation.md`
- `docs/19-rag-experiment-and-validation.md`
- `docs/20-agent-evaluation-implementation.md`
- `docs/21-agent-experiment-and-validation.md`
- `docs/16-deployment-and-testing.md`
- `docs/17-development-harness.md`
