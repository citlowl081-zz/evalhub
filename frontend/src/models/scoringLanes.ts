import type { ProjectPlatform } from "../projects/platform";

export type ScoringLane = "RAG" | "LLM" | "AGENT";

export const SCORING_LANES: { value: ScoringLane; label: string; summary: string }[] = [
  { value: "RAG", label: "RAG 打分模型", summary: "给检索增强回答打分。" },
  { value: "LLM", label: "LLM 打分模型", summary: "给通用模型的回答打分。" },
  { value: "AGENT", label: "Agent 打分模型", summary: "给智能体的过程和结果打分。" },
];

export function lanesForPlatform(platform: ProjectPlatform | null): typeof SCORING_LANES {
  if (platform == null) {
    return SCORING_LANES;
  }
  return SCORING_LANES.filter((item) => item.value === platform);
}

export function laneOf(value: unknown): ScoringLane | null {
  const text = String(value ?? "");
  if (text === "RAG" || text === "LLM" || text === "AGENT") {
    return text;
  }
  return null;
}

export function latestProviderVersions<T extends { providerId?: unknown; version?: unknown }>(rows: T[]): T[] {
  const best = new Map<string, T>();
  for (const row of rows) {
    const id = String(row.providerId ?? "");
    if (!id) {
      continue;
    }
    const current = best.get(id);
    if (!current || Number(row.version ?? 0) >= Number(current.version ?? 0)) {
      best.set(id, row);
    }
  }
  return [...best.values()];
}

export function secretEnvLabel(secretRef: unknown): string {
  const value = String(secretRef ?? "");
  if (value.startsWith("env://")) {
    return value.slice("env://".length);
  }
  return value || "未记录";
}
