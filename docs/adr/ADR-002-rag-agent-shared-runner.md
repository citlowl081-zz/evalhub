# ADR-002：RAG 与 Agent 共享 Runner

## 背景

RAG、Agent 和通用 LLM 应用都需要 Dataset、Target、Attempt、ExecutionResult、Score 和恢复机制。

## 备选方案

1. RAG 与 Agent 各自维护 Runner。
2. 共享执行引擎，通过 Adapter/Evaluator/Environment 扩展。

## 决定

采用方案 2。RAG 与 Agent 共用 Trial、Attempt、Lease/Fencing、ExecutionResult、EvaluationBatch 和 Score。

## 影响

- 差异只能进入 Task Protocol、TargetAdapter、Environment 和 Evaluator。
- 不允许复制调度和持久化逻辑。
- RAG 与 Agent Demo 必须使用同一 Worker 和执行账本。
