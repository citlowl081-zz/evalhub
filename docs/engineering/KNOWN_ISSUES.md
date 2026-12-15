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
| KI-023 | Low | 窄屏工作台导航 | 665px 视口导航占据首屏大部分高度 | 整改为折叠菜单或抽屉 | Phase 4 整改 | 否 |
| KI-024 | Medium | 旧 `rag` 候选集与固定 BM25 语料不匹配 | 无法把全零结果解释为模型质量 | 保留未审核入口，主路径改为匹配语料的 `rag_demo`；候选集仍需业务审核与匹配 Target | Phase 4 | 否 |
| KI-025 | Medium | 电气真实数据验证 | 已取得首批摘录，仅有本地 BM25 基线；同文来源未审核，Ragas ID 接口有弃用警告 | 待业务确认独立题目与等价来源，授权只读在线采集；禁止写库期间不做工作台回放，旧 Worker 未同步 | RAG-REAL-01 | 是 |
## P4-RAG-REAL-02 · BLOCKED（真实联调）

待确认普通身份 SecretRef、KB 范围、摘录保留及独立账本写入许可、业务审核题集和授权主链记录。独立探针不代表问答主链。

- 2026-12-15 电气 Top 3：本机 API 尚未加载试检索路由，Worker 无电气普通用户授权，审核单批准数为 0，暂无获准的真实检索快照。真实单题、批量与报告一致性验收阻塞；界面测试不可作为业务成绩。

- 连接器：未绑定独立电气项目、未注入获准身份；目录 HTTP 401，代理版本和真实摘录能力待核验。电气单题验收前暂停批量环节。

- 电气 WPS-14 已完成实时执行，替代此前未接入状态；原表与副本切片不同，候选等价性和原表索引覆盖待复核，14 题仅涉及三个原始切片，不代表全库。

- 2026-12-15 电气项目内部语义评分仍缺专用 Provider、已批准主机和授权摘录；不得使用海关 Provider 或对缺失内容打零分。

- 电气 V2 候选集 Q15 需确认正文范围证据；副本等价关系待人工复核。检索 span 未保存输入输出。

### KI-026 · 2026-12-15 检索历史评分待复核（OPEN）
修订后历史账本未重评，需按已核准范围对不可变执行结果另建批次，复核缺失定位、旧重复名次兼容性及黄金集后关闭。真实模型、完整浏览器流程和 100/1000/10000 规模压测 NOT_VERIFIED。KI-021 前端门禁已接入，部署一致性仍待验收。
