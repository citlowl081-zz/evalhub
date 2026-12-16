import type { JsonRecord } from "../api/client";
import { numberOrNull, text } from "../lib/display";

export type ScorePoint = {
  id: string;
  code: string;
  name: string;
  score: number;
};

export type CountBar = {
  key: string;
  label: string;
  count: number;
  color?: string;
};

export type OverviewPulse = {
  total: number;
  completed: number;
  attention: number;
  latestScore: number | null;
};

const ATTENTION = ["COMPLETED_WITH_ERRORS", "INCOMPLETE", "FAILED"];

export function recentScores(rows: JsonRecord[], limit = 12): ScorePoint[] {
  const points: ScorePoint[] = [];
  for (const row of rows) {
    const score = numberOrNull(row.averageScore);
    if (score === null) {
      continue;
    }
    points.push({
      id: text(row.id),
      code: text(row.pipelineCode) || text(row.name) || "未命名",
      name: text(row.name) || "未命名",
      score,
    });
    if (points.length === limit) {
      break;
    }
  }
  return points.reverse();
}

export function countBars(
  counts: Record<string, number> | undefined,
  labels: Record<string, string>,
  skip: string[] = [],
  colors: Record<string, string> = {},
): CountBar[] {
  if (!counts) {
    return [];
  }
  return Object.entries(counts)
    .filter(([key, count]) => !skip.includes(key) && count > 0)
    .map(([key, count]) => ({ key, label: labels[key] ?? key, count, color: colors[key] }));
}

export function overviewPulse(
  statusCounts: Record<string, number> | undefined,
  rows: JsonRecord[],
): OverviewPulse {
  const counts = statusCounts ?? {};
  return {
    total: Object.values(counts).reduce((sum, value) => sum + value, 0),
    completed: counts.COMPLETED ?? 0,
    attention: ATTENTION.reduce((sum, key) => sum + (counts[key] ?? 0), 0),
    latestScore: recentScores(rows, 1)[0]?.score ?? null,
  };
}
