# ADR-005：原始执行结果与评分结果分离

## 背景

Evaluator、Judge 和阈值会升级，但历史 Target 输出不能因此丢失或被覆盖。

## 决定

ExecutionResult 与 EvaluationBatch/EvaluationResult/Score 分开持久化。重评分复用 ExecutionResult，只追加新 Batch 和 Score。

## 影响

- 重评分不得调用 Target。
- 历史 MAIN/RESCORE 批次必须保留。
- 报告需要显式选择评分批次并显示配置差异。
