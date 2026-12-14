import type { JsonRecord } from "../api/client";
import { asRecord, text } from "../lib/display";

export type TraceRow = {
  id: string;
  name: string;
  kind: "llm" | "tool" | "agent" | "other";
  depth: number;
  start: number | null;
  duration: number | null;
  input: unknown;
  output: unknown;
  evidence: unknown;
  status: string;
};

export function rowsFromTrace(trace: JsonRecord | null): TraceRow[] {
  const timeline = asRecord(trace?.trace)?.timeline;
  const items = Array.isArray(timeline) ? timeline : [];
  const toolCalls = (Array.isArray(trace?.toolCalls) ? trace.toolCalls : [])
    .map(asRecord)
    .filter((item): item is JsonRecord => item !== null);
  const parsed = items.map((item, index) => {
    const row = asRecord(item) ?? {};
    const attributes = asRecord(row.attributes);
    const tool = matchTool(row, attributes, toolCalls);
    return {
      id: text(row.spanId) || `span-${index}`,
      parentId: text(row.parentSpanId),
      name: text(row.name) || text(row.spanType) || "未命名节点",
      kind: kindOf(text(row.spanType)),
      start: startedAt(row.startedAt),
      duration: typeof row.durationMs === "number" ? row.durationMs : null,
      input: tool?.arguments ?? attributes?.input ?? null,
      output: tool?.result ?? attributes?.output ?? null,
      evidence: attributes,
      status: text(row.status) || "OK",
    };
  });
  const depthOf = new Map<string, number>();
  for (const row of parsed) {
    depthOf.set(row.id, row.parentId && depthOf.has(row.parentId) ? (depthOf.get(row.parentId) ?? 0) + 1 : 0);
  }
  return parsed.map((row) => ({
    id: row.id,
    name: row.name,
    kind: row.kind,
    depth: depthOf.get(row.id) ?? 0,
    start: row.start,
    duration: row.duration,
    input: row.input,
    output: row.output,
    evidence: row.evidence,
    status: row.status,
  }));
}

export function diffLines(diff: JsonRecord | null): { path: string; change: "add" | "remove" | "change"; detail?: string }[] {
  if (!diff) {
    return [];
  }
  return Object.entries(diff).map(([path, value]) => {
    const change = asRecord(value);
    const before = change?.before;
    const after = change?.after;
    if (before === "<missing>") {
      return { path, change: "add" as const, detail: text(after) };
    }
    if (after === "<missing>") {
      return { path, change: "remove" as const, detail: text(before) };
    }
    return { path, change: "change" as const, detail: `${text(before) || "空"} → ${text(after) || "空"}` };
  });
}

export function spanWindow(rows: TraceRow[]): number | null {
  const known = rows.filter((row) => row.start !== null && row.duration !== null);
  if (known.length === 0) {
    return null;
  }
  const min = Math.min(...known.map((row) => row.start ?? 0));
  const max = Math.max(...known.map((row) => (row.start ?? 0) + (row.duration ?? 0)));
  return Math.max(0, max - min);
}

function matchTool(row: JsonRecord, attributes: JsonRecord | null, toolCalls: JsonRecord[]): JsonRecord | undefined {
  const toolCallId = text(attributes?.toolCallId);
  if (toolCallId) {
    return toolCalls.find((call) => text(call.toolCallId) === toolCallId);
  }
  const name = text(row.name);
  return toolCalls.find((call) => text(call.toolName) === name || text(call.name) === name);
}

function startedAt(value: unknown): number | null {
  const parsed = Date.parse(text(value));
  return Number.isFinite(parsed) ? parsed : null;
}

function kindOf(spanType: string): TraceRow["kind"] {
  if (spanType === "LLM") {
    return "llm";
  }
  if (spanType === "TOOL") {
    return "tool";
  }
  if (spanType === "AGENT") {
    return "agent";
  }
  return "other";
}
