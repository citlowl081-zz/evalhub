# EvalHub Development Handoff

<!-- harness-meta
git_head: 6e4d21769ebb7a959c0fd15f89c490af3e04c3b4
worktree_fingerprint: 89062a0a8abdddc5b29930a36db070cbab57e4155ad6c1e24c78c07fc179b3cf
db_head: c4a1d2e8f903
last_verified_at: 2026-12-10T12:27:17.547209+00:00
-->

## 1. 项目目标

建设可私有化部署的 RAG、Agent、Agentic RAG 和通用 LLM 应用统一评测中台。

## 2. 当前阶段

Phase 1C + Phase 2。Phase 1C 已完成，Phase 2 进行中。

## 3. 当前任务与验收标准

当前任务：完成模型 Provider、Worker JudgeProvider、Ragas 插件、真实 RAG 三种模式、控制变量实验和失败归因。

完整验收标准见 `GOALS.md` 和用户本轮任务说明。

## 4. 已完成任务

- 已核实 Phase 1B 源码、数据库 Head、Compose 服务和基础测试。
- 已初始化 Git，本地基线提交为 `006d970 chore: establish Phase 1B baseline`。
- 已完成基础密钥扫描和 `.gitignore` 加固。
- 已建立 AGENTS/GOALS/HANDOFF、Lessons Learned、Known Issues 和 7 份 ADR。
- 已实现项目级 Codex Hooks、文件指纹节流和 Stop 续跑上限。
- 已实现 Quick/Task/Phase/Release Quality Gate 和独立架构/安全检查。
- 已通过隔离 syntax error、Handoff 缺章、架构违规、假密钥和 Stop 无限循环测试。

## 5. 正在进行

- Phase 2 Model Gateway 与 Worker JudgeProvider。
- Ragas 可选插件和真实 RAG 评测协议。

## 6. 下一步

1. 完成独立 Target/Judge/Embedding Provider 配置和 SecretRef 解析。
2. 完成 Worker JudgeProvider 注入与并发限制。
3. 完成 Ragas Adapter、RAG 三模式和轻量真实 RAG Demo。

## 7. 重要架构约束

- RAG 与 Agent 共享 Runner。
- Target 不接收 EvaluationContext、黄金答案或标准上下文。
- PostgreSQL 是唯一事实源，Redis/Celery Result Backend 不是账本。
- ExecutionResult 与 EvaluationBatch/Score 分离。
- Agent 终态优先。
- 第三方评测框架作为可选插件，不进入核心 Domain。

## 8. 环境与服务状态

- API：http://127.0.0.1:58000
- OpenAPI：http://127.0.0.1:58000/docs
- Compose：api、worker、dispatcher、recovery、postgres、redis 均为 healthy。
- 测试 PostgreSQL：`evalhub_test`
- 正式开发 PostgreSQL：`evalhub`

## 9. 数据库迁移版本

当前 Head：`c4a1d2e8f903`。

## 10. 启动命令

```bash
docker compose up -d --wait
```

本机 Docker Compose Bake 异常时，参考 `docs/16-deployment-and-testing.md` 使用原生 Docker build 回退。

## 11. 测试命令

```bash
uv run pytest -q
uv run pytest -q -m postgres
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e tests/e2e/test_phase1b_e2e.py -m e2e
uv run ruff check .
uv lock --check
uv build
```

## 12. 最近验证结果

2026-12-10 Phase 1C：

- Task Gate：6/6 PASS；快速测试 51 passed。
- Phase Gate：12/12 PASS。
- 全量非 E2E：63 passed, 1 deselected。
- 容器化 E2E：1 passed。
- Harness 隔离测试：5 passed。
- Hook 脚本直接执行：SessionStart、UserPromptSubmit、PostToolUse、Stop 均完成。
- Hook 尚未在运行中的内置会话自动加载，需要在 `/hooks` 人工信任后新开会话。

此结果只对应本文件 metadata 记录的 Git/工作区指纹。

## 13. 当前已知问题

- 真实公司模型、Embedding、Reranker 凭据尚未提供。
- Worker JudgeProvider 和 Ragas 正式插件尚未完成。
- DNS pinning、RLS/OIDC、对象存储和严格按 Run 并发配额未实现。
- Docker Compose Bake 在当前 Docker Desktop 客户端有环境级异常。

详见 `docs/engineering/KNOWN_ISSUES.md`。

## 14. 阻塞项

- 真实模型 E2E 验收 BLOCKED，缺少公司 OpenAI-compatible 服务配置。

## 15. 最近 Git 基线

```text
6e4d217 feat: add project development harness and quality gates
```

## 16. 重要变更文件

- `.gitignore`
- `GOALS.md`
- `HANDOFF.md`
- `docs/17-development-harness.md`
- `docs/engineering/`
- `docs/adr/`
- `scripts/quality_gate.py`
- `.codex/hooks.json`

## 17. 下一会话恢复说明

先读取 `AGENTS.md`、`GOALS.md`、`HANDOFF.md`、Known Issues 和最近 Lessons Learned，再运行：

```bash
uv run python scripts/quality_gate.py --level task
```

禁止清空现有 PostgreSQL 卷或历史评测数据。
