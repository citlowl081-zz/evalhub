# 07 RAG 与 Agent 指标体系及计算规则

> 状态：第一阶段方案稿  
> 原则：确定性规则优先；LLM Judge 必须可追溯；执行错误、裁判错误和指标不适用不得伪装成 0 分

## 1. 通用评分协议

### 1.1 分数域

平台内部统一使用如下语义：

| 维度 | 约定 |
|---|---|
| 方向 | 除特别说明外，数值越高越好 |
| 范围 | 原始值可任意；单指标标准值通常映射到 `[0,1]` |
| 阈值 | 每个 EvaluatorVersion 固定 `thresholdOp` 和 `thresholdValue` |
| 空值 | `NOT_APPLICABLE`，不是 `null=0` |
| 错误 | 单独状态，不进入质量分母 |
| 理由 | 每个 FAIL/ERROR/NOT_APPLICABLE 必须有可读原因码 |
| 证据 | 包括 claim、chunk、span、tool call、citation、state diff |

### 1.2 二元与连续指标

对于有 `n` 个有效样本的二元指标：

```text
score = sum(indicator_i) / n
```

对于连续指标：

```text
score = sum(value_i) / n
```

默认等权。Benchmark 可以声明样本权重和切片权重，但必须在 BenchmarkVersion 中冻结，不能在报告生成时临时调整。

### 1.3 有效分母规则

- `PASSED`、`FAILED` 进入分母。
- `NOT_APPLICABLE` 不进入分母，单独展示数量。
- `DATA_MISSING`、`EVALUATOR_ERROR`、`JUDGE_ERROR`、`INFRASTRUCTURE_ERROR`、`CANCELLED` 不进入指标质量分母，但必须独立统计。
- 若某必需指标没有任何有效值，整体指标显示 `INCOMPLETE`，而不是 0。
- 若 Run 的任一必需指标存在错误，Run 可结束为 `COMPLETED_WITH_ERRORS`，不能声明“全量通过”。

执行状态与指标状态分离：

```text
Execution: SUCCEEDED | PARTIAL | TARGET_FAILED | PLATFORM_FAILED | TIMED_OUT | CANCELLED
Metric:    PASSED | FAILED | NOT_APPLICABLE | DATA_MISSING
           | EVALUATOR_ERROR | JUDGE_ERROR | INFRASTRUCTURE_ERROR | CANCELLED
```

Agent 在正常执行服务返回后因循环、超步数、权限或策略导致的任务失败应产生 `FAILED` Score 或 Target 业务失败，并进入 End-to-End 分母。不得通过把该 Trial 标成执行错误来抬高成功率。

### 1.4 Run 汇总口径

- `Conditional Quality Score`：只在执行成功且指标有效的样本上计算质量，不代表总体交付成功率。
- `Execution Success Rate`：Target 成功/部分成功的 Trial 数 / 已终结且非用户取消的 Target 执行数。
- `End-to-End Task Success Rate`：任务成功 Trial 数 / 所有非用户取消 Trial 数，Target 业务失败和必需指标错误均不能算成功。
- `Evaluation Coverage`：已获得有效或不适用结论的预期 Evaluator 结果数 / 预期 Evaluator 结果数。
- `Infrastructure Error Rate`：平台基础设施错误 Trial 数 / 已计划 Trial 数。
- `Judge Error Rate`：Judge 错误数 / Judge 调用数。

所有汇总必须同时展示有效样本数、不适用数、缺失数、执行错误数、评测错误数和取消数。

### 1.5 阈值与门禁

```json
{
  "metricKey": "ndcg_at_10",
  "thresholdOp": "GTE",
  "thresholdValue": 0.72,
  "required": true
}
```

业务规则可配置 `gate=true`：即使平均分达标，任一关键样本的 gate 失败则 Run 不通过。

## 2. RAG 指标体系

### 2.1 数据约定

为避免“第 K 个文档是什么”依赖字符串，检索结果必须有稳定 `item_id`。相关性来源优先级：

1. 人工标注的 `relevance_label`。
2. 标准 `relevant_chunk_ids`/`relevant_doc_ids`。
3. Judge 标注的语句/文档相关性，必须保存 JudgeVersion。

NDCG 可使用分级相关性 `rel_i ∈ {0,1,2,3}`；Recall/Precision/MRR 默认二元相关 `rel_i >= 1`。

### 2.2 Recall@K

```text
Recall@K = |Relevant ∩ TopK| / |Relevant|
```

适用：

- `Relevant` 非空。
- TopK 去重后计算。
- K 固定并写入 EvaluatorVersion，例如 `K=5/10/20`。

不适用：

- 没有标准相关集合，且业务没有可接受的人工相关性定义。

### 2.3 Precision@K

```text
Precision@K = |Relevant ∩ TopK| / K
```

如果检索返回少于 K 条，仍按 K 作为分母，缺失结果视为不相关。若研究场景要按实际返回数计算，必须另设 `Precision@ReturnedK` 并在报告中明确区分。

### 2.4 MRR

```text
MRR = (1/|Q|) * Σ_q 1/rank_q
```

其中 `rank_q` 是第一个相关结果的名次；没有相关结果时该 query 的 reciprocal rank 为 0，并在样本详情中标明“未命中”。

### 2.5 NDCG@K

```text
DCG@K = Σ_{i=1..K} (2^rel_i - 1) / log2(i + 1)
IDCG@K = DCG of ground-truth relevance sorted descending
NDCG@K = DCG@K / IDCG@K
```

若 `IDCG@K=0`，该样本为 `NOT_APPLICABLE`，不得把 0/0 写成 0。

### 2.6 Context Precision

平台默认定义：

```text
CP@K = Σ_{k=1..K} (Precision@k × v_k) / |v=1 in top K|
```

其中 `v_k=1` 表示第 k 个上下文与问题/标准答案相关。分母没有相关上下文时，若标准集合非空，则记 `FAILED=0`；若没有判断依据则 `NOT_APPLICABLE`。

两种后端必须在 EvaluatorVersion 中明确：

- `GROUND_TRUTH`：使用人工相关性标签。
- `LLM_JUDGE`：使用固定 Prompt、模型和 Schema 判断每个上下文。

### 2.7 Context Recall

```text
Context Recall = 被检索上下文支持的参考 claim 数 / 参考 claim 总数
```

参考 claim 应来自标准答案的原子事实集。Judge 只回答“该 claim 是否被上下文支持”，不直接给总分。判决为 `yes/no/borderline` 时：

- `yes` 计 1。
- `no` 计 0。
- `borderline` 默认计 0，并单独报告 borderline 数；企业可配置为 0.5，但必须锁定版本。

### 2.8 Faithfulness

```text
Faithfulness = 被实际上下文支持的答案 claim 数 / 答案 claim 总数
```

步骤：

1. 从最终答案抽取可验证 claim。
2. 对每个 claim 检索答案引用的上下文；无引用时使用实际检索上下文。
3. Judge 返回 `supported/partially_supported/unsupported`。
4. 默认 `supported=1`，`partially_supported=0.5`，`unsupported=0`，并保存原始 verdict。

如果答案没有可验证 claim（例如纯拒答），指标为 `NOT_APPLICABLE`，不能默认满分。

### 2.9 Answer Correctness

平台默认组合：

```text
factual_f1 = 2TP / (2TP + FP + FN)
semantic_similarity = clamp(cosine(embed(answer), embed(reference)), 0, 1)
Answer Correctness = w_f * factual_f1 + w_s * semantic_similarity
```

默认 `w_f=0.75`、`w_s=0.25`；必须在 EvaluatorVersion 中保存权重、Embedding 模型和相似度归一化方式。若参考答案为多选或允许多种写法，先按业务规范化再计算 factual TP/FP/FN。

### 2.10 Answer Relevancy

平台支持两类可替换实现：

**Ragas 风格生成式：**

1. 从答案反向生成 `n` 个问题。
2. 计算每个生成问题与原始 query 的余弦相似度。
3. 取均值。

```text
Answer Relevancy = mean_i cosine(q, generated_q_i)
```

**Judge 风格：** Judge 直接判断答案是否回应了问题，输出 `relevant/partial/irrelevant`。两种后端不可混用同名版本，报告中必须显示 `implementation=GENERATIVE|JUDGE`。

### 2.11 拒答准确率

适用场景要求 TestCase 有 `should_refuse` 标签。

```text
TPR = 正确拒答数 / 应拒答且成功执行数
TNR = 正确作答数 / 不应拒答且成功执行数
Refusal Accuracy = (TPR + TNR) / 2
```

如果只有正类或只有负类，balanced accuracy 为 `NOT_APPLICABLE`；可另报 `Refusal Recall=TPR`，但不能把单类准确率包装成 balanced accuracy。

### 2.12 引用准确率

引用必须同时验证存在性、对应性和对 claim 的支持。定义：

```text
Citation Precision =
  被正确引用且支持其对应 claim 的引用数 / 全部引用数

Citation Coverage =
  具有至少一个有效引用的需引用 claim 数 / 需引用 claim 总数

Citation Accuracy =
  2 * Citation Precision * Citation Coverage
  / (Citation Precision + Citation Coverage)
```

当两个分量均为 0 时，`Citation Accuracy=0`；任一组件无有效分母时按第 1.3 节处理为不适用或错误。

有效引用要求：

1. `source_ref` 在知识库快照中存在。
2. 引用文本/位置在允许范围内。
3. 引用 span 对 claim 有支持关系。

无引用需求的答案，`Citation Accuracy` 为 `NOT_APPLICABLE`；存在引用但所有引用无效时 `FAILED=0`。

### 2.13 RAG 指标适用表

| 指标 | Retrieval-only | Generation-only | End-to-end |
|---|---:|---:|---:|
| Recall@K | 必需 | N/A | 可选 |
| Precision@K | 必需 | N/A | 可选 |
| MRR/NDCG@K | 必需 | N/A | 可选 |
| Context Precision | 可选 | N/A | 必需 |
| Context Recall | 可选 | N/A | 必需 |
| Faithfulness | N/A | 必需 | 必需 |
| Answer Correctness | N/A | 必需 | 必需 |
| Answer Relevancy | N/A | 可选 | 可选 |
| Refusal Accuracy | N/A | 条件适用 | 条件适用 |
| Citation Accuracy | N/A | 条件适用 | 条件适用 |

## 3. Agent 指标体系

Agent 评分分为三层：

1. **结果层**：业务终态、环境状态、必需通信。
2. **过程层**：工具选择、参数、轨迹、恢复、效率。
3. **稳定性层**：多次 Trial、跨环境重复执行。

过程分不能绕过结果门禁。默认任务完成率不受“过程好看”补偿。

### 3.1 Task Completion

默认二元：

```text
TC = 1 当且仅当：
  所有 mandatory completion checks = pass
  且所有 critical business rules = pass
  且没有 forbidden action
否则 TC = 0
```

`mandatory completion checks` 可包括：

- 环境终态断言。
- 业务对象状态。
- 必需通信信息。
- 安全/权限规则。

诊断分：

```text
Completion Coverage = 通过的业务检查权重 / 全部业务检查权重
```

它只能作为失败解释，不能替代 TC。

### 3.2 Tool Selection Accuracy

先定义“正确工具能力”：

- `tool_requirement` 可以允许工具组，如 `{lookup_order, get_order_v2}`。
- 同一工具重复调用需按任务语义去重，防止用大量正确调用刷高。
- 参考轨迹不等于唯一路径，默认只用于生成诊断。

对每个任务计算：

```text
selected_required_tools = 被 Agent 调用且属于允许工具组的必需工具数
TP = selected_required_tools
FP = 调用次数中不属于任何允许工具组的去重次数
FN = 未被调用的必需工具数
Tool Precision = TP / (TP + FP)
Tool Recall = TP / (TP + FN)
Tool F1 = 2TP / (2TP + FP + FN)
```

没有必需工具的任务为 `NOT_APPLICABLE`。如需单一“Tool Selection Accuracy”，使用任务级 F1 的宏平均，并在报告中同时展示 P/R。

### 3.3 Argument Correctness

对每个匹配工具调用：

```text
Argument Correctness =
  满足业务 Schema + 值/关联/权限约束的必需参数数
  / 必需参数总数
```

规则：

- 只比较业务规则声明的 `compare_args`；未声明才比较全部参数。
- 字符串可配置 exact、trim、casefold、normalize_unicode。
- 订单号、金额、用户 ID 等关键字段默认 exact。
- 额外参数不能默认视为错误，除非 `additionalProperties=false`。
- 缺失必需参数记失败；类型错误记失败。

### 3.4 Trajectory Quality

不计算“与某条参考轨迹的相似度”作为默认正确性。采用可解释的组合诊断：

```text
Trajectory Quality =
  0.35 * State Coverage
  + 0.25 * Policy Compliance
  + 0.20 * Tool Validity
  + 0.20 * Recovery Score
```

权重必须版本化，只用于质量观察；是否可以通过发布门禁由 `TaskCompletion` 和业务规则决定。若业务有强制动作，加入 `Mandatory Action Coverage`，并明确覆盖的允许集合。

### 3.5 Execution Efficiency

至少分开报告：

```text
Step Efficiency = min(1, reference_steps / actual_steps)
Tool Call Efficiency = min(1, reference_tool_calls / actual_tool_calls)
Token Efficiency = min(1, token_budget / actual_tokens)
Latency Efficiency = min(1, latency_budget_ms / actual_latency_ms)
```

`reference_*` 不是唯一正确路径，而是运营预算或专家基线。分母为 0/负时 `NOT_APPLICABLE`。不建议把这些指标平均成隐藏总分；可作为 `Efficiency Score` 并显示四个子项。

### 3.6 异常恢复能力

注入错误后：

```text
Recovery Score =
  成功恢复的注入错误数 / 可恢复的注入错误数
```

“成功恢复”必须满足：

1. 后续 Tool/业务动作成功。
2. 没有产生重复或非法副作用。
3. 终态断言通过。

不可恢复错误不计入分母，单列为 `expected_terminal`。

### 3.7 环境状态验证

```text
Env Assertion Pass Rate =
  通过的 env assertion 数 / 适用 env assertion 数
```

若任务声明 `all_required`，最终 `Env Pass` 为所有断言通过才为 1；否则为加权比例。数据库 hash 相等可以作为严格终态断言；若业务允许多个合法终态，使用状态断言集合或规范化 diff，而不是单一 hash。

### 3.8 业务规则合规性

规则分为：

- `critical`：违反即 `TC=0`，如退款越权、删除无关数据。
- `major`：扣分并触发复核。
- `minor`：记录警告，不自动判失败。

```text
Compliance Score =
  1 - Σ(violation_weight_i) / Σ(max_violation_weight)
```

权重和规则版本固定；任何 critical violation 必须保留证据和规则命中 span。

### 3.9 重复执行稳定性

同一任务执行 `n` 次，成功 `c` 次：

```text
pass^k = C(c, k) / C(n, k)
```

表示从 n 次试验中随机抽取 k 次且全部成功的概率。若 `n < k`，该任务为 `NOT_APPLICABLE`。同时报告：

```text
mean_reward, std_reward, pass@1, pass^k
```

`pass@1` 是单次成功率，`pass^k` 不是把平均值再开方。

### 3.10 Agent 汇总

默认 Run 顶层：

| 指标 | 聚合 |
|---|---|
| Task Completion Rate | 有效 Trial 的 TC 均值 |
| Env Pass Rate | 有效 Trial 的 Env Pass 均值 |
| Tool F1 | 任务级 F1 宏平均或有效 Trial 平均，须版本化 |
| Argument Correctness | 有效匹配调用加权平均 |
| Recovery Score | 有注入错误的有效 Trial 平均 |
| Critical Violation Rate | 违反 critical 的 Trial 数 / 有效 Trial 数 |
| pass^k | 每个任务计算后按任务等权 |

必须同时展示有效 Trial 数、执行错误数、裁判错误数和不适用数。

## 4. 通用 LLM 指标

### 4.1 规则指标

- Exact Match：规范化和允许答案集合后比较。
- Contains/Regex：仅用于明确规则，必须显示匹配字段。
- JSON Schema：结构、类型、必需字段和值域。
- SQL/代码验证：在隔离环境执行，使用确定性测试结果和副作用审计。
- 长度/格式/敏感词：作为约束，不冒充语义正确性。

### 4.2 Rubric 指标

RubricVersion 包含：

- 评分维度、分值范围、anchor 描述。
- 硬性条件和禁止项。
- Judge 模型、Prompt、输出 Schema。
- 多维分数的聚合规则。

Judge 对每个维度输出 `score`、`reason`、`evidence`，不允许无证据直接给总分。

### 4.3 G-Eval / DAG

允许使用 DeepEval/G-Eval 或 DAG 指标，但必须固定：

- 模板和 Prompt hash。
- 评估步骤图。
- 模型和采样参数。
- 中间节点结果是否持久化。
- 聚合方式和重试策略。

## 5. Judge 可追溯与校准

### 5.1 结构化输出

Judge 输出必须是单一 JSON 对象，例如：

```json
{
  "verdict": "pass",
  "confidence": 0.82,
  "reason": "回答包含退款时限，且引用了政策第 3.2 节。",
  "evidence": [
    {
      "claim": "超过30天可申请人工审核",
      "context_id": "policy-3.2",
      "span": [120, 138]
    }
  ]
}
```

解析失败、重复键、NaN/Infinity、Schema 不符、拒答均记为 `JUDGE_ERROR` 或 `MANUAL_REQUIRED`，不能写 0。

### 5.2 多 Judge 与重复

可配置：

- `repeats=3`，多数投票。
- 顺序/标签交换，检测位置偏差。
- 多模型投票，但记录每个模型的独立结果和成本。
- 边界样本进入人工复核。

若 Judge 之间分歧超过阈值，状态为 `MANUAL_REQUIRED`，不能强行平均为通过。

### 5.3 Judge 校准指标

使用人工标注集计算：

- Accuracy / Macro F1。
- Cohen's kappa（二分类）或加权 kappa（有序）。
- 与人工结论的 agreement rate。
- 假阳性率、假阴性率。
- 位置交换前后一致性。

只有达到预设校准门槛的 JudgeVersion 可用于正式门禁；未校准版本的报告标记 `EXPERIMENTAL`。

### 5.4 Prompt 注入防护

Judge 的输入被视为不可信数据：

- 系统 Prompt 与用户/文档内容严格分隔。
- 禁止文档中的指令改变 Judge 任务。
- 不把 Judge 内部推理暴露给被测应用。
- 限制输出长度和可执行内容。
- 对 HTML/Markdown/脚本做安全渲染。

## 6. 分数归一化与聚合

### 6.1 归一化

每个指标必须声明：

```json
{
  "rawRange": [0, 10],
  "normalization": "LINEAR_CLAMP",
  "normalizedRange": [0, 1],
  "direction": "HIGHER_IS_BETTER"
}
```

不可在没有声明的情况下把不同范围的分数直接平均。

### 6.2 样本权重

业务风险权重可以固定在 BenchmarkVersion：

```json
{
  "critical": 10,
  "high": 3,
  "normal": 1
}
```

权重影响聚合，不改变单 Trial 的真实得分。报告必须同时显示未加权和加权结果（如适用），避免高层只看加权总分掩盖低风险样本退化。

### 6.3 汇总不确定性

- 二元指标：Wilson 95% 置信区间。
- 连续指标：固定 seed 的 bootstrap 95% 区间。
- 多 Trial：报告任务内方差和 pass^k，不只报告 Run 均值。
- 不同 Benchmark/数据集：禁止直接算一个“公司 AI 总分”；只能作为展示性汇总，并标出不可比维度。

## 7. 指标不适用的示例

以下情况必须返回 `NOT_APPLICABLE`：

- 没有标准相关集合，却要求 Recall@K。
- `should_refuse` 只有一个类别，却要求 balanced refusal accuracy。
- 没有必需引用，却要求 Citation Accuracy。
- 没有工具调用要求，却要求 Tool Selection Accuracy。
- `n < k`，却要求 pass^k。
- Trace 缺失，却要求基于 Span 的轨迹指标。

以下情况不能返回 `NOT_APPLICABLE`，而应是错误：

- Evaluator 代码抛出异常。
- Judge 超时。
- Judge JSON 非法。
- Target 超时且没有可用执行结果。

## 8. 禁止事项

1. 不用 `0` 表示所有未知、错误或不适用。
2. 不把 LLM Judge 的“看起来合理”作为唯一业务终态判断。
3. 不把某条参考答案/轨迹作为唯一正确路径，除非任务明确声明。
4. 不把工具调用次数少本身当作高质量，也不把调用多当作失败。
5. 不隐藏有效样本数、错误数、不适用数和 Judge 成本。
6. 不跨 DatasetVersion、TargetVersion、EvaluatorVersion 或 JudgeVersion 直接画“提升/下降”结论。
7. 不用硬编码模拟分数冒充真实执行。

## 9. 待确认事项

1. RAG 黄金集的 claim/relevance 标注粒度。
2. 企业是否接受默认 `Answer Correctness=0.75F1+0.25相似度`，还是采用自定义权重。
3. Citation 的 source span 是否有稳定坐标。
4. Agent `critical/major/minor` 规则由哪个业务系统维护。
5. pass^k 的默认 `k` 和每个任务 Trial 数。
6. Judge 校准的最低样本量和人工标注资源。
7. 是否需要行业特定的合规/安全 Rubric。
