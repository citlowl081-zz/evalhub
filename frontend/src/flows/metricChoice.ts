import { describeMetric, shownInAgentChoice, type MetricKind } from "../evaluators/catalog";

export type MetricOffer = {
  id: string;
  name: string;
  appliesTo?: readonly string[];
  requiredFields?: readonly string[];
  config?: {
    implementation?: unknown;
    requiresLLM?: unknown;
    requiresEmbedding?: unknown;
  } | null;
};

export type MetricChoice = {
  id: string;
  name: string;
  title: string;
  summary: string;
  kind: MetricKind;
  enabled: boolean;
  reason: string | null;
  defaultOn: boolean;
};

export type RagMode = "RETRIEVAL_ONLY" | "GENERATION_ONLY" | "END_TO_END";

const RAG_RETRIEVAL_DEFAULTS = new Set(["recall_at_k", "precision_at_k", "mrr", "ndcg_at_k"]);

const AGENT_DEFAULTS = new Set([
  "tool_execution_success_rate",
  "invalid_tool_call_rate",
  "redundant_tool_call_count",
  "recovery_success_rate",
]);

const SNAPSHOT_ADAPTERS = new Set([
  "scripted-agent",
  "openai-compatible-agent",
  "deterministic-bm25-rag",
  "advanced-rag",
  "customs-gateway",
]);

const KIND_ORDER: MetricKind[] = ["工具", "过程", "终态", "规则", "评分", "检索", "回答", "结构", "未分类"];

export function metricChoices(input: {
  lane: "RAG" | "AGENT" | "LLM" | null;
  metrics: MetricOffer[];
  capabilities: readonly string[];
  adapterName: string;
  adapterConfig: Record<string, unknown> | null;
  hasJudge: boolean;
  ragMode?: RagMode | null;
}): MetricChoice[] {
  const provided = providedFields(input);
  const blocked = laneBlocker(input);
  return input.metrics
    .filter((metric) => input.lane !== null && (metric.appliesTo ?? []).includes(input.lane))
    .filter((metric) => input.lane !== "AGENT" || shownInAgentChoice(metric.name))
    .map((metric) => toChoice(metric, input, provided, blocked))
    .sort(
      (left, right) =>
        KIND_ORDER.indexOf(left.kind) - KIND_ORDER.indexOf(right.kind) ||
        left.title.localeCompare(right.title, "zh"),
    );
}

export function groupMetricChoices(choices: MetricChoice[]): { kind: MetricKind; rows: MetricChoice[] }[] {
  return KIND_ORDER.flatMap((kind) => {
    const rows = choices.filter((item) => item.kind === kind);
    return rows.length ? [{ kind, rows }] : [];
  });
}

function toChoice(
  metric: MetricOffer,
  input: {
    lane: "RAG" | "AGENT" | "LLM" | null;
    capabilities: readonly string[];
    adapterConfig: Record<string, unknown> | null;
    hasJudge: boolean;
    ragMode?: RagMode | null;
  },
  provided: Set<string>,
  blocked: string | null,
): MetricChoice {
  const copy = describeMetric(metric.name);
  const reason = choiceReason(metric, input, provided, blocked);
  const enabled = reason === null;
  const agentDefault =
    input.lane === "AGENT" && input.capabilities.includes("TOOLS") && AGENT_DEFAULTS.has(metric.name);
  const retrievalDefault = input.lane === "RAG" && RAG_RETRIEVAL_DEFAULTS.has(metric.name);
  const defaultOn =
    enabled && (metric.name === "rubric_judge" ? input.hasJudge : agentDefault || retrievalDefault);
  return {
    id: metric.id,
    name: metric.name,
    title: copy.title,
    summary: copy.summary,
    kind: copy.kind,
    enabled,
    reason,
    defaultOn,
  };
}

function choiceReason(
  metric: MetricOffer,
  input: {
    lane: "RAG" | "AGENT" | "LLM" | null;
    hasJudge: boolean;
    adapterConfig: Record<string, unknown> | null;
    ragMode?: RagMode | null;
  },
  provided: Set<string>,
  blocked: string | null,
): string | null {
  const config = metric.config ?? {};
  if (input.lane === "RAG" && !input.ragMode) {
    return "先选择评测方式";
  }
  if (input.lane === "RAG") {
    const missing = (metric.requiredFields ?? []).find(
      (field) => field.startsWith("execution.") && !provided.has(field),
    );
    if (missing) {
      return ragFieldReason(missing, input.ragMode);
    }
  }
  if (config.requiresEmbedding === true && !input.adapterConfig?.embedding_provider_version_id) {
    return "需要向量模型";
  }
  if (config.requiresLLM === true && !input.hasJudge) {
    return "还没有使用中的打分模型和提示词";
  }
  if (input.lane === "AGENT" && blocked) {
    return blocked;
  }
  if (input.lane === "AGENT") {
    const missing = (metric.requiredFields ?? []).find(
      (field) => field.startsWith("execution.") && !covers(provided, field),
    );
    if (missing) {
      return missingFieldReason(missing);
    }
  }
  return null;
}

function laneBlocker(input: {
  lane: "RAG" | "AGENT" | "LLM" | null;
  adapterName: string;
  adapterConfig: Record<string, unknown> | null;
}): string | null {
  if (input.lane !== "AGENT") {
    return null;
  }
  const mode = String(input.adapterConfig?.agent_execution_mode ?? "").toUpperCase();
  if (input.adapterName === "configurable-http" && !["MOCK", "TEST", "SANDBOX"].includes(mode)) {
    return "这个 HTTP 被测系统没有声明 MOCK、TEST 或 SANDBOX";
  }
  return null;
}

function providedFields(input: {
  lane: "RAG" | "AGENT" | "LLM" | null;
  capabilities: readonly string[];
  adapterName: string;
  adapterConfig: Record<string, unknown> | null;
  ragMode?: RagMode | null;
}): Set<string> {
  if (input.lane === "RAG") {
    return ragFields(input);
  }
  if (input.lane !== "AGENT") {
    return new Set();
  }
  const config = input.adapterConfig ?? {};
  const fields = new Set(["execution.output", "execution.output.answer"]);
  const mapping = config.response_mapping;
  const snapshotMapped =
    mapping !== null &&
    typeof mapping === "object" &&
    "environmentSnapshot" in mapping &&
    Boolean((mapping as Record<string, unknown>).environmentSnapshot);
  if (SNAPSHOT_ADAPTERS.has(input.adapterName) || config.provides_environment_snapshot || snapshotMapped) {
    fields.add("execution.environmentSnapshot.state");
  }
  if (input.capabilities.includes("TOOLS")) {
    fields.add("execution.toolCalls");
    fields.add("execution.toolCalls.arguments");
  }
  if (input.capabilities.includes("TRACE")) {
    fields.add("execution.trace");
    fields.add("execution.agentSteps");
    fields.add("execution.llmCalls");
  }
  if (config.black_box) {
    return new Set(["execution.output", "execution.output.answer"]);
  }
  return fields;
}

function ragFields(input: {
  capabilities: readonly string[];
  adapterName: string;
  adapterConfig: Record<string, unknown> | null;
  ragMode?: RagMode | null;
}): Set<string> {
  const mode = input.ragMode;
  const fields = new Set<string>();
  if (!mode) {
    return fields;
  }
  const retrieval = mode === "RETRIEVAL_ONLY" || mode === "END_TO_END";
  const generation = mode === "GENERATION_ONLY" || mode === "END_TO_END";
  if (retrieval && input.capabilities.includes("RETRIEVAL")) {
    fields.add("execution.retrieval.items");
  }
  if (
    retrieval &&
    (input.adapterName === "advanced-rag" || input.adapterConfig?.provides_actual_generation_contexts)
  ) {
    fields.add("execution.retrieval.actualGenerationContexts");
  }
  if (generation) {
    fields.add("execution.output");
    fields.add("execution.output.answer");
    if (providesCitations(input)) {
      fields.add("execution.output.citations");
    }
  }
  return fields;
}

function providesCitations(input: { adapterName: string; adapterConfig: Record<string, unknown> | null }): boolean {
  if (input.adapterName === "advanced-rag" || input.adapterName === "electric-kb") {
    return true;
  }
  const mapping = input.adapterConfig?.response_mapping;
  return mapping !== null && typeof mapping === "object" && Boolean((mapping as Record<string, unknown>).citations);
}

function ragFieldReason(field: string, mode: RagMode | null | undefined): string {
  if (field.startsWith("execution.output") && mode === "RETRIEVAL_ONLY") {
    return "只评检索不会生成回答";
  }
  if (field.startsWith("execution.retrieval") && mode === "GENERATION_ONLY") {
    return "只评生成不评检索结果";
  }
  if (field === "execution.output.citations") {
    return "这次不会采集回答里的引用";
  }
  if (field.startsWith("execution.retrieval.actualGenerationContexts")) {
    return "被测系统没有送给生成模型的上下文";
  }
  return missingFieldReason(field);
}

function covers(provided: Set<string>, field: string): boolean {
  return [...provided].some(
    (item) => item === field || field.startsWith(`${item}.`) || item.startsWith(`${field}.`),
  );
}

function missingFieldReason(field: string): string {
  if (field.startsWith("execution.toolCalls")) {
    return "被测系统没有工具调用";
  }
  if (
    field.startsWith("execution.agentSteps") ||
    field.startsWith("execution.trace") ||
    field.startsWith("execution.llmCalls")
  ) {
    return "被测系统没有轨迹";
  }
  if (field.startsWith("execution.retrieval")) {
    return "被测系统没有检索结果";
  }
  if (field.startsWith("execution.environmentSnapshot")) {
    return "被测系统没有环境终态";
  }
  return "被测系统没有这项指标要的结果";
}
