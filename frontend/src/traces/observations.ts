import { asRecord, text } from "../lib/display";

export type ObservationRow = {
  id: string;
  parentId: string;
  type: string;
  name: string;
  status: string;
  depth: number;
  durationMs: number | null;
  left: number;
  width: number;
  input: unknown;
  output: unknown;
  metadata: unknown;
};

export const OBSERVATION_LABEL: Record<string, string> = {
  LLM: "模型",
  TOOL: "工具",
  RETRIEVER: "检索",
  AGENT: "Agent",
  DB: "数据库",
  HTTP: "HTTP",
  BASE: "步骤",
};

export function observationKind(type: string): string {
  if (type === "LLM") {
    return "llm";
  }
  if (type === "TOOL") {
    return "tool";
  }
  if (type === "RETRIEVER") {
    return "retriever";
  }
  if (type === "AGENT") {
    return "agent";
  }
  return "other";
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
      type: text(row.type) || "BASE",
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

  return placeBars(parsed).map((row) => ({
    id: row.id,
    parentId: row.parentId,
    type: row.type,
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
