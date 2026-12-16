import { shownInAgentChoice } from "../evaluators/catalog";

export type EvalModule = "RAG" | "LLM" | "AGENT";

export const EVAL_MODULES: { value: EvalModule; label: string; detail: string }[] = [
  { value: "RAG", label: "知识库", detail: "评检索和生成。需要选择只评检索、只评生成，或检索加生成。" },
  { value: "LLM", label: "通用 LLM", detail: "只评最终回答。不使用工具调用、轨迹或检索指标。" },
  { value: "AGENT", label: "Agent", detail: "评智能体的回答、工具和轨迹。被测系统没采集到的部分会写明。" },
];

const FIELD_LABELS: Record<string, string> = {
  "execution.output": "最终输出",
  "execution.output.answer": "最终回复",
  "execution.toolCalls": "工具调用",
  "execution.toolCalls.arguments": "工具参数",
  "execution.agentSteps": "智能体步骤",
  "execution.trace": "轨迹",
  "execution.llmCalls": "模型调用",
  "execution.environmentSnapshot.state": "环境终态",
  "execution.retrieval.items": "检索结果",
  "execution.retrieval.actualGenerationContexts": "实际生成上下文",
  TOOLS: "工具",
  TRACE: "轨迹",
  RETRIEVAL: "检索",
};

export type MetricRef = {
  id: string;
  name: string;
  appliesTo: string[];
};

export function metricRef(row: { id?: unknown; name?: unknown; appliesTo?: unknown }): MetricRef {
  return {
    id: String(row.id ?? ""),
    name: String(row.name ?? ""),
    appliesTo: Array.isArray(row.appliesTo) ? row.appliesTo.map(String) : [],
  };
}

export function arrayOfIds(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String).filter(Boolean) : [];
}

export function metricsForModule(
  metrics: MetricRef[],
  benchmarkIds: string[],
  module: EvalModule,
): { selected: MetricRef[]; skipped: MetricRef[] } {
  const selectedIds = new Set(benchmarkIds);
  const inBenchmark = metrics.filter(
    (item) => selectedIds.has(item.id) && (module !== "AGENT" || shownInAgentChoice(item.name)),
  );
  return {
    selected: inBenchmark.filter((item) => item.appliesTo.includes(module)),
    skipped: inBenchmark.filter((item) => !item.appliesTo.includes(module)),
  };
}

export function incompatibilityText(metrics: unknown, capabilities: unknown): string {
  const rows = Array.isArray(metrics) ? metrics : [];
  const caps = Array.isArray(capabilities) ? capabilities.map((item) => labelToken(String(item))) : [];
  const lines = rows.map((item) => metricLine(item)).filter(Boolean);
  const capability = caps.length > 0 ? caps.join("、") : "没有声明检索、工具或轨迹";
  return [`被测系统当前能力：${capability}。`, ...lines, "任务没有提交。"].join("");
}

export function validationDetails(details: unknown): string {
  if (!Array.isArray(details)) {
    return "";
  }
  return details
    .map((item) => {
      if (!item || typeof item !== "object") {
        return "";
      }
      const record = item as { loc?: unknown; msg?: unknown };
      const loc = Array.isArray(record.loc)
        ? record.loc.map(String).filter((part) => part !== "body").join(".")
        : "";
      const message = String(record.msg ?? "");
      if (message.toLowerCase().includes("extra")) {
        return loc ? `多传了接口不接受的字段 ${loc}` : "多传了接口不接受的字段";
      }
      if (message.toLowerCase().includes("field required")) {
        return loc ? `缺少字段 ${loc}` : "缺少必填字段";
      }
      return loc ? `${loc}：${message}` : message;
    })
    .filter(Boolean)
    .join("；");
}

function metricLine(item: unknown): string {
  if (!item || typeof item !== "object") {
    return "";
  }
  const record = item as { name?: unknown; reasons?: unknown };
  const name = String(record.name ?? "未命名指标");
  const reasons = Array.isArray(record.reasons) ? record.reasons.map((reason) => explainReason(String(reason))) : [];
  return `${name}：${reasons.join("，") || "与当前模块不兼容"}。`;
}

function explainReason(reason: string): string {
  const capabilities = reason.match(/missing capabilities \[(.*)\]/);
  if (capabilities) {
    return `缺少能力 ${labelList(capabilities[1])}`;
  }
  const fields = reason.match(/missing fields \[(.*)\]/);
  if (fields) {
    return `缺少结果 ${labelList(fields[1])}`;
  }
  const mode = reason.match(/unsupported mode (\S+)/);
  if (mode) {
    return `不支持评测方式 ${mode[1]}`;
  }
  if (reason.includes("judge config")) {
    return "需要先在模型配置里指定评分模型";
  }
  if (reason.includes("embedding provider")) {
    return "需要向量模型";
  }
  if (reason.includes("deepeval")) {
    return "当前环境没有安装 DeepEval";
  }
  if (reason.includes("MOCK/TEST/SANDBOX")) {
    return "HTTP 智能体必须标明 TEST、MOCK 或 SANDBOX";
  }
  return reason;
}

function labelList(raw: string): string {
  return raw
    .split(",")
    .map((item) => labelToken(item.trim().replaceAll("'", "")))
    .filter(Boolean)
    .join("、");
}

function labelToken(token: string): string {
  return FIELD_LABELS[token] ?? token;
}
