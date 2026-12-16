import { expect, it } from "vitest";
import { buildMatrix, summarize } from "../reports/matrix";
import { caseDeltas, factorRows, metricDeltas, metricListDiff, verdictCounts } from "./compare";

const baseline = buildMatrix(
  "AGENT",
  [
    { caseKey: "a", metricKey: "task_completion", status: "PASSED", value: 1, reason: "" },
    { caseKey: "b", metricKey: "task_completion", status: "PASSED", value: 1, reason: "" },
    { caseKey: "c", metricKey: "task_completion", status: "PASSED", value: 1, reason: "" },
  ],
  [
    { caseKey: "a", score: 0.5, status: "PASSED", reason: "" },
    { caseKey: "b", score: 0.8, status: "PASSED", reason: "" },
    { caseKey: "c", score: 0.6, status: "PASSED", reason: "" },
  ],
);

const candidate = buildMatrix(
  "AGENT",
  [
    { caseKey: "a", metricKey: "task_completion", status: "PASSED", value: 1, reason: "" },
    { caseKey: "b", metricKey: "task_completion", status: "FAILED", value: 0, reason: "" },
    { caseKey: "d", metricKey: "task_completion", status: "PASSED", value: 1, reason: "" },
  ],
  [
    { caseKey: "a", score: 0.7, status: "PASSED", reason: "" },
    { caseKey: "b", score: 0.8, status: "PASSED", reason: "" },
    { caseKey: "d", score: 0.9, status: "PASSED", reason: "" },
  ],
);

it("pairs cases by key, lists the ones on one side, and puts regressions first", () => {
  const result = caseDeltas(baseline, candidate);
  expect(result.onlyLeft).toEqual(["c"]);
  expect(result.onlyRight).toEqual(["d"]);
  expect(result.cases.map((item) => [item.caseKey, item.verdict, item.worse])).toEqual([
    ["b", "worse", ["任务完成"]],
    ["a", "better", []],
  ]);
  expect(result.cases[1].delta).toBeCloseTo(0.2);
  expect(verdictCounts(result.cases)).toEqual({ better: 1, same: 0, worse: 1 });
});

it("compares the overall value of metrics both runs have", () => {
  const { shared } = metricDeltas(summarize(baseline), summarize(candidate));
  const judge = shared.find((item) => item.key === "rubric_judge");
  expect(judge?.delta).toBeCloseTo(0.8 - 0.6333, 3);
  const completion = shared.find((item) => item.key === "task_completion");
  expect(completion?.leftText).toBe("100% · 3/3 个用例通过");
  expect(completion?.rightText).toBe("66.7% · 2/3 个用例通过");
});

it("names factors and metric differences in plain words", () => {
  const rows = factorRows({
    factors: [{ factor: "evaluator_set_hash", left: "0de700aa11223344556677889900", right: "29cd5011223344556677889900aa", status: "UNDECLARED_CHANGE" }],
  });
  expect(rows[0]).toMatchObject({ label: "指标组", left: "0de700aa", status: "UNDECLARED_CHANGE" });
  const diff = metricListDiff(["task_completion"], ["task_completion", "tool_selection", "deepeval_g_eval"], (name) => !name.startsWith("deepeval_"));
  expect(diff).toEqual({ onlyLeft: [], onlyRight: ["工具选择"], leftCount: 1, rightCount: 2 });
});
