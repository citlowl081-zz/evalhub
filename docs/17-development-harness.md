# 17 Development Harness

> 阶段：Phase 3
> Codex CLI：0.134.0  
> 状态：脚本与项目级配置已实现，待人工 `/hooks` 信任后在内置会话自动生效

## 1. 目标

Development Harness 把以下机制固化为项目能力：

- 持久化目标、约束、进度和交接信息。
- 项目级 Codex Hooks。
- Quick/Task/Phase/Release 质量门禁。
- 文件指纹和目标一致性检查。
- 有次数上限的 Self-Review Loop。
- 历史错误和未解决技术债的可追溯记录。

## 2. 持久化上下文

| 文件 | 作用 |
|---|---|
| `AGENTS.md` | 长期稳定开发规则和目录边界 |
| `GOALS.md` | 已批准目标、验收、非目标和路线图 |
| `HANDOFF.md` | 当前任务、环境、测试、阻塞和恢复说明 |
| `docs/engineering/LESSONS_LEARNED.md` | 已解决错误的根因与防复发规则 |
| `docs/engineering/KNOWN_ISSUES.md` | 尚未解决的问题和阻塞级别 |
| `docs/adr/` | 关键架构决策记录 |
| `docs/handoffs/` | Phase 结束时的 Handoff 历史快照 |

`HANDOFF.md` 含机器可检查的 metadata：

```html
<!-- harness-meta
git_head: <task baseline commit>
worktree_fingerprint: <diff hash excluding HANDOFF.md>
db_head: <alembic revision>
last_verified_at: <UTC timestamp>
-->
```

指纹从 metadata 中的 Git baseline 计算，因此同一任务提交后仍可验证，不要求把未来 commit hash 写回自身。

## 3. Codex Hooks 支持核实

本机：

- Codex CLI `0.134.0`。
- `--help` 提供 `--dangerously-bypass-hook-trust`。
- CLI binary 包含 `SessionStart`、`UserPromptSubmit`、`PostToolUse`、`Stop` 等事件定义。
- 官方项目级发现路径：受信任项目根目录下的 `.codex/hooks.json`。
- 非托管 Hook 必须通过 `/hooks` 人工审查并信任。

官方参考：

- <https://learn.chatgpt.com/docs/hooks>
- <https://developers.openai.com/codex/hooks>

## 4. Hook 配置

项目配置：`.codex/hooks.json`。

| Hook | 触发 | 行为 | 上限 |
|---|---|---|---|
| `SessionStart` | startup/resume/clear/compact/fork | 读取 GOALS/HANDOFF，注入阶段、Git 状态和范围摘要 | 10s |
| `UserPromptSubmit` | 用户提交 Prompt | 记录 Prompt hash 和长度；发现非目标关键词时只提醒，不修改输入 | 5s |
| `PostToolUse` | Bash/apply_patch/Edit/Write | 仅在 Python/配置/迁移相关文件变化时运行 Quick Gate；相同指纹跳过 | 90s |
| `Stop` | 主线程准备结束 | 运行 Task Gate，检查测试和 HANDOFF；失败最多请求继续 1 次 | 180s |

不会对普通文件读取、搜索或纯概念问答执行全量测试。

## 5. 信任与生效状态

项目 Hook 文件与四个脚本已通过手工协议检查。非托管项目 Hook 的正式自动
生效仍要求：

1. 非托管项目 Hook 需要人工审查。
2. Hook 信任变化通常需要新会话或重启后生效。

人工启用步骤：

1. 在项目根目录启动/恢复 Codex。
2. 执行 `/hooks`。
3. 审查 `.codex/hooks.json` 和四个脚本。
4. 信任精确 Hook 定义。
5. 新会话开始后验证 SessionStart 上下文。

不允许通过修改全局配置或绕过信任来替代用户授权。

## 6. Quality Gate

统一入口：

```bash
uv run python scripts/quality_gate.py --level quick
uv run python scripts/quality_gate.py --level task
uv run python scripts/quality_gate.py --level phase
uv run python scripts/quality_gate.py --level release
```

### Quick

- Python syntax。
- Ruff。
- 敏感信息扫描。
- 架构规则。
- unit tests。

### Task

- Quick。
- 非 PostgreSQL 单元/契约/集成快速测试。
- Handoff metadata 和工作区指纹。
- 当前目标相关文件变化记录。

### Phase

- 全量非 E2E 测试（包含 PostgreSQL 标记测试）。
- 容器化 RAG/Agent E2E。
- Alembic current。
- `uv lock --check`。
- `uv build`。
- Compose config 和服务状态。

### Release

- Phase。
- 真实模型配置检查。
- Release 镜像构建。

缺少环境或凭据时返回 `BLOCKED`，不会记为 `PASS`。

结构化报告保存在：

```text
.evalhub/quality-gate/latest.json
.evalhub/quality-gate/quick.json
.evalhub/quality-gate/task.json
.evalhub/quality-gate/phase.json
.evalhub/quality-gate/release.json
```

报告包含 Gate 类型、时间、Task ID、Git Head、工作区指纹、命令、每项状态、统计、失败项和阻塞项。

## 7. 架构与安全检查

`scripts/architecture_check.py` 检查：

- Domain/Protocols/Runner 不导入 FastAPI、SQLAlchemy、Celery、Redis、Ragas、DeepEval。
- Target Adapter 不引用 `evaluation_context`。
- 持久化只允许 PostgreSQL。
- EvaluatorVersion 存在 `required_fields`。
- AGENTS/GOALS/HANDOFF、Lessons、Known Issues 和 ADR 存在。

`scripts/security_check.py` 检查：

- 私钥、API Token、AWS Key、可疑凭据赋值。
- `.env`、私钥、SQLite/数据库文件误入版本控制。
- 输出只包含文件、行号和规则，不输出完整密钥。

## 8. Handoff 检查

```bash
uv run python scripts/handoff_check.py
uv run python scripts/handoff_check.py --update-meta
```

检查：

- 17 个必需章节。
- Git baseline 是当前 HEAD 的祖先。
- 工作区指纹与 metadata 一致。
- Alembic revision 可读取。

`HANDOFF.md` 不参与自身指纹，避免更新 Handoff 时产生循环。指纹在读取数据库版本之后计算，避免慢查询期间的文件变化把刚写入的指纹立刻判旧。Cursor Stop Hook 只在指纹过期时自行重写这四行元数据，不再为此再开一轮对话。缺章节、Git 基线无效或元数据缺失仍然提示补交接记录。这次自动重写不是 Quality Gate。

## 9. 隔离故障验证

`tests/harness/test_harness.py` 覆盖：

- 临时目录中的 Python syntax error 被 Quick Gate syntax 阶段识别。
- 缺章的 HANDOFF 被 handoff checker 识别。
- Domain 导入 FastAPI 被 architecture checker 识别。
- 隔离假密钥被 security checker 识别。
- Stop Hook 第一次失败请求继续，第二次因 `stop_hook_active` 停止，不会无限循环。

所有 fixture 都位于 pytest `tmp_path`，不修改正式代码或数据库。

## 10. Phase 3 Hook 状态

- `SessionStart` 手工执行成功，并已更新为加载 Phase 3 范围。
- `UserPromptSubmit` 会记录 Prompt 指纹并对 Phase 4/多 Agent 等越界关键词提醒。
- `PostToolUse` 使用工作区指纹节流，只运行 Quick Gate。
- `Stop` 仍限制自动续跑最多 1 次。
- 当前无法仅根据仓库文件证明 Codex App 已信任并自动触发 Hook；需通过
  `/hooks` 人工确认。

## 11. 当前限制

- 自动语义目标一致性仍由人工/独立 Reviewer 判断，关键词只作提醒。
- 当前会话未自动加载 Hook，需人工信任并新开会话。
- `codex doctor` 显示当前用户 `config.toml` 的 model catalog 存在非法 `max` reasoning effort，可能影响独立 CLI Hook 自动验收；内置 App 会话不受当前脚本直接执行影响。
- Release Gate 的真实模型和镜像验收依赖公司凭据与 Docker 环境。
