import { asRecord, text } from "../lib/display";

export type ObservationRow = {
  id: string;
  parentId: string;
  type: string;
  level: string;
  name: string;
  status: string;
  depth: number;
  durationMs: number | null;
  offsetMs: number | null;
  left: number;
  width: number;
  input: unknown;
  output: unknown;
  metadata: unknown;
};

export const OBSERVATION_LABEL: Record<string, string> = {
  AGENT: "Agent",
  CHAIN: "阶段",
  TOOL: "工具",
  GENERATION: "模型",
  EVENT: "事件",
  SPAN: "请求",
  RETRIEVER: "检索",
  EVALUATOR: "评估",
  EMBEDDING: "向量",
  GUARDRAIL: "护栏",
  LLM: "模型",
  DB: "数据库",
  HTTP: "HTTP",
  BASE: "步骤",
};

export const LEVEL_LABEL: Record<string, string> = {
  DEBUG: "调试",
  WARNING: "警告",
  ERROR: "错误",
};

const KIND: Record<string, string> = {
  LLM: "llm",
  GENERATION: "llm",
  TOOL: "tool",
  RETRIEVER: "retriever",
  AGENT: "agent",
  CHAIN: "chain",
  EVENT: "event",
};

export function observationKind(type: string): string {
  return KIND[type] ?? "other";
}

export function formatDuration(ms: number | null): string {
  if (ms === null || Number.isNaN(ms)) {
    return "未采集";
  }
  if (ms < 1000) {
    return `${Math.round(ms)} ms`;
  }
  const seconds = ms / 1000;
  return `${seconds >= 10 ? seconds.toFixed(0) : seconds.toFixed(1)} s`;
}

export function layoutObservations(value: unknown): ObservationRow[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const parsed = value.map((item, index) => {
    const row = asRecord(item) ?? {};
    const started = Date.parse(text(row.startedAt));
    return {
      id: text(row.id) || `observation-${index}`,
      parentId: text(row.parentId),
      type: text(row.observationType) || text(row.type) || "BASE",
      level: text(row.level) || (text(row.status) === "ERROR" ? "ERROR" : "DEFAULT"),
      name: text(row.name) || "未命名观测",
      status: text(row.status) || "OK",
      durationMs: typeof row.durationMs === "number" ? row.durationMs : null,
      start: Number.isFinite(started) ? started : null,
      input: row.input ?? null,
      output: row.output ?? null,
      metadata: row.metadata ?? null,
    };
  });
  const ids = new Set(parsed.map((row) => row.id));
  const depthOf = new Map<string, number>();

  function depth(id: string, guard: Set<string>): number {
    const cached = depthOf.get(id);
    if (cached !== undefined) {
      return cached;
    }
    const row = parsed.find((item) => item.id === id);
    if (!row?.parentId || !ids.has(row.parentId) || guard.has(id)) {
      depthOf.set(id, 0);
      return 0;
    }
    guard.add(id);
    const next = depth(row.parentId, guard) + 1;
    depthOf.set(id, next);
    return next;
  }

  for (const row of parsed) {
    depth(row.id, new Set());
  }
  const starts = parsed.flatMap((row) => (row.start === null ? [] : [row.start]));
  const origin = starts.length > 0 ? Math.min(...starts) : null;

  return placeBars(treeOrder(parsed, ids)).map((row) => ({
    offsetMs: origin === null || row.start === null ? null : row.start - origin,
    id: row.id,
    parentId: row.parentId,
    type: row.type,
    level: row.level,
    name: row.name,
    status: row.status,
    depth: depthOf.get(row.id) ?? 0,
    durationMs: row.durationMs,
    left: row.left,
    width: row.width,
    input: row.input,
    output: row.output,
    metadata: row.metadata,
  }));
}

function treeOrder<T extends { id: string; parentId: string; start: number | null }>(
  rows: T[],
  ids: Set<string>,
): T[] {
  const children = new Map<string, T[]>();
  for (const row of rows) {
    const key = row.parentId && ids.has(row.parentId) && row.parentId !== row.id ? row.parentId : "";
    children.set(key, [...(children.get(key) ?? []), row]);
  }
  const ordered: T[] = [];
  const seen = new Set<string>();
  const visit = (key: string) => {
    const siblings = [...(children.get(key) ?? [])].sort(
      (a, b) => (a.start ?? Number.MAX_SAFE_INTEGER) - (b.start ?? Number.MAX_SAFE_INTEGER),
    );
    for (const row of siblings) {
      if (seen.has(row.id)) {
        continue;
      }
      seen.add(row.id);
      ordered.push(row);
      visit(row.id);
    }
  };
  visit("");
  return [...ordered, ...rows.filter((row) => !seen.has(row.id))];
}

function placeBars<T extends { start: number | null; durationMs: number | null }>(
  rows: T[],
): (T & { left: number; width: number })[] {
  if (rows.length === 0) {
    return [];
  }
  const known = rows.filter((row) => row.start !== null);
  const min = known.length > 0 ? Math.min(...known.map((row) => row.start ?? 0)) : 0;
  const max = Math.max(
    ...rows.map((row, index) => (row.start ?? index) + (row.durationMs ?? 1)),
    min + 1,
  );
  const span = max - min;
  return rows.map((row, index) => {
    const start = row.start ?? index;
    const duration = row.durationMs ?? 1;
    return {
      ...row,
      left: ((start - min) / span) * 100,
      width: Math.max(4, (duration / span) * 100),
    };
  });
}
