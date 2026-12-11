# EvalHub Current Task

> Task ID：`P4-FIX-01`
>
> 阶段：Phase 4 整改
>
> 状态：`APPROVED`
>
> 基线 HEAD：`0e0b7e1c0f2abb6d51a12e087cc580d66a4f1806`
>
> 更新时间：2026-12-11

## 项目背景

Codex 首次接管审查已确认 Phase 4 工作台可运行，但存在一个阻塞生产交付的出站
Host 安全边界问题。当前任务只修复该问题，不进入 Phase 5，也不并行处理 F-02
至 F-05。

审查依据：

- `docs/reviews/2026-12-11-phase4-takeover.md`
- `docs/engineering/KNOWN_ISSUES.md` 中 `KI-018`

## 任务目标

使全局 Target/Model Host Allowlist 成为真正的失败关闭上界。全局 Allowlist 为空时，
项目级 TargetVersion、JudgeProvider、Embedding/Reranker Provider 不得自行声明任意
Host；全局非空时，版本配置只能继承或收窄。

## 实施范围

- 统一修复 `effective_allowed_hosts()`，不在每个调用点复制规则。
- 覆盖 HTTP Target、Judge Provider、Model Gateway 和 Ragas Embedding 路径。
- 保持私网策略不变：仍需全局私网开关和版本配置双重显式允许。
- 更新对应单元、契约和必要的 API/PostgreSQL 测试。

预计文件：

- `src/evalhub/adapters/http.py`
- `tests/unit/test_security_policy.py`
- `tests/unit/test_model_gateway.py` 或相邻契约测试
- 必要的 `tests/integration/test_api.py`

如发现必须修改更多文件，先说明根因和调用链，不擅自扩大架构范围。

## 必须满足的语义

1. `global_hosts` 为空时，任何网络资源 Host 校验都失败关闭。
2. `global_hosts` 非空、`configured_hosts` 为空时，继承全局集合。
3. `global_hosts` 非空、`configured_hosts` 是子集时，返回子集。
4. `configured_hosts` 包含全局集合之外的 Host 时，拒绝。
5. HTTP Target 和 Model/Judge/Ragas 路径使用同一规则。
6. 不新增默认开启的“无限制模式”；不通过 `allow_private_networks` 绕过 Host 上界。

## 非目标

- 不修 F-02 稳定性采集语义。
- 不修 F-03 Ragas 可选依赖错误分类。
- 不修 F-04 Phase Gate。
- 不修 F-05 Trace Explorer。
- 不处理窄屏导航和前端包体积。
- 不接公开 Benchmark、SSO、Kubernetes 或真实收费模型。
- 不进入 Phase 5。

## TDD 要求

先添加会失败的测试，再写最小实现：

- 全局为空，版本声明 Host，拒绝。
- 全局为空，版本 Host 也为空，拒绝。
- 全局非空，版本为空，继承全局。
- 全局非空，版本为子集，通过。
- 全局非空，版本尝试扩张，拒绝。
- 至少一个 HTTP Target 路径和两个模型 Provider/Judge/Ragas 路径回归。
- 私网双重允许测试保持通过。

测试不得通过放宽全局安全边界来通过。

## 验收命令

```bash
uv run pytest -q tests/unit/test_security_policy.py
uv run pytest -q -m 'not postgres and not e2e'
uv run pytest -q -m postgres
uv run ruff check .
uv run python scripts/architecture_check.py
uv run python scripts/security_check.py
uv run python scripts/quality_gate.py --level task
```

只运行与改动相关的最小集合即可逐步验证，但最终必须执行上述完整适用集合。若测试
环境不可用，标记 `BLOCKED`，不得写成 PASS。

## 交付要求

- 每项逻辑变更对应可复现测试。
- 不修改 `docs/reviews/2026-12-11-phase4-takeover.md` 的审查结论。
- `KNOWN_ISSUES.md` 中 `KI-018` 可标记为 `READY_FOR_REVIEW`，不得自行写“已通过审查”。
- 更新 `HANDOFF.md`，记录 HEAD、实际命令、结果和未解决阻塞。
- 顺手把 `docs/22-frontend-workspace.md` 的 Phase 4 状态从
  `COMPLETED_WITH_LIMITATIONS` 更正为 `NEEDS FIX`。这是文档一致性修正，不扩大功能范围。
- 运行 `uv run python scripts/handoff_check.py --update-meta`。

## Git 要求

本轮单独提交，不推送远程。建议提交信息：

```text
fix(security): fail closed when global host allowlist is empty
```

最终报告必须包含：

- 根因与调用链。
- 修改文件和 Diff 范围。
- 新增测试及实际结果。
- Commit Hash、HEAD、`git status`、数据库 Head 和 worktree fingerprint。
- `READY_FOR_REVIEW` 或 `BLOCKED` 状态。

## 停止条件

F-01 测试、文档和提交完成即停止。不得开始 F-02，不得进入 Phase 5。
