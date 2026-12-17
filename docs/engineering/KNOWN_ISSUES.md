# EvalHub Known Issues

> 本文件只记录尚未解决的问题。已解决项见 Lessons Learned。

| ID | 严重程度 | 影响范围 | 复现条件 | 当前缓解 | 计划阶段 | 阻塞正式交付 |
|---|---|---|---|---|---|---|
| KI-001 | High | HTTP Target 出站安全 | 攻击者控制 DNS 并在校验后重绑定 | 全局 Host Allowlist、私网拒绝、生产网络出口控制 | Phase 4 | 是 |
| KI-002 | High | 多租户权限与数据库隔离 | 绕过应用层 Repository 过滤 | 项目 Token + Repository project_id 过滤 | Phase 4 | 是 |
| KI-003 | High | 认证体系 | 生产使用 OIDC/SSO | 开发期 Admin/Project Token | Phase 4 | 是 |
| KI-004 | Low | 真实 Judge 模型 | 使用公司 Judge Provider | Worker 注入、SecretRef、Mock E2E 已完成 | 真实模型验收 | 是，受 KI-008 覆盖 |
| KI-005 | Medium | 大规模公平调度 | 多项目同时申请大量槽位 | Trial/Run/Model Provider Advisory Slot 已实现 | Phase 4 | 是 |
| KI-006 | Medium | Artifact 对象存储 | Trace/原始响应大对象 | PostgreSQL JSONB 小对象 | Phase 4 | 是 |
| KI-007 | Low | 工作台部署 | Compose `web` 镜像本轮未重建 | 本地 Vite 代理到带 Phase 4 路由的 API | 下一次镜像发布 | 否 |
| KI-008 | High | 真实模型验证 | 未提供公司模型凭据 | 契约测试和测试替身 | 人工验收 | 是 |
| KI-009 | Medium | Docker Compose Bake | 当前 Docker Desktop 客户端构建 | 原生 `docker build` 后 Compose `--no-build` | 环境修复后关闭 | 否 |
| KI-010 | Medium | Recovery orphan 延迟 | 消息未形成 Attempt | 30 秒 orphan scanner 补偿 | Phase 2 | 否 |
| KI-011 | Medium | 速率限制与完整审计 | 高流量或合规审计 | Request ID/基础日志 | Phase 4 | 是 |
| KI-012 | Medium | 真实 RAG 黄金集专家审核 | 使用候选黄金集宣称正式质量 | 标记人工候选集 | 人工验收 | 是 |
| KI-013 | Medium | Ragas 真实模型稳定性 | 真实 Judge/Embedding 接入 | 已固定 `ragas==0.4.4`，fake model 契约通过 | 真实模型验收 | 是 |
| KI-014 | Medium | 私网模型调用期 DNS 安全性 | DNS rebinding/TOCTOU | 全局 + Provider 双重允许、超时和响应上限 | Phase 4 | 是 |
| KI-015 | High | 真实 LLM Agent/DeepEval Judge | 无公司 Chat/Judge 凭据 | Tool 协议、DeepEval 契约和 Mock Judge E2E 已通过 | 人工验收 | 是 |
| KI-016 | Medium | Agent 候选集业务有效性 | 使用合成用例宣称公司黄金集 | 40 条全部标记 `UNREVIEWED_SYNTHETIC` | 人工验收 | 是 |
| KI-017 | Low | Agent Trace 大对象 | 长轨迹/大工具结果写入 JSONB | 响应大小限制和 JSONB 小对象策略 | Phase 4 | 否 |
| KI-018 | High | Target/Model 出站 Host 上界 | 全局 Allowlist 为空，项目配置任意公网 Host | `effective_allowed_hosts` 已改为失败关闭，READY_FOR_REVIEW | Phase 4 整改 F-01 | 是 |
| KI-019 | High | Agent 稳定性数据真实性 | 旧 HTTP 空工具记录有意按未知兼容，待复核 | P4-F02-FIX-01 补修完成，READY_FOR_REVIEW；已补适配器来源兼容及保留显式 false。见[复核记录](../reviews/2026-12-14-p4-f02-independent-review.md) | Phase 4 整改 F-02，待复核 | 是 |
| KI-020 | Medium | Ragas 可选依赖错误分类 | Ragas 未安装时进入平台基础设施失败 | 整改为 Evaluator 错误或创建前拒绝 | Phase 4 整改 F-03 | 是 |
| KI-021 | Medium | Phase Gate 覆盖不足 | 前端或镜像过期时 Gate 仍可 PASS | 整改增加前端、Web 和运行路由检查 | Phase 4 整改 F-04 | 是 |
| KI-022 | Medium | Trace Explorer 层级失真 | 多层 Span 被压成一层 | 整改按父 Span 构建真实树 | Phase 4 整改 F-05 | 否 |
| KI-023 | Low | 窄屏工作台导航 | 665px 视口导航占据首屏大部分高度 | 2026-12-16 已改为顶部菜单触发的抽屉导航，待独立复核 | Phase 4 整改 | 否 |
| KI-024 | Low | 海关报告 Judge 输入 | 报告很长时 Judge 只能分段评，看不到跨章节的一致性 | `output.report` 存去样式的完整正文（约 2.2 万字，目前一次评完）；超过 6 万字符预算才按章节分段并按字数加权，见 LL-031。预算按字符估算，未按 Judge 模型的真实上下文配置 | Phase 4 | 否 |
| KI-025 | Low | 海关报告 PDF 未存档 | 无对象存储（见 KI-006） | 只记录 PDF 能否导出、字节数、页数和 sha256，不保存文件 | 对象存储落地后 | 否 |
| KI-026 | Medium | RunSummary 条件质量分 | `conditional_quality_score` 把所有有效指标的原始值直接平均，计数类指标（步骤数、重复调用次数）和 0–1 分数混在一起，PL-0018 得到 9.133 | 工作台测评详情不再显示这个数；接口仍返回 | 改共享聚合器前需确认语义 | 否 |
| KI-027 | Medium | Modular RAG 检索金标与回答语义 | RAG 仓库 `tests/fixtures/golden_test_set.json` 有 5 条问题和参考回答，但 `expected_chunk_ids` / `expected_sources` 全为空；`query_knowledge_hub` 返回检索片段，不生成最终回答 | 新运行明确使用“未标金标”的检索 Trace 评测并显式固定 `recall_at_k`，指标如实显示 `NOT_APPLICABLE`；完整输入、输出、检索阶段和 Skill Trace 已接入 EvalHub；另用三技能运行验证三个 MCP Skill | 人工补检索金标（以及需要回答评分时的生成模型/提示词）后再发布正式成绩 | 否 |
| KI-028 | Medium | 电气知识库重复文档副本 | 同一批文档存在 `X`、`X (1)` 等副本，返回副本切片时严格文档 ID 不同，检索会被记为未命中 | 报告单独统计“同摘录副本待核对”，不把副本算严格命中；16 题扩展 Run 有 6 次此类未命中 | 业务确认副本等价关系与文档版本映射后再评正式成绩 | 正式验收是 |
