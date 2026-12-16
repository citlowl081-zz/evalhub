import { describeMetric, type MetricKind } from "../evaluators/catalog";

export type ReportLane = "AGENT" | "RAG" | "LLM";

export const REPORT_LANES: { key: ReportLane; label: string; detail: string }[] = [
  { key: "AGENT", label: "Agent", detail: "工具、步骤、终态，以及提示词分数。" },
  { key: "RAG", label: "RAG", detail: "检索质量，以及根据检索内容生成的回答。" },
  { key: "LLM", label: "通用 LLM", detail: "只看最终回答。" },
];

const SECTION_KINDS: Record<ReportLane, { title: string; kinds: MetricKind[] }[]> = {
  AGENT: [
    { title: "工具与过程", kinds: ["工具", "过程", "终态", "规则"] },
    { title: "提示词评分", kinds: ["评分"] },
  ],
  RAG: [
    { title: "检索", kinds: ["检索"] },
    { title: "回答", kinds: ["回答", "评分"] },
  ],
  LLM: [{ title: "回答质量", kinds: ["回答", "结构", "评分"] }],
};

export type ReportMetric = {
  key: string;
  caseKey?: string;
  value: number | null;
  status?: string;
  reason?: string;
};

export type ReportSection = {
  title: string;
  rows: ReportMetric[];
};

export function reportSections(lane: ReportLane, metrics: ReportMetric[]): ReportSection[] {
  const planned = SECTION_KINDS[lane];
  const sections = planned.map((section) => ({
    title: section.title,
    rows: metrics.filter((item) => section.kinds.includes(describeMetric(item.key).kind)),
  }));
  const placed = new Set(sections.flatMap((section) => section.rows.map(rowId)));
  const rest = metrics.filter((item) => !placed.has(rowId(item)));
  if (rest.length > 0) {
    sections.push({ title: "其他指标", rows: rest });
  }
  return sections.filter((section) => section.rows.length > 0);
}

function rowId(item: ReportMetric): string {
  return `${item.key}:${item.caseKey ?? ""}`;
}
