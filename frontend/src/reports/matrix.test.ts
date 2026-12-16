import { expect, it } from "vitest";
import {
  buildMatrix,
  caseRows,
  conclusionText,
  gridColumns,
  groupByKind,
  keyMetrics,
  missingGroups,
  reasonText,
  summarize,
} from "./matrix";

const rows = [
  { caseKey: "a", metricKey: "tool_execution_success_rate", status: "PASSED", value: 1, reason: "成功 7 次，共 7 次" },
  { caseKey: "b", metricKey: "tool_execution_success_rate", status: "PASSED", value: 0.5, reason: "" },
  { caseKey: "a", metricKey: "step_count", status: "FAILED", value: 27, reason: "" },
  { caseKey: "a", metricKey: "tool_selection", status: "DATA_MISSING", value: null, reason: "agent expected context is missing" },
  { caseKey: "b", metricKey: "tool_selection", status: "DATA_MISSING", value: null, reason: "agent expected context is missing" },
  { caseKey: "a", metricKey: "recovery_success_rate", status: "NOT_APPLICABLE", value: null, reason: "这次没有失败的工具，不适用" },
];
const judges = [
  { caseKey: "a", score: 0.65, status: "PASSED", reason: "画像一致" },
  { caseKey: "b", score: null, status: "JUDGE_ERROR", reason: "" },
];

it("keeps raw counts out of the 0 to 1 scale and adds the prompt score as its own column", () => {
  const matrix = buildMatrix("AGENT", rows, judges);
  expect(matrix.cases).toEqual(["a", "b"]);
  expect(matrix.columns.map((column) => column.key)).toEqual([
    "tool_execution_success_rate",
    "tool_selection",
    "step_count",
    "recovery_success_rate",
    "rubric_judge",
  ]);
  const steps = matrix.cells.find((cell) => cell.metricKey === "step_count");
  expect(steps?.score).toBeNull();
  expect(steps?.raw).toBe(27);
  expect(matrix.cells.find((cell) => cell.metricKey === "rubric_judge" && cell.caseKey === "a")?.score).toBe(0.65);
});

it("averages only collected scores and counts every status separately", () => {
  const summary = summarize(buildMatrix("AGENT", rows, judges));
  const tools = summary.find((item) => item.key === "tool_execution_success_rate");
  expect(tools?.overall).toBe(0.75);
  expect(tools?.valid).toBe(2);
  expect(tools?.passed).toBe(2);
  const selection = summary.find((item) => item.key === "tool_selection");
  expect(selection?.overall).toBeNull();
  expect(selection?.missing).toBe(2);
  const judge = summary.find((item) => item.key === "rubric_judge");
  expect(judge?.overall).toBe(0.65);
  expect(judge?.errors).toBe(1);
});

it("puts the prompt score and tool success first among metrics that have numbers", () => {
  const summary = summarize(buildMatrix("AGENT", rows, judges));
  expect(keyMetrics("AGENT", summary).map((item) => item.key)).toEqual([
    "rubric_judge",
    "tool_execution_success_rate",
  ]);
});

it("pools call counts, counts passing cases, averages scores and keeps step counts as counts", () => {
  const summary = summarize(
    buildMatrix(
      "AGENT",
      [
        { caseKey: "a", metricKey: "tool_execution_success_rate", status: "PASSED", value: 1, reason: "", ratio: { numerator: 1, denominator: 1 } },
        { caseKey: "b", metricKey: "tool_execution_success_rate", status: "FAILED", value: 0.5, reason: "", ratio: { numerator: 50, denominator: 100 } },
        { caseKey: "a", metricKey: "task_completion", status: "PASSED", value: 1, reason: "" },
        { caseKey: "b", metricKey: "task_completion", status: "FAILED", value: 0, reason: "" },
        { caseKey: "a", metricKey: "deepeval_g_eval", status: "NOT_APPLICABLE", value: null, reason: "" },
        { caseKey: "a", metricKey: "exact_match", status: "NOT_APPLICABLE", value: null, reason: "" },
        { caseKey: "a", metricKey: "json_schema", status: "FAILED", value: 0, reason: "" },
        { caseKey: "a", metricKey: "step_count", status: "PASSED", value: 0.5, rawValue: 20, reason: "" },
        { caseKey: "b", metricKey: "step_count", status: "FAILED", value: 0.25, rawValue: 40, reason: "" },
      ],
      [
        { caseKey: "a", score: 0.4, status: "PASSED", reason: "" },
        { caseKey: "b", score: 0.8, status: "PASSED", reason: "" },
      ],
    ),
  );
  const pick = (key: string) => summary.find((item) => item.key === key);
  expect(pick("tool_execution_success_rate")).toMatchObject({ basis: "pooled", basisNote: "51/101 次调用" });
  expect(pick("tool_execution_success_rate")?.overall).toBeCloseTo(51 / 101);
  expect(pick("task_completion")).toMatchObject({ basis: "passRate", overall: 0.5, basisNote: "1/2 个用例通过" });
  expect(pick("deepeval_g_eval")).toBeUndefined();
  expect(pick("exact_match")).toBeUndefined();
  expect(pick("json_schema")).toBeUndefined();
  expect(pick("rubric_judge")).toMatchObject({ basis: "mean", basisNote: "2 个用例平均" });
  expect(pick("rubric_judge")?.overall).toBeCloseTo(0.6);
  expect(pick("step_count")).toMatchObject({ basis: "count", overall: null, countMean: 30, basisNote: "平均 30.0 步" });
  expect(conclusionText(2, summary)).toBe(
    "本次 2 个用例。工具成功率 50.5%（51/101 次调用）。步骤数平均 30.0 步。任务完成 50%（1/2 个用例通过）。提示词评分 0.600（2 个用例平均）。",
  );
  expect(conclusionText(1, [])).toBe("本次 1 个用例，没有算出指标。");
});

it("splits a report into tool, process and score groups without mixing them", () => {
  const summary = summarize(buildMatrix("AGENT", rows, judges));
  const grouped = groupByKind(summary, (item) => item.kind).map((group) => [
    group.kind,
    group.items.map((item) => item.key),
  ]);
  expect(grouped).toEqual([
    ["工具", ["tool_execution_success_rate", "tool_selection"]],
    ["过程", ["step_count", "recovery_success_rate"]],
    ["评分", ["rubric_judge"]],
  ]);
});

it("puts the prompt score first, leaves counts out, and lists cases with problems first", () => {
  const matrix = buildMatrix("AGENT", rows, judges);
  const columns = gridColumns(summarize(matrix));
  expect(columns.map((item) => item.key)).toEqual([
    "rubric_judge",
    "tool_execution_success_rate",
    "tool_selection",
    "recovery_success_rate",
  ]);
  const byIssues = caseRows(matrix, columns, "issues");
  expect(byIssues.map((row) => [row.caseKey, row.issues])).toEqual([
    ["b", ["工具成功率", "工具选择"]],
    ["a", ["工具选择"]],
  ]);
  expect(caseRows(matrix, columns, "judge").map((row) => row.caseKey)).toEqual(["a", "b"]);
});

it("groups metrics without any number under one translated reason", () => {
  const groups = missingGroups(summarize(buildMatrix("AGENT", rows, judges)));
  expect(groups).toEqual([
    { reason: "用例没有提供预期上下文", titles: ["工具选择"] },
    { reason: "这次没有失败的工具，不适用", titles: ["恢复成功率"] },
  ]);
  expect(reasonText("no expected answer")).toBe("用例没有标准答案");
  expect(reasonText("output failed JSON Schema validation: Expecting value")).toBe("输出不是合法 JSON");
});
