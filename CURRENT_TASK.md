# EvalHub Current Task

> 阶段：Phase 4 评测工作台  
> 更新时间：2026-12-11  
> 状态：`COMPLETED_WITH_LIMITATIONS`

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

## 当前阻塞

- `EVALHUB_REAL_CHAT_MODEL`、`EVALHUB_REAL_JUDGE_MODEL`、`EVALHUB_REAL_MODEL_BASE_URL`、`EVALHUB_REAL_MODEL_API_KEY` 未提供。
- 正在运行的 Compose API 镜像不包含 Phase 4 路由。

## 结束条件

Phase 4 工作台实现到此停止。不要自动进入 Phase 5。
