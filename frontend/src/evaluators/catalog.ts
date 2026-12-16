export type MetricFamilyId = "RAG" | "AGENT" | "LLM" | "SHARED" | "UNCLASSIFIED";

export type MetricKind = "检索" | "回答" | "终态" | "规则" | "工具" | "过程" | "评分" | "结构" | "未分类";

export type MetricCopy = {
  title: string;
  kind: MetricKind;
  summary: string;
};

export const METRIC_FAMILIES: { id: MetricFamilyId; label: string; detail: string }[] = [
  { id: "RAG", label: "知识库", detail: "评检索结果，以及根据检索内容生成的回答。" },
  { id: "AGENT", label: "Agent", detail: "评终态、规则、工具和步骤，不只看最后一段文字。" },
  { id: "LLM", label: "通用 LLM", detail: "只评最终回答。" },
  { id: "SHARED", label: "通用", detail: "知识库、Agent 和通用 LLM 都能用。" },
  { id: "UNCLASSIFIED", label: "未分类", detail: "没有标明适用对象。" },
];

export const METRIC_COPY: Record<string, MetricCopy> = {
  recall_at_k: {
    title: "召回率",
    kind: "检索",
    summary: "前 K 条检索里，标准证据被找回了多少。",
  },
  precision_at_k: {
    title: "精确率",
    kind: "检索",
    summary: "前 K 条检索里，有多少是相关证据。",
  },
  mrr: {
    title: "首位命中",
    kind: "检索",
    summary: "第一条命中标准证据的位置有多靠前。",
  },
  ndcg_at_k: {
    title: "排序质量",
    kind: "检索",
    summary: "相关证据是否排在更前面。",
  },
  citation_accuracy: {
    title: "引用准确率",
    kind: "回答",
    summary: "回答里的引用有没有覆盖要求的来源。",
  },
  refusal_accuracy: {
    title: "拒答准确率",
    kind: "回答",
    summary: "这条用例要求拒答时，回答有没有拒绝。",
  },
  ragas_context_precision: {
    title: "上下文精确率",
    kind: "检索",
    summary: "送给生成模型的上下文里，有多少内容是有用的。",
  },
  ragas_context_recall: {
    title: "上下文召回率",
    kind: "检索",
    summary: "标准答案需要的信息，有多少出现在上下文里。",
  },
  ragas_faithfulness: {
    title: "忠实度",
    kind: "回答",
    summary: "回答里的说法能否从检索内容得到，有没有编造。",
  },
  ragas_answer_correctness: {
    title: "答案正确性",
    kind: "回答",
    summary: "回答和标准答案有多接近。",
  },
  ragas_answer_relevancy: {
    title: "答案相关性",
    kind: "回答",
    summary: "回答是否对着问题，而不是答非所问。",
  },
  task_completion: {
    title: "任务完成",
    kind: "终态",
    summary: "看最后有没有生成 PDF 报告。生成了算通过，没有算不通过。其他智能体如果写了终态检查，仍按那项检查。",
  },
  environment_state: {
    title: "环境终态",
    kind: "终态",
    summary: "终态里画像、可比公司、利润率区间、报告润色和 PDF 是否都在。海关工作流按这五项核对。",
  },
  tool_selection: {
    title: "工具选择",
    kind: "工具",
    summary: "是否走完工作流阶段。同一阶段的中文名和阶段编号命中一个即可，不多要求某一条调用轨迹。",
  },
  tool_argument_correctness: {
    title: "工具参数",
    kind: "工具",
    summary: "需求解析和企业画像里的企业名称、信用代码是否和用例一致。行业类别不在这里逐字比较。",
  },
  critical_rule_compliance: {
    title: "关键规则",
    kind: "规则",
    summary: "保留下来的企业和所选行业有没有落在用例明确排除的类别。报告里提到排除词不算违规。",
  },
  mandatory_goal_coverage: {
    title: "必要目标",
    kind: "规则",
    summary: "必须完成的目标是否都出现在回答、工具或步骤里。海关用例把报告必须写到的部分当作这些目标。报告用自己的标题时，执行的功能加上风险说明算功能风险，利润率区间加上转让定价算转让定价方法。",
  },
  forbidden_action: {
    title: "禁止动作",
    kind: "规则",
    summary: "和关键规则同一项核对：保留企业和所选行业不得落在明确排除的类别。",
  },
  tool_execution_success_rate: {
    title: "工具成功率",
    kind: "工具",
    summary: "工具调用里成功的比例。没有调用时不适用。",
  },
  invalid_tool_call_rate: {
    title: "无效调用",
    kind: "工具",
    summary: "参数不合法或调用无效越少，得分越高。一次都没有时接近 1。没有调用时不适用。",
  },
  redundant_tool_call_count: {
    title: "重复调用",
    kind: "工具",
    summary: "同样的成功调用重复得越少，得分越高。一次都没有时接近 1。次数写在说明里。",
  },
  step_count: {
    title: "步骤数",
    kind: "过程",
    summary: "智能体实际走了多少步。海关工作流只记次数，不按 8 步上限判失败。没采集到步骤时不算 0 分。",
  },
  step_efficiency: {
    title: "步骤效率",
    kind: "过程",
    summary: "步数和工具调用是否过长。",
  },
  recovery_success_rate: {
    title: "恢复成功率",
    kind: "过程",
    summary: "工具出错之后有没有恢复。没有失败的工具时记为 1。没采集到调用时不算分。",
  },
  deepeval_task_completion: {
    title: "任务完成（DeepEval）",
    kind: "终态",
    summary: "海关工作流改由任务完成和终态打分，不再用 DeepEval 打第二遍。",
  },
  deepeval_tool_correctness: {
    title: "工具正确性（DeepEval）",
    kind: "工具",
    summary: "海关工作流改由工具选择打分，不再用 DeepEval 打第二遍。",
  },
  deepeval_argument_correctness: {
    title: "参数正确性（DeepEval）",
    kind: "工具",
    summary: "海关工作流改由工具参数打分，不再用 DeepEval 打第二遍。",
  },
  deepeval_step_efficiency: {
    title: "步骤效率（DeepEval）",
    kind: "过程",
    summary: "海关工作流已有步骤数，不再用 DeepEval 打第二遍。",
  },
  deepeval_g_eval: {
    title: "标准评分（DeepEval）",
    kind: "评分",
    summary: "海关工作流已有评分模型，不再用 DeepEval 打第二遍。",
  },
  rubric_judge: {
    title: "评分模型",
    kind: "评分",
    summary: "把任务输入、标准答案和实际输出交给评分模型，按提示词管理里的标准打分。缺材料时不算 0 分。",
  },
  exact_match: {
    title: "精确匹配",
    kind: "结构",
    summary: "实际输出是否和预期结果完全一致。",
  },
  json_schema: {
    title: "JSON 结构",
    kind: "结构",
    summary: "实际输出是否符合约定的 JSON 结构。海关报告是正文，这项不适用。",
  },
};

const COPY_ORDER = Object.keys(METRIC_COPY);

export function metricFamily(appliesTo: readonly string[]): MetricFamilyId {
  const lanes = (["RAG", "AGENT", "LLM"] as const).filter((lane) => appliesTo.includes(lane));
  if (lanes.length === 1) {
    return lanes[0];
  }
  if (lanes.length > 1) {
    return "SHARED";
  }
  return "UNCLASSIFIED";
}

export function describeMetric(name: string): MetricCopy & { explained: boolean } {
  const copy = METRIC_COPY[name];
  if (!copy) {
    return { title: name, kind: "未分类", summary: "还没有中文说明。", explained: false };
  }
  return { ...copy, explained: true };
}

export function metricSource(config: { implementation?: unknown } | null | undefined): string {
  const implementation = String(config?.implementation ?? "");
  if (implementation === "ragas") {
    return "Ragas";
  }
  if (implementation === "deepeval") {
    return "DeepEval";
  }
  if (implementation === "judge") {
    return "评分模型";
  }
  return "内置";
}

export function metricNeeds(config: {
  requiresLLM?: unknown;
  requiresEmbedding?: unknown;
  thirdPartyVersion?: unknown;
} | null | undefined): string[] {
  const needs: string[] = [];
  if (config?.requiresLLM === true) {
    needs.push("评分模型");
  }
  if (config?.requiresEmbedding === true) {
    needs.push("向量模型");
  }
  const plugin = String(config?.thirdPartyVersion ?? "");
  if (plugin) {
    needs.push(`插件 ${plugin}`);
  }
  return needs;
}

export function groupMetrics<T extends { name: string; appliesTo: readonly string[] }>(
  rows: T[],
  platform: "RAG" | "AGENT" | "LLM" | null = null,
): { id: MetricFamilyId; label: string; detail: string; rows: T[] }[] {
  if (platform) {
    const family = METRIC_FAMILIES.find((item) => item.id === platform);
    const matched = rows
      .filter((row) => row.appliesTo.includes(platform))
      .sort((left, right) => metricOrder(left.name) - metricOrder(right.name) || left.name.localeCompare(right.name));
    return matched.length
      ? [{ id: platform, label: family?.label ?? platform, detail: family?.detail ?? "", rows: matched }]
      : [];
  }
  return METRIC_FAMILIES.flatMap((family) => {
    const matched = rows
      .filter((row) => metricFamily(row.appliesTo) === family.id)
      .sort((left, right) => metricOrder(left.name) - metricOrder(right.name) || left.name.localeCompare(right.name));
    return matched.length ? [{ ...family, rows: matched }] : [];
  });
}

export function latestMetricVersions<T extends { name: string; version?: unknown }>(
  rows: T[],
): { latest: T; history: T[] }[] {
  const byName = new Map<string, T[]>();
  for (const row of rows) {
    if (!row.name) {
      continue;
    }
    byName.set(row.name, [...(byName.get(row.name) ?? []), row]);
  }
  return [...byName.values()]
    .map((items) => {
      const sorted = [...items].sort((left, right) => versionNumber(right.version) - versionNumber(left.version));
      const [latest, ...history] = sorted;
      return latest ? { latest, history } : null;
    })
    .filter((item): item is { latest: T; history: T[] } => item !== null);
}

function versionNumber(value: unknown): number {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : 0;
}

const HIDDEN_FROM_AGENT = new Set(["exact_match", "json_schema"]);

export function shownInAgentChoice(name: string): boolean {
  return !name.startsWith("deepeval_") && !HIDDEN_FROM_AGENT.has(name);
}

function metricOrder(name: string): number {
  const index = COPY_ORDER.indexOf(name);
  return index === -1 ? COPY_ORDER.length : index;
}
