# ADR-003：PostgreSQL 是唯一事实源

## 背景

Redis/Celery 消息可能丢失、重复或延迟；评测结果需要审计和恢复。

## 决定

Run、Trial、Attempt、ExecutionResult、EvaluationBatch、Score、Outbox 和幂等记录以 PostgreSQL 为唯一事实源。Redis 只承担消息传输、短期协调和必要缓存，Celery Result Backend 不作为正式账本。

## 影响

- Worker 从 PostgreSQL 重建冻结运行上下文。
- API 和报告只信任 PostgreSQL。
- Redis 丢失后可根据 Outbox 和数据库状态恢复。
