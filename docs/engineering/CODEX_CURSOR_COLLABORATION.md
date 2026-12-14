# Codex 技术负责人与实施会话协作协议

> 本文件定义 EvalHub 长期研发协作方式。产品目标、当前阶段和架构约束仍以
> `GOALS.md`、`AGENTS.md` 和当前任务文件为准，本文不复制第二套产品规范。
> 文件名保留为历史兼容，当前协作对象以用户实际指定的实施 Codex 会话为准。

## 角色

- 用户：项目负责人和最终决策者。
- 技术负责人 Codex：需求分析、架构设计、任务书、独立审查、研发监督、验收和质量门禁维护。
- 实施 Codex：在独立对话中负责业务代码、前端、迁移、测试、部署脚本、Handoff 和 Git 管理。

技术负责人 Codex 默认只读业务代码。实施 Codex 不应修改技术负责人的审查结论；
技术负责人若直接参与某项实现，该部分需要由新的独立会话重新审查。

## 文件所有权

技术负责人 Codex 默认维护：

- `AGENTS.md`、`GOALS.md`、`CURRENT_TASK.md`
- `docs/decisions/`、`docs/adr/`、`docs/reviews/`
- `scripts/quality_gate.py`、`scripts/architecture_check.py`、`scripts/security_check.py`
- 研发路线、阶段验收矩阵、审查结论和整改任务

实施 Codex 默认维护：

- `src/`、`frontend/`、`migrations/`、`tests/`、部署配置和业务实现文档
- `HANDOFF.md`、`docs/handoffs/`、实现进度和本地运行证据
- Git 分支、提交、推送和 PR，除非用户另行授权 Codex

`docs/engineering/KNOWN_ISSUES.md` 和
`docs/engineering/LESSONS_LEARNED.md` 共同维护。发现长期错误时先登记，修复并有
回归证据后再移入 Lessons Learned。

## 审查对象

每次审查必须固定以下快照：

- 分支和 HEAD。
- 工作区状态和 dirty Diff 指纹。
- 被审查的文件范围或提交范围。
- 数据库迁移 Head。
- 测试命令实际对应的代码状态。

代码在审查后发生变化时，原 Approve 自动失效，必须重新审查变化部分。实施 Codex
正在修改的文件不得由技术负责人 Codex 并行改写。

## 证据等级

- `REPORTED`：开发报告声称完成，未核对源码。
- `SOURCE_VERIFIED`：已读取实际源码和调用链。
- `TEST_VERIFIED`：已在指定代码状态运行自动化测试。
- `MOCK_VERIFIED`：已用测试替身验证协议或编排。
- `REAL_MODEL_VERIFIED`：已使用获授权的公司模型配置验证。
- `NOT_VERIFIED`：没有执行或证据不足。

测试替身、确定性 Adapter、Mock Judge、Ragas fake model 和真实模型结果必须分开报告。

## 工作流

1. 技术负责人 Codex 读取实际源码、Git 状态、当前任务、Handoff 和最近测试证据。
2. 技术负责人 Codex 在 `CURRENT_TASK.md` 明确目标、范围、非目标、验收和停止条件。
3. 实施 Codex 实现并更新 `HANDOFF.md`、Known Issues、Lessons Learned 和测试证据。
4. 实施 Codex 冻结审查快照并通知用户。
5. 技术负责人 Codex 独立检查 Diff、调用链、事务、并发、安全、兼容性和测试有效性。
6. 技术负责人 Codex 输出 `docs/reviews/` 审查报告和 `PASS`、`CONDITIONAL PASS`、`NEEDS FIX`
   或 `BLOCKED` 结论。
7. 未通过时生成带源码证据的整改要求；连续三轮仍失败时停止自动整改并报告根因。
8. 通过后才允许制定下一阶段任务。

## 阶段边界

- 未获用户批准，不进入下一 Phase。
- 真实模型凭据缺失时，相关验证保持 `BLOCKED`，不得阻塞独立工程任务，也不得将
  工程通过描述为生产发布通过。
- Compose 镜像、前端资源、数据库迁移和测试必须对应同一可追溯代码快照。
- 手工运行 Hook 或 Gate 只能证明脚本本身，不能证明客户端已自动触发 Hook。

