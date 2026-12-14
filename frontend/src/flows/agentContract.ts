import { asRecord, text } from "../lib/display";

export type AgentInputShape = "query" | "messages" | "fields";
export type AgentOutputShape = "text" | "tools" | "fields";

export type AgentContract = {
  input: AgentInputShape;
  output: AgentOutputShape;
};

export type ContractSample = {
  caseKey: string;
  caseType: string;
  hasQuery: boolean;
  hasMessages: boolean;
  fieldNames: string[];
  hasAttachment: boolean;
  evaluationFields: string[];
};

export const INPUT_SHAPES: { value: AgentInputShape; label: string; detail: string }[] = [
  { value: "query", label: "一个问题", detail: "智能体收到 targetInput.query。业务字段仍可放在 options 里。" },
  { value: "messages", label: "多轮消息", detail: "智能体收到 targetInput.messages。没有消息的样本不会被当成多轮对话。" },
  { value: "fields", label: "业务字段", detail: "智能体读取 options 里的业务字段。标准答案不在这里。" },
];

export const OUTPUT_SHAPES: { value: AgentOutputShape; label: string; detail: string }[] = [
  { value: "text", label: "最终回复", detail: "评分看最终文字。预期答案留在评测上下文，不发给智能体。" },
  { value: "tools", label: "工具与终态", detail: "评分看工具调用和结束状态，不把一段回复当成唯一完成标准。" },
  { value: "fields", label: "结构化字段", detail: "评分对照评测上下文里的字段名。字段值不会出现在创建页上。" },
];

export function contractFromCase(row: Record<string, unknown>): ContractSample {
  const input = asRecord(row.targetInput) ?? {};
  const options = asRecord(input.options) ?? {};
  const messages = Array.isArray(input.messages) ? input.messages : [];
  const report = asRecord(options.auditReport);
  const names = Array.isArray(row.evaluationFieldNames) ? row.evaluationFieldNames : [];
  return {
    caseKey: text(row.caseKey) || "未命名用例",
    caseType: text(row.caseType) || "未声明",
    hasQuery: Boolean(text(input.query)),
    hasMessages: messages.length > 0,
    fieldNames: Object.keys(options).filter((key) => key !== "auditReport"),
    hasAttachment: Boolean(report && (report.attached === true || text(report.sha256) || text(report.filename))),
    evaluationFields: names.map((item) => text(item)).filter(Boolean),
  };
}

export function contractBlockers(contract: AgentContract, samples: ContractSample[]): string[] {
  if (samples.length === 0) {
    return ["这个 Benchmark 还没有样本，看不出智能体的输入输出。"];
  }
  const problems: string[] = [];
  if (contract.input === "query" && samples.some((item) => !item.hasQuery)) {
    problems.push("有样本没有问题文本。只接收一个问题的智能体发不出这些样本。");
  }
  if (contract.input === "messages" && samples.some((item) => !item.hasMessages)) {
    problems.push("有样本没有多轮消息。这个智能体不能把单句问题当成对话记录。");
  }
  if (contract.input === "fields" && samples.some((item) => item.fieldNames.length === 0 && !item.hasAttachment)) {
    problems.push("有样本没有业务字段，也没有附件。按字段接入时这些样本没有可发送的输入。");
  }
  if (contract.output === "tools" && samples.every((item) => item.caseType !== "AGENT")) {
    problems.push("工具与终态需要 AGENT 样本。当前样本类型对不上。");
  }
  if (contract.output === "fields" && samples.every((item) => item.evaluationFields.length === 0)) {
    problems.push("结构化输出没有评分字段名。预期结果不会发给智能体，但评分需要知道比哪些字段。");
  }
  return problems;
}

export function contractNotes(contract: AgentContract, samples: ContractSample[]): string[] {
  if (contract.output === "text" && samples.length > 0 && samples.every((item) => item.evaluationFields.length === 0)) {
    return ["这份数据没有列出评分字段名。最终回复缺少标准答案时会显示未采集，不会记成 0 分。"];
  }
  return [];
}

export function sentInputSummary(samples: ContractSample[]): string[] {
  const lines = new Set<string>();
  if (samples.some((item) => item.hasQuery)) {
    lines.add("问题文本");
  }
  if (samples.some((item) => item.hasMessages)) {
    lines.add("多轮消息");
  }
  for (const name of samples.flatMap((item) => item.fieldNames)) {
    lines.add(name);
  }
  if (samples.some((item) => item.hasAttachment)) {
    lines.add("附件");
  }
  return [...lines];
}

export function scoreFieldSummary(samples: ContractSample[]): string[] {
  return [...new Set(samples.flatMap((item) => item.evaluationFields))];
}
