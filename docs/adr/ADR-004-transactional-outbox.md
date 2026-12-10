# ADR-004：使用 Transactional Outbox

## 背景

Run/Trial 数据库提交与 Redis 投递是双写系统，直接双写会出现“数据库成功、消息失败”或反向不一致。

## 决定

Run/Trial 与 OutboxEvent 在同一 PostgreSQL 事务中提交；Dispatcher 负责至少一次投递并记录状态、租约、重试和死信。

## 影响

- 消息可能重复，Worker 必须使用原子 Claim 和 Fencing 收敛。
- 不承诺外部 Target Exactly Once。
- Dispatcher 崩溃后通过租约恢复重投。
