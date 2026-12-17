# EvalHub 项目级开发约束

## 架构原则

1. Engine First：核心评测引擎不得依赖 FastAPI、SQLAlchemy、Celery、Redis、Ragas、DeepEval 或前端。
2. RAG、Agent、Agentic RAG 和通用 LLM 共用 `Runner`、`Trial`、`ExecutionResult`、`EvaluationBatch`、`EvaluationResult`、`Score`。
3. `TargetAdapter` 只能接收 `TargetInput` 和运行时依赖，不得接收完整 `TestCase`、黄金答案、标准上下文或预期终态。
4. 评测专用数据放入 `EvaluationContext`，只传给 Evaluator/Judge。
5. `ExecutionResult` 提交后不可变；重新评分不得重新调用 Target，不得覆盖旧 `EvaluationBatch`/`Score`。
6. Agent 默认使用隔离 Mock 环境，以业务终态和确定性规则为核心，不把最终文字回答作为唯一完成标准。
7. 不把单一参考轨迹当唯一正确路径，除非协议显式声明。
8. 不宣称 Exactly Once 外部调用；依靠幂等键、租约、fencing token 和补偿机制实现可恢复的至少一次处理。
9. 可序列化 Pydantic DTO 与运行时对象（EnvironmentHandle、HTTP Client、ArtifactWriter）必须分离。
10. 第三方评测库只能作为可选依赖或独立插件；未安装时核心确定性指标仍须完整运行。
11. PostgreSQL 是正式任务、原始结果和评分账本；Redis/Celery Result Backend 不得作为事实源。
12. Run、Trial、OutboxEvent 和幂等记录必须在同一数据库事务中提交。
13. Claim、Lease、Heartbeat、Fencing 和状态更新必须使用 PostgreSQL 事务与约束，不使用进程内锁冒充分布式控制。
14. API Route 只做校验、权限、服务调用和序列化；不得复制 Runner、Claim 或评分逻辑。
15. 密钥只能通过 `env://`/`secret://` SecretRef 解析；Target/Judge 配置不得接受明文凭据。
16. 全局 Target Host Allowlist 是上界，TargetVersion 配置只能收窄，不能扩张。
17. 开发任务必须遵守 `GOALS.md` 中当前批准阶段，不得擅自进入非目标功能。
18. 每个代码变更任务结束前必须更新 `HANDOFF.md`、运行对应 Quality Gate，并记录未解决阻塞。
19. 新发现的长期错误必须写入 `docs/engineering/LESSONS_LEARNED.md`；未解决债写入 `KNOWN_ISSUES.md`。
20. Codex Hooks 属于项目级开发辅助，不替代人工代码审查、测试和用户授权。
21. 同一 Trial 的所有 `EXECUTE_TRIAL` 和 `SCORE_EXISTING` 处理必须获取 PostgreSQL trial 级 Advisory Slot；不得依赖进程内锁。
22. 租约丢失后，原 Worker 不得再次 `retry_claim`；由 Recovery Scanner 标记过期 Attempt 并发出补偿事件。
23. ProviderVersion、TargetVersion、DatasetVersion 等冻结哈希的集合字段必须排序；禁止依赖 Python set 遍历顺序。
24. 私网 Target/Judge 必须同时满足全局私网开关和版本配置显式允许，任一层都不得单独扩张安全边界。
25. Ragas 等第三方指标必须保留 `DATA_MISSING`、`NOT_APPLICABLE`、`EVALUATOR_ERROR`、`JUDGE_ERROR` 语义，不得把异常转成 0 分。
26. Phase 2 在缺少真实公司模型凭据时只能标记 `IMPLEMENTED_PENDING_REAL_MODEL_VALIDATION`。
27. Agent Tool Calling 只能在隔离 Mock/Test 环境执行写操作，禁止连接生产写接口。
28. DeepEval/Ragas Judge 必须经平台 `JudgeProvider` 和 SecretRef，不得读取默认外部凭据。
29. Agent 未采集字段用 `None`/`DATA_MISSING` 表示，已采集为空用空列表或显式空事件表示。
30. pass@k/pass^k 只使用有效实测 Trial；证据不足或 `k` 超过有效次数时不得生成虚假稳定性分数。

## 状态与错误语义

- 任务失败、Target 执行失败、平台基础设施失败、Evaluator 错误、Judge 错误、指标不适用、数据缺失、取消必须分别建模。
- 正常空检索不是执行异常；有标准证据时是真实零分。
- 未采集字段与已采集但为空必须区分。
- Judge 非法 JSON、超时、Schema 错误不得转为零分。
- 必需指标缺失时，Run 为评测不完整，不得通过门禁。
- 自动重试不得把真实业务失败改写成成功。

## 目录边界

- `src/evalhub/domain/`：Pydantic DTO、枚举、纯领域逻辑。
- `src/evalhub/protocols/`：Target、Evaluator、Judge、Collector、Aggregator、Environment、Repository 协议。
- `src/evalhub/runner/`：统一执行、认领、重试、超时、评分和聚合。
- `src/evalhub/adapters/`：Configurable HTTP、Python Function、Offline Result。
- `src/evalhub/evaluators/`：确定性指标和 Judge 指标。
- `src/evalhub/judges/`：OpenAI-compatible JudgeProvider。
- `src/evalhub/environments/`：Mock 环境和状态验证。
- `src/evalhub/repositories/`：内存/文件 MVP Repository。
- `src/evalhub/persistence/`：SQLAlchemy 模型、PostgreSQL Repository、迁移配套代码。
- `src/evalhub/services/`：应用服务与事务编排。
- `src/evalhub/api/`：FastAPI 认证、Schema、路由和错误映射。
- `src/evalhub/worker/`：Celery Task、Outbox Dispatcher、Recovery 和 Worker Runner 工厂。
- `src/evalhub/demos/`：两个最小、真实可运行的 Demo。
- `migrations/`：Alembic 迁移；已发布迁移不得原地改变语义，应追加新 revision。
- `tests/unit/`、`tests/contract/`、`tests/integration/`：按测试规模分层。
- `docs/`：设计与运行证据；Schema/状态变化必须同步更新文档。
- `.codex/hooks.json`、`.codex/hooks/`：项目级 Codex Hooks；`.codex/state/` 仅保存本地短期状态。
- `scripts/quality_gate.py`：Quick/Task/Phase/Release 统一质量门禁入口。

## 开发要求

- 新行为先写失败测试，再写最小实现。
- 每个逻辑增量后运行相关测试；提交前运行完整测试与 Ruff。
- 外部输入、HTTP URL、Judge 输出和 Tool 参数均视为不可信数据。
- 不在仓库、日志、异常或测试快照中写入真实密钥。
- 不运行用户动态上传的 Python 代码；插件使用受控注册。
- RAG/Agent Demo 必须通过同一 Runner 和同一结果协议执行。
- 禁止硬编码评测分数；测试替身结果必须标记为确定性测试。
- 不得用 SQLite 或纯 Mock 测试替代 PostgreSQL 并发、Fencing、Outbox 语义验证。
- 不得宣称对外部 Target 实现 Exactly Once；只能保证受控数据库中的唯一有效提交和可恢复补偿。
- Docker 不可用或凭据缺失时必须如实记录阻塞，不得伪造 Compose/E2E/真实模型通过。
- 改前端页面用 Vite（`http://127.0.0.1:5173`，接口代理到 `58000`）。不要为了看页面执行 `docker compose build` 或 `docker compose up --build`。只有镜像里的 Python、Dockerfile 或锁文件变了，才重建对应服务，并设置 `COMPOSE_BAKE=false`。禁止 `docker system prune -a` 和删除数据卷；构建缓存只用 `docker builder prune`。
- 纯读取、概念问答和代码浏览任务不得触发全量测试；变更相关 Hook 必须使用文件指纹节流。
- Stop Hook 自动续跑最多 1 次；超过上限必须停止并保留失败报告。

## Codex 多会话协作

- 技术负责人 Codex 会话承担架构、需求、任务书、独立审查和研发监督，不直接改
  实施会话正在修改的业务代码。
- 实施 Codex 会话负责 `src/`、`frontend/`、`migrations/`、`tests/`、业务实现文档、
  `HANDOFF.md` 和 Git。两个会话必须通过共享文件和固定 Git 快照交接。
- 审查必须固定分支、HEAD、工作区指纹、文件范围和测试代码状态。审查后源码变化时，
  原结论自动失效。
- 证据必须标记 `REPORTED`、`SOURCE_VERIFIED`、`TEST_VERIFIED`、`MOCK_VERIFIED`、
  `REAL_MODEL_VERIFIED` 或 `NOT_VERIFIED`。
- 未通过审查的问题写入 `docs/engineering/KNOWN_ISSUES.md`；影响阶段的结论写入
  `docs/reviews/`，不得由实现方改写为通过。
- 详细协作流程见 `docs/engineering/CODEX_CURSOR_COLLABORATION.md`。文件名保留为
  历史兼容，当前内容适用于“技术负责人 Codex + 实施 Codex”双会话模式。

## 扩展点与开闭原则

- `domain`、`runner`、核心 `protocols` 和稳定 API 契约是封闭核心。新增 Target、
  Evaluator、Environment、模型 Provider 或任务流程时，不得为每种实现向 Runner
  或 API Route 继续堆叠业务分支。
- 扩展通过既有 `TargetAdapter`、`Evaluator`、`Environment`、`JudgeProvider`
  协议和受控 Registry/Factory Map 接入。新增实现应拥有自己的 Adapter 模块和契约
  测试，现有 Runner 行为保持不变。
- `worker/factory.py` 的 adapter/evaluator 条件链是当前已知扩展热点。后续新增
  第二类外部 Adapter 前，应先建立最小 typed registry；不要顺便重构无关模块。
- 新增 Bootstrap、Demo 或业务 Flow 优先采用数据驱动目录项，不在前端和 API 中
  复制同一套枚举与分支。
- 每项扩展必须声明能力、输入字段、错误语义、版本标识和禁用条件；未安装或未配置
  时失败关闭或返回明确状态，不得静默降级为 0 分或成功。
- 开闭原则不用于制造抽象。只有一个实现且无真实扩展需求时，继续使用直接代码；
  出现多个稳定实现或同一工厂反复修改时，才引入 Registry/Factory。

## Development Harness

```bash
uv run python scripts/quality_gate.py --level quick
uv run python scripts/quality_gate.py --level task
uv run python scripts/quality_gate.py --level phase
uv run python scripts/quality_gate.py --level release
```

独立检查：

```bash
uv run python scripts/architecture_check.py
uv run python scripts/security_check.py
uv run python scripts/handoff_check.py
uv run python scripts/handoff_check.py --update-meta
```

项目 Hooks 配置位于 `.codex/hooks.json`。首次使用或 Hook 内容变化后，必须在 Codex 的 `/hooks` 中人工审查并信任；未信任的 Hook 不会在内置会话中执行。

## 验证命令

```bash
uv sync
uv run pytest
uv run ruff check .
uv lock --check
uv build
uv run evalhub --help
uv run evalhub run-rag --state .evalhub/state.json
uv run evalhub run-agent --state .evalhub/state.json
uv run pytest -q -m postgres
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58000 \
  uv run pytest -q -m e2e \
  tests/e2e/test_phase1b_e2e.py \
  tests/e2e/test_phase2_rag.py
EVALHUB_E2E_BASE_URL=http://127.0.0.1:58001 \
EVALHUB_MOCK_OPENAI_URL=http://127.0.0.1:59090 \
  uv run pytest -q -m e2e tests/e2e/test_worker_judge_e2e.py
```

真实模型测试仅在提供内部 OpenAI-compatible 配置时运行，并与离线确定性测试分开报告。
