# ADR-006：Agent 评测以可信环境终态优先

## 背景

Agent 最终文字可能声称成功，但业务状态未改变；单条参考轨迹也可能排除合法路径。

## 决定

Agent Task Completion 优先验证 Runner 读取的受控 Environment 终态、业务规则和工具副作用。参考轨迹默认只作诊断，除非业务规则明确要求精确路径。

## 影响

- Target 自报环境快照不可信。
- 每个 Attempt 使用隔离环境并在 finally 清理。
- 允许不同工具路径达到同一合法终态。
