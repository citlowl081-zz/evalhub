# EvalHub Current Task

> 阶段：Phase 4 评测工作台  
> 更新时间：2026-12-11  
> 状态：`NEEDS_FIX`

## 批准目标

在 Phase 3 评测引擎上提供可操作的前端工作台。用户已明确批准进入 Phase 4。不进入 Phase 5。

## 验收标准

- [x] 接管时核对 Git、文档、Compose 和源码布局。
- [x] Phase 3 已证实任务失败不再因其他指标缺证据而离开 pass@k 分母。
- [x] 工作台通过真实 API 管理项目、数据集、Target、Benchmark 和 Run。
- [x] RAG/Agent 报告、Trace、稳定性、失败归因、实验可比性和重新评分读取后端结果。
- [x] 缺失分数不显示为 0，确定性 Adapter 不显示为真实模型。
- [x] 管理员令牌不写入 localStorage。
- [x] 非 E2E 与 PostgreSQL 测试已实际执行。
- [ ] 真实模型验收。凭据仍然缺失。
- [ ] Compose API/Web 镜像重建后的容器 E2E。
- [ ] Codex 独立接管审查整改：F-01 至 F-05。

## 接管审查

审查快照：

- HEAD：`c9c354f86a5029ff1d3d63b60a3352a1bd6242e6`
- Worktree：`dc622b982f130a14e8a14f7d1b0482a286b207aa18b056ccec03e58b23431cd8`
- 数据库 Head：`a9d2e4f6b801`

报告：

- `docs/reviews/2026-12-11-phase4-takeover.md`

必须修复：

- F-01：全局 Target/Model Host Allowlist 为空时失败开放。
- F-02：未采集 Tool/Usage 数据被稳定性报告显示为 0。
- F-03：Ragas 可选依赖缺失可被误分类为平台基础设施失败。
- F-04：Phase Gate 未覆盖前端、Web 和运行镜像新鲜度。
- F-05：Trace Explorer 未保留真实多层执行树。

## 当前阻塞

- `EVALHUB_REAL_CHAT_MODEL`、`EVALHUB_REAL_JUDGE_MODEL`、`EVALHUB_REAL_MODEL_BASE_URL`、`EVALHUB_REAL_MODEL_API_KEY` 未提供。
- 正在运行的 Compose API 镜像不包含 Phase 4 路由。
- 当前前端与 Handoff 仍有 Cursor 未提交修改，Codex 审查结论只对应上述快照。

## 结束条件

Phase 4 不得标记独立验收通过。Cursor 先冻结当前修改，再完成 F-01 至 F-05 并提交
复核证据；不要自动进入 Phase 5。
