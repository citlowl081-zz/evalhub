# ADR-008：Agent 可观测协议与证据优先失败归因

## 状态

Accepted

## 日期

2026-12-11

## 背景

Phase 3 需要评测真实 LLM Agent、外部 Agent、工具调用、环境副作用和重复执行
稳定性。仅保存最终回答会产生三个问题：

1. 无法区分任务成功、假成功、工具参数错误和环境失败。
2. 黑盒 Target 没有轨迹时，容易被误判为“调用了零个工具”。
3. 失败归因如果依赖 Judge 猜测，会把相关性写成确定根因。

## 决策

1. `ExecutionResult` 增加显式 LLM Call、Tool Call、Agent Step、Handoff、
   Trace、初始/终态环境和状态 Diff。
2. 每个可观测族使用 `*Collected` 标志；`None` 表示未采集，空列表表示已采集但
   确实为空。
3. Target 不得接收隐藏预期；Runner 独立获取环境终态并覆盖 Target 自报快照。
4. 失败归因先使用确定性规则、指标状态和证据引用。证据不足时返回
   `INSUFFICIENT_EVIDENCE`，不输出确定根因。
5. 不使用隐藏思维链。Plan/Decision 只能来自系统公开输出、结构化动作和工具
   执行证据。
6. Agent Trace 查询返回树、时间线、评分证据关联和脱敏结果，为 Phase 4
   前端固定数据协议。

## 备选方案

### 只保存最终回答和 Judge 结论

拒绝。无法验证业务终态、工具副作用或假成功，也无法解释失败。

### 把单条参考轨迹作为唯一正确答案

拒绝。Agent 可能有多个合法路径；协议通过 allowed tool groups 和终态断言
表达等价路径。

### 用模型自动推断根因

本阶段拒绝。失败归因需要可复核证据；Agent-as-a-Judge 不在当前范围。

## 影响

- Phase 2 ExecutionResult 哈希需要兼容旧 payload；新增证据为空时不扰动旧哈希。
- 黑盒 Agent 会明确缺少工具/轨迹能力，兼容性检查可拒绝不适用指标。
- Trace 和 Tool 参数可能较大，当前继续使用 PostgreSQL JSONB；对象存储留在
  Phase 4 基础设施工作。
- API 返回前必须递归脱敏 Authorization、API Key、Secret、Token 等字段。
