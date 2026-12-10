# ADR-001：自研统一中台并集成可插拔开源评测引擎

## 背景

公司需要统一数据治理、版本冻结、执行调度、评分账本和实验对比，但 Ragas、DeepEval、EvalScope、Inspect AI 等框架各有强项。

## 备选方案

1. 直接基于 MLflow 或 EvalScope 二次开发。
2. 自研全部指标。
3. 自研平台核心并集成可插拔外部引擎。

## 决定

采用方案 3。Dataset/Benchmark/Run/Trial/Execution/Score 等企业核心模型由 EvalHub 自研；外部框架通过 Adapter 接入。

## 理由

- 避免绑定单一框架的异步、缓存和报告模型。
- 保留企业版本治理、重评分、Lease/Fencing、Outbox 和多租户扩展能力。
- 外部指标可以独立升级和回退。

## 影响

- 必须维护插件契约、版本矩阵和许可证清单。
- 外部 Engine 不得进入核心 Domain。
- 同名指标必须记录实现来源和版本。

详见 `docs/01-research.md`、`docs/03-architecture.md`。
