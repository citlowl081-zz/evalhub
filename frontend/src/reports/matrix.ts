import { describeMetric, shownInAgentChoice, type MetricKind } from "../evaluators/catalog";
import type { ReportLane } from "./sections";

export type Ratio = { numerator: number; denominator: number };

export type MetricInput = {
  caseKey: string;
  metricKey: string;
  status: string;
  value: number | null;
  reason: string;
  ratio?: Ratio | null;
  rawValue?: number | null;
};

export type JudgeInput = {
  caseKey: string;
  score: number | null;
  status: string;
  reason: string;
};

export type Cell = {
  caseKey: string;
  metricKey: string;
  status: string;
  score: number | null;
  raw: number | null;
  ratio: Ratio | null;
  reason: string;
};

export type Column = { key: string; title: string; kind: MetricKind };

export type Matrix = { cases: string[]; columns: Column[]; cells: Cell[] };

export type Basis = "pooled" | "passRate" | "mean" | "count";

export type MetricSummary = Column & {
  basis: Basis;
  overall: number | null;
  countMean: number | null;
  basisNote: string;
  valid: number;
  total: number;
  passed: number;
  failed: number;
  missing: number;
  notApplicable: number;
  errors: number;
  pending: number;
  reasons: string[];
};

export const JUDGE_KEY = "rubric_judge";

const KIND_ORDER: Record<ReportLane, MetricKind[]> = {
  AGENT: ["工具", "过程", "终态", "规则", "评分", "结构"],
  RAG: ["检索", "回答", "评分", "结构"],
  LLM: ["回答", "结构", "评分"],
};

const DISPLAY_KINDS: MetricKind[] = ["工具", "过程", "终态", "规则", "检索", "回答", "结构", "评分", "未分类"];

export function groupByKind<T>(items: readonly T[], kindOf: (item: T) => MetricKind): { kind: MetricKind; items: T[] }[] {
  const buckets = new Map<MetricKind, T[]>();
  for (const item of items) {
    const kind = kindOf(item);
    const bucket = buckets.get(kind);
    if (bucket) {
      bucket.push(item);
    } else {
      buckets.set(kind, [item]);
    }
  }
  const known = DISPLAY_KINDS.filter((kind) => buckets.has(kind));
  const extra = [...buckets.keys()].filter((kind) => !DISPLAY_KINDS.includes(kind));
  return [...known, ...extra].map((kind) => ({ kind, items: buckets.get(kind) ?? [] }));
}

const KEY_PRIORITY: Record<ReportLane, string[]> = {
  AGENT: [
    JUDGE_KEY,
    "tool_execution_success_rate",
    "task_completion",
    "invalid_tool_call_rate",
    "redundant_tool_call_count",
    "recovery_success_rate",
  ],
  RAG: [JUDGE_KEY, "recall_at_k", "ragas_faithfulness", "ragas_answer_correctness", "citation_accuracy"],
  LLM: [JUDGE_KEY, "exact_match", "json_schema", "ragas_answer_relevancy"],
};

const PASS_KEYS = new Set([
  "task_completion",
  "environment_state",
  "critical_rule_compliance",
  "forbidden_action",
  "exact_match",
  "json_schema",
]);

const COUNT_UNITS: Record<string, string> = { step_count: "步" };

const RATIO_UNITS: Record<string, string> = {
  tool_execution_success_rate: "次调用",
  invalid_tool_call_rate: "次调用",
  redundant_tool_call_count: "次调用",
  recovery_success_rate: "个失败工具",
  step_efficiency: "步",
};

const REASONS: [RegExp, string][] = [
  [/expected context is missing/i, "用例没有提供预期上下文"],
  [/^no expected answer/i, "用例没有标准答案"],
  [/failed JSON Schema validation/i, "输出不是合法 JSON"],
];

export function reasonText(reason: string): string {
  const body = reason.trim();
  return REASONS.find(([pattern]) => pattern.test(body))?.[1] ?? body;
}

export function buildMatrix(lane: ReportLane, metrics: MetricInput[], judges: JudgeInput[]): Matrix {
  const visible = metrics.filter((row) => lane !== "AGENT" || shownInAgentChoice(row.metricKey));
  const cells: Cell[] = [
    ...visible.map((row) => cell(row.caseKey, row.metricKey, row.status, row.value, row.reason, row)),
    ...judges.map((row) => cell(row.caseKey, JUDGE_KEY, row.status, row.score, row.reason)),
  ];
  const cases = [...new Set(cells.map((item) => item.caseKey || "本次"))];
  const order = KIND_ORDER[lane];
  const rank = (kind: MetricKind) => {
    const index = order.indexOf(kind);
    return index === -1 ? order.length : index;
  };
  const keys = [...new Set(cells.map((item) => item.metricKey))];
  const columns = keys
    .map((key, index) => ({ key, index, ...describeMetric(key) }))
    .sort((left, right) => rank(left.kind) - rank(right.kind) || left.index - right.index)
    .map(({ key, title, kind }) => ({ key, title: key === JUDGE_KEY ? "提示词评分" : title, kind }));
  return { cases, columns, cells };
}

export function summarize(matrix: Matrix): MetricSummary[] {
  return matrix.columns.map((column) => {
    const own = matrix.cells.filter((item) => item.metricKey === column.key);
    const scores = own.map((item) => item.score).filter((value): value is number => value !== null);
    const raws = own.map((item) => item.raw).filter((value): value is number => value !== null);
    const ratios = own.map((item) => item.ratio).filter((value): value is Ratio => value !== null);
    const count = (statuses: string[]) => own.filter((item) => statuses.includes(item.status)).length;
    const missing = count(["DATA_MISSING"]);
    const notApplicable = count(["NOT_APPLICABLE"]);
    const errors = count(["JUDGE_ERROR", "EVALUATOR_ERROR"]);
    const passed = count(["PASSED"]);
    const failed = count(["FAILED"]);
    return {
      ...column,
      ...overallOf(column.key, scores, raws, ratios, passed, failed),
      valid: scores.length,
      total: own.length,
      passed,
      failed,
      missing,
      notApplicable,
      errors,
      pending: own.length - passed - failed - missing - notApplicable - errors,
      reasons: [...new Set(own.map((item) => reasonText(item.reason)).filter(Boolean))],
    };
  });
}

export type CaseSort = "issues" | "judge" | "name";

export type CaseRow = {
  caseKey: string;
  judge: number | null;
  issues: string[];
  cells: Map<string, Cell>;
};

const ISSUE_STATUSES = new Set(["FAILED", "DATA_MISSING", "JUDGE_ERROR", "EVALUATOR_ERROR"]);

export function gridColumns(summary: MetricSummary[]): MetricSummary[] {
  const shown = summary.filter((item) => item.basis !== "count" && item.total > 0);
  const judge = shown.filter((item) => item.key === JUDGE_KEY);
  return [...judge, ...groupByKind(shown.filter((item) => item.key !== JUDGE_KEY), (item) => item.kind).flatMap((group) => group.items)];
}

export function isFullScore(cell: Cell): boolean {
  return cell.score !== null && cell.score >= 0.9995;
}

export function caseRows(matrix: Matrix, columns: MetricSummary[], sort: CaseSort): CaseRow[] {
  const rows = matrix.cases.map((caseKey) => {
    const cells = new Map(
      matrix.cells.filter((item) => item.caseKey === caseKey).map((item) => [item.metricKey, item] as const),
    );
    const issues = columns
      .filter((column) => column.key !== JUDGE_KEY)
      .filter((column) => {
        const hit = cells.get(column.key);
        if (!hit) return false;
        return ISSUE_STATUSES.has(hit.status) || (hit.score !== null && !isFullScore(hit));
      })
      .map((column) => column.title);
    return { caseKey, judge: cells.get(JUDGE_KEY)?.score ?? null, issues, cells };
  });
  const judgeOf = (row: CaseRow) => row.judge ?? Number.POSITIVE_INFINITY;
  return rows.sort((left, right) => {
    if (sort === "name") return left.caseKey.localeCompare(right.caseKey);
    if (sort === "judge") return judgeOf(left) - judgeOf(right) || left.caseKey.localeCompare(right.caseKey);
    return right.issues.length - left.issues.length || judgeOf(left) - judgeOf(right) || left.caseKey.localeCompare(right.caseKey);
  });
}

export function formatOverall(item: MetricSummary): string {
  if (item.basis === "count") {
    return item.countMean === null ? "—" : item.countMean.toFixed(1);
  }
  if (item.overall === null) {
    return "—";
  }
  if (item.basis === "mean") {
    return item.overall.toFixed(3);
  }
  const percent = item.overall * 100;
  return `${Number.isInteger(Number(percent.toFixed(6))) ? percent.toFixed(0) : percent.toFixed(1)}%`;
}

export function conclusionText(caseCount: number, summary: MetricSummary[]): string {
  const clauses = summary.flatMap((item) => {
    if (item.basis === "count") {
      return item.countMean === null ? [] : [`${item.title}${item.basisNote}`];
    }
    if (item.overall !== null) {
      return [`${item.title} ${formatOverall(item)}（${item.basisNote}）`];
    }
    if (item.total > 0 && item.notApplicable === item.total) {
      return [`${item.title}不适用`];
    }
    return [];
  });
  if (clauses.length === 0) {
    return `本次 ${caseCount} 个用例，没有算出指标。`;
  }
  return [`本次 ${caseCount} 个用例`, ...clauses].join("。") + "。";
}

export function keyMetrics(lane: ReportLane, summary: MetricSummary[], limit = 4): MetricSummary[] {
  const scored = summary.filter((item) => item.overall !== null);
  const preferred = KEY_PRIORITY[lane]
    .map((key) => scored.find((item) => item.key === key))
    .filter((item): item is MetricSummary => Boolean(item));
  const rest = scored.filter((item) => !preferred.includes(item));
  return [...preferred, ...rest].slice(0, limit);
}

export function missingGroups(summary: MetricSummary[]): { reason: string; titles: string[] }[] {
  const groups = new Map<string, string[]>();
  for (const item of summary) {
    const unexplained = item.missing + item.errors + item.notApplicable;
    if (item.valid > 0 || item.countMean !== null || unexplained === 0) {
      continue;
    }
    const reason = item.reasons[0] || "没有返回原因";
    groups.set(reason, [...(groups.get(reason) ?? []), item.title]);
  }
  return [...groups.entries()].map(([reason, titles]) => ({ reason, titles }));
}

function overallOf(
  key: string,
  scores: number[],
  raws: number[],
  ratios: Ratio[],
  passed: number,
  failed: number,
): Pick<MetricSummary, "basis" | "overall" | "countMean" | "basisNote"> {
  if (key in COUNT_UNITS || (scores.length === 0 && raws.length > 0)) {
    const countMean = average(raws);
    const unit = COUNT_UNITS[key] ?? "";
    return {
      basis: "count",
      overall: null,
      countMean,
      basisNote: countMean === null ? "" : `平均 ${countMean.toFixed(1)}${unit ? ` ${unit}` : ""}`,
    };
  }
  if (ratios.length > 0) {
    const numerator = ratios.reduce((sum, item) => sum + item.numerator, 0);
    const denominator = ratios.reduce((sum, item) => sum + item.denominator, 0);
    return {
      basis: "pooled",
      overall: denominator > 0 ? numerator / denominator : null,
      countMean: null,
      basisNote: `${numerator}/${denominator} ${RATIO_UNITS[key] ?? "次"}`,
    };
  }
  if (PASS_KEYS.has(key) && passed + failed > 0) {
    return {
      basis: "passRate",
      overall: passed / (passed + failed),
      countMean: null,
      basisNote: `${passed}/${passed + failed} 个用例通过`,
    };
  }
  const mean = average(scores);
  return {
    basis: "mean",
    overall: mean,
    countMean: null,
    basisNote: mean === null ? "" : `${scores.length} 个用例平均`,
  };
}

function average(values: number[]): number | null {
  return values.length > 0 ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

function cell(
  caseKey: string,
  metricKey: string,
  status: string,
  value: number | null,
  reason: string,
  extra?: Pick<MetricInput, "ratio" | "rawValue">,
): Cell {
  const scaled = value !== null && value >= 0 && value <= 1;
  const raw = metricKey in COUNT_UNITS ? (extra?.rawValue ?? null) : null;
  return {
    caseKey: caseKey || "本次",
    metricKey,
    status,
    score: scaled ? value : null,
    raw: raw ?? (value !== null && !scaled ? value : null),
    ratio: extra?.ratio ?? null,
    reason,
  };
}
