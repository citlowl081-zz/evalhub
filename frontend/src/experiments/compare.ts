import type { JsonRecord } from "../api/client";
import { describeMetric } from "../evaluators/catalog";
import { asRecord, text } from "../lib/display";
import { formatOverall, isFullScore, JUDGE_KEY, type Cell, type Matrix, type MetricSummary } from "../reports/matrix";

export const FACTOR_LABEL: Record<string, string> = {
  dataset_version_id: "数据集版本",
  benchmark_version_id: "Benchmark 版本",
  target_version_id: "被测系统版本",
  evaluator_set_hash: "指标组",
  judge_set_hash: "评分模型配置",
  rag_mode: "RAG 模式",
  execution_conditions_hash: "执行条件（并发、超时、重试）",
};

export const FACTOR_STATUS: Record<string, { label: string; tone: "same" | "allowed" | "bad" }> = {
  SAME: { label: "相同", tone: "same" },
  ALLOWED_CHANGE: { label: "允许的变量", tone: "allowed" },
  UNDECLARED_CHANGE: { label: "未声明的变化", tone: "bad" },
  MISSING: { label: "一边缺失", tone: "bad" },
};

export type FactorRow = {
  factor: string;
  label: string;
  left: string;
  right: string;
  status: string;
  allowed: boolean;
};

export function factorRows(body: JsonRecord | undefined): FactorRow[] {
  const rows = Array.isArray(body?.factors) ? body.factors : [];
  return rows.map((item) => {
    const row = asRecord(item) ?? {};
    const factor = text(row.factor);
    return {
      factor,
      label: FACTOR_LABEL[factor] ?? factor,
      left: shortValue(row.left),
      right: shortValue(row.right),
      status: text(row.status),
      allowed: row.allowed === true,
    };
  });
}

function shortValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  const raw = text(value);
  return /^[0-9a-f-]{20,}$/i.test(raw) ? raw.slice(0, 8) : raw;
}

export function metricListDiff(left: string[], right: string[], shown: (name: string) => boolean) {
  const leftSet = new Set(left.filter(shown));
  const rightSet = new Set(right.filter(shown));
  const title = (name: string) => describeMetric(name).title;
  return {
    onlyLeft: [...leftSet].filter((name) => !rightSet.has(name)).map(title),
    onlyRight: [...rightSet].filter((name) => !leftSet.has(name)).map(title),
    leftCount: leftSet.size,
    rightCount: rightSet.size,
  };
}

export type MetricDelta = {
  key: string;
  title: string;
  kind: MetricSummary["kind"];
  leftText: string;
  rightText: string;
  delta: number | null;
  count: boolean;
};

export function metricDeltas(left: MetricSummary[], right: MetricSummary[]) {
  const rightByKey = new Map(right.map((item) => [item.key, item]));
  const leftKeys = new Set(left.map((item) => item.key));
  const shared: MetricDelta[] = left.flatMap((item) => {
    const other = rightByKey.get(item.key);
    if (!other) return [];
    const count = item.basis === "count" || other.basis === "count";
    const leftValue = count ? item.countMean : item.overall;
    const rightValue = count ? other.countMean : other.overall;
    return [
      {
        key: item.key,
        title: item.title,
        kind: item.kind,
        leftText: `${formatOverall(item)}${item.basisNote && !count ? ` · ${item.basisNote}` : ""}`,
        rightText: `${formatOverall(other)}${other.basisNote && !count ? ` · ${other.basisNote}` : ""}`,
        delta: leftValue !== null && rightValue !== null ? rightValue - leftValue : null,
        count,
      },
    ];
  });
  return {
    shared,
    onlyLeft: left.filter((item) => !rightByKey.has(item.key)).map((item) => item.title),
    onlyRight: right.filter((item) => !leftKeys.has(item.key)).map((item) => item.title),
  };
}

export type CaseVerdict = "better" | "same" | "worse";

export type CaseDelta = {
  caseKey: string;
  leftJudge: number | null;
  rightJudge: number | null;
  delta: number | null;
  better: string[];
  worse: string[];
  verdict: CaseVerdict;
  left: Map<string, Cell>;
  right: Map<string, Cell>;
};

const TOLERANCE = 0.005;

export function caseDeltas(left: Matrix, right: Matrix): { cases: CaseDelta[]; onlyLeft: string[]; onlyRight: string[] } {
  const titles = new Map([...left.columns, ...right.columns].map((column) => [column.key, column.title]));
  const cellsOf = (matrix: Matrix, caseKey: string) =>
    new Map(matrix.cells.filter((cell) => cell.caseKey === caseKey).map((cell) => [cell.metricKey, cell] as const));
  const rightCases = new Set(right.cases);
  const shared = left.cases.filter((caseKey) => rightCases.has(caseKey));
  const cases = shared.map((caseKey) => {
    const leftCells = cellsOf(left, caseKey);
    const rightCells = cellsOf(right, caseKey);
    const better: string[] = [];
    const worse: string[] = [];
    for (const [key, before] of leftCells) {
      const after = rightCells.get(key);
      if (key === JUDGE_KEY || !after) continue;
      const change = cellChange(before, after);
      if (change > 0) better.push(titles.get(key) ?? key);
      if (change < 0) worse.push(titles.get(key) ?? key);
    }
    const leftJudge = leftCells.get(JUDGE_KEY)?.score ?? null;
    const rightJudge = rightCells.get(JUDGE_KEY)?.score ?? null;
    const delta = leftJudge !== null && rightJudge !== null ? rightJudge - leftJudge : null;
    let verdict: CaseVerdict = "same";
    if (delta !== null && Math.abs(delta) > TOLERANCE) verdict = delta > 0 ? "better" : "worse";
    else if (worse.length > better.length) verdict = "worse";
    else if (better.length > worse.length) verdict = "better";
    return { caseKey, leftJudge, rightJudge, delta, better, worse, verdict, left: leftCells, right: rightCells };
  });
  const rank: Record<CaseVerdict, number> = { worse: 0, same: 1, better: 2 };
  cases.sort(
    (a, b) =>
      rank[a.verdict] - rank[b.verdict] ||
      (a.delta ?? 0) - (b.delta ?? 0) ||
      b.worse.length - a.worse.length ||
      a.caseKey.localeCompare(b.caseKey),
  );
  return {
    cases,
    onlyLeft: left.cases.filter((caseKey) => !rightCases.has(caseKey)),
    onlyRight: right.cases.filter((caseKey) => !left.cases.includes(caseKey)),
  };
}

function cellChange(before: Cell, after: Cell): number {
  if (before.status === "PASSED" && after.status === "FAILED") return -1;
  if (before.status === "FAILED" && after.status === "PASSED") return 1;
  if (before.score === null || after.score === null) return 0;
  if (isFullScore(before) && isFullScore(after)) return 0;
  const change = after.score - before.score;
  return Math.abs(change) > TOLERANCE ? Math.sign(change) : 0;
}

export function verdictCounts(cases: CaseDelta[]): Record<CaseVerdict, number> {
  return {
    better: cases.filter((item) => item.verdict === "better").length,
    same: cases.filter((item) => item.verdict === "same").length,
    worse: cases.filter((item) => item.verdict === "worse").length,
  };
}
