import type { JsonRecord } from "../api/client";
import { asRecord, numberOrNull, text } from "../lib/display";

export type StageRun = {
  key: string;
  label: string;
  durationMs: number | null;
  status: string;
  repeated: number;
};

export type CaseTrace = {
  trialId: string;
  caseKey: string;
  trialIndex: number;
  trialStatus: string;
  executionResultId: string;
  traceId: string;
  durationMs: number | null;
  toolCalls: number | null;
  failedSteps: number | null;
  tokens: number | null;
  stages: StageRun[];
  judge: number | null;
};

export type StageInfo = { key: string; label: string };

export type StageStat = StageInfo & {
  reached: number;
  failed: number;
  repeated: number;
  p50: number | null;
  p90: number | null;
};

export type CaseFilter = "all" | "failed" | "slow";

export type TraceOverview = {
  cases: number;
  executed: number;
  completedAll: number;
  p50: number | null;
  p90: number | null;
  toolCallsPerCase: number | null;
  failedSteps: number | null;
  tokens: number | null;
};

const FAILED_TRIALS = new Set(["TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT", "CANCELLED"]);

export function readAnalysis(
  body: JsonRecord | undefined,
  judges: JsonRecord[] = [],
): { stages: StageInfo[]; cases: CaseTrace[] } {
  const judgeByCase = new Map<string, number>();
  for (const row of judges) {
    const score = numberOrNull(row.score);
    if (score !== null && row.executionResultId && row.batchId) judgeByCase.set(text(row.caseKey), score);
  }
  const stages = (Array.isArray(body?.stages) ? body.stages : []).map((item) => {
    const row = asRecord(item);
    return { key: text(row?.key), label: text(row?.label) || text(row?.key) };
  });
  const cases = (Array.isArray(body?.cases) ? body.cases : []).map((item) => {
    const row = asRecord(item) ?? {};
    return {
      trialId: text(row.trialId),
      caseKey: text(row.caseKey),
      trialIndex: numberOrNull(row.trialIndex) ?? 0,
      trialStatus: text(row.trialStatus),
      executionResultId: text(row.executionResultId),
      traceId: text(row.traceId),
      durationMs: numberOrNull(row.durationMs),
      toolCalls: numberOrNull(row.toolCalls),
      failedSteps: numberOrNull(row.failedSteps),
      tokens: numberOrNull(row.tokens),
      stages: (Array.isArray(row.stages) ? row.stages : []).map((value) => {
        const stage = asRecord(value);
        return {
          key: text(stage?.key),
          label: text(stage?.label),
          durationMs: numberOrNull(stage?.durationMs),
          status: text(stage?.status),
          repeated: numberOrNull(stage?.repeated) ?? 0,
        };
      }),
      judge: judgeByCase.get(text(row.caseKey)) ?? null,
    };
  });
  return { stages, cases };
}

export function percentile(values: number[], p: number): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1));
  return sorted[index];
}

export function caseFailed(item: CaseTrace): boolean {
  return (
    FAILED_TRIALS.has(item.trialStatus) ||
    (item.failedSteps ?? 0) > 0 ||
    item.stages.some((stage) => stage.status === "ERROR")
  );
}

export function slowLine(cases: CaseTrace[]): number | null {
  const durations = cases.map((item) => item.durationMs).filter((value): value is number => value !== null);
  return durations.length >= 2 ? percentile(durations, 0.9) : null;
}

export function overview(cases: CaseTrace[], stages: StageInfo[]): TraceOverview {
  const executed = cases.filter((item) => item.executionResultId);
  const durations = executed.map((item) => item.durationMs).filter((value): value is number => value !== null);
  const tools = executed.map((item) => item.toolCalls).filter((value): value is number => value !== null);
  const failed = executed.map((item) => item.failedSteps).filter((value): value is number => value !== null);
  const tokens = executed.map((item) => item.tokens).filter((value): value is number => value !== null);
  const keys = stages.map((stage) => stage.key);
  return {
    cases: cases.length,
    executed: executed.length,
    completedAll: executed.filter(
      (item) => keys.length > 0 && keys.every((key) => item.stages.some((stage) => stage.key === key && stage.status !== "ERROR")),
    ).length,
    p50: percentile(durations, 0.5),
    p90: percentile(durations, 0.9),
    toolCallsPerCase: tools.length ? tools.reduce((sum, value) => sum + value, 0) / tools.length : null,
    failedSteps: failed.length ? failed.reduce((sum, value) => sum + value, 0) : null,
    tokens: tokens.length ? tokens.reduce((sum, value) => sum + value, 0) : null,
  };
}

export function stageStats(cases: CaseTrace[], stages: StageInfo[]): StageStat[] {
  return stages.map((stage) => {
    const runs = cases.flatMap((item) => item.stages.filter((run) => run.key === stage.key));
    const durations = runs.map((run) => run.durationMs).filter((value): value is number => value !== null);
    return {
      ...stage,
      reached: runs.length,
      failed: runs.filter((run) => run.status === "ERROR").length,
      repeated: runs.reduce((sum, run) => sum + run.repeated, 0),
      p50: percentile(durations, 0.5),
      p90: percentile(durations, 0.9),
    };
  });
}

export function stageProblem(item: CaseTrace, stat: StageStat): boolean {
  const run = item.stages.find((value) => value.key === stat.key);
  if (!run) return Boolean(item.executionResultId);
  if (run.status === "ERROR" || run.repeated > 0) return true;
  return run.durationMs !== null && stat.p90 !== null && stat.p50 !== null && stat.p90 > stat.p50 && run.durationMs >= stat.p90;
}

export function slowestStage(item: CaseTrace): StageRun | null {
  return item.stages.reduce<StageRun | null>(
    (best, stage) => (stage.durationMs !== null && (best?.durationMs ?? -1) < stage.durationMs ? stage : best),
    null,
  );
}

export function visibleCases(
  cases: CaseTrace[],
  filter: CaseFilter,
  stage: StageStat | null,
): CaseTrace[] {
  const slow = slowLine(cases);
  const kept = cases.filter((item) => {
    if (filter === "failed" && !caseFailed(item)) return false;
    if (filter === "slow" && (slow === null || item.durationMs === null || item.durationMs < slow)) return false;
    if (stage && !stageProblem(item, stage)) return false;
    return true;
  });
  const weight = (item: CaseTrace) =>
    (caseFailed(item) ? 4 : 0) + (item.executionResultId ? 0 : 8) + item.stages.reduce((sum, run) => sum + run.repeated, 0);
  return kept.sort(
    (left, right) =>
      weight(right) - weight(left) ||
      (right.durationMs ?? -1) - (left.durationMs ?? -1) ||
      left.caseKey.localeCompare(right.caseKey),
  );
}

export function formatMs(value: number | null): string {
  if (value === null) return "未采集";
  if (value < 1000) return `${Math.round(value)} ms`;
  if (value < 60000) return `${(value / 1000).toFixed(value < 10000 ? 1 : 0)} s`;
  const minutes = Math.floor(value / 60000);
  return `${minutes} 分 ${Math.round((value % 60000) / 1000)} 秒`;
}
