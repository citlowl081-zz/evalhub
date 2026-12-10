# ADR-007：隐藏黄金答案隔离

## 背景

Target 若接收 EvaluationContext，可能读取标准答案、证据、Rubric 或预期终态。

## 决定

TargetAdapter 只接收 TargetInput、TargetVersion 和运行时上下文。EvaluationContext 仅进入 Evaluator/Judge。Generation-only 标准上下文注入必须由显式控制变量协议授权并记录。

## 影响

- API 普通 Dataset/TestCase 查询不返回隐藏 evaluationContext。
- Run Snapshot 和历史模型不得包含明文密钥。
- 指标无法在缺少实际数据时伪造 Recall 或 Faithfulness。
