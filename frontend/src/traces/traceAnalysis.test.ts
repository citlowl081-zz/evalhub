import { expect, it } from "vitest";
import { overview, readAnalysis, stageStats, visibleCases } from "./traceAnalysis";

const body = {
  stages: [
    { key: "classification_match", label: "行业分类" },
    { key: "report", label: "报告生成" },
  ],
  cases: [
    {
      trialId: "t1",
      caseKey: "fast",
      trialStatus: "COMPLETED",
      executionResultId: "e1",
      traceId: "x1",
      durationMs: 90000,
      toolCalls: 7,
      failedSteps: 0,
      tokens: null,
      stages: [
        { key: "classification_match", label: "行业分类", durationMs: 40000, status: "OK", repeated: 0 },
        { key: "report", label: "报告生成", durationMs: 1000, status: "OK", repeated: 0 },
      ],
    },
    {
      trialId: "t2",
      caseKey: "slow",
      trialStatus: "COMPLETED",
      executionResultId: "e2",
      traceId: "x2",
      durationMs: 160000,
      toolCalls: 7,
      failedSteps: 0,
      tokens: null,
      stages: [
        { key: "classification_match", label: "行业分类", durationMs: 70000, status: "OK", repeated: 1 },
        { key: "report", label: "报告生成", durationMs: 1200, status: "OK", repeated: 0 },
      ],
    },
    {
      trialId: "t3",
      caseKey: "broken",
      trialStatus: "TARGET_FAILED",
      executionResultId: "",
      traceId: "",
      durationMs: null,
      toolCalls: null,
      failedSteps: null,
      tokens: null,
      stages: [],
    },
  ],
};

const judges = [{ caseKey: "slow", score: 0.45, executionResultId: "e2", batchId: "b" }];

it("summarises stages and leaves uncollected numbers empty", () => {
  const { stages, cases } = readAnalysis(body, judges);
  const summary = overview(cases, stages);
  expect(summary).toMatchObject({ cases: 3, executed: 2, completedAll: 2, toolCallsPerCase: 7, failedSteps: 0, tokens: null });
  const [classification] = stageStats(cases, stages);
  expect(classification).toMatchObject({ reached: 2, repeated: 1, p50: 40000, p90: 70000 });
  expect(cases.find((item) => item.caseKey === "slow")?.judge).toBe(0.45);
});

it("puts failed cases first and filters to the slow tail or one stage's problems", () => {
  const { stages, cases } = readAnalysis(body, judges);
  expect(visibleCases(cases, "all", null).map((item) => item.caseKey)).toEqual(["broken", "slow", "fast"]);
  expect(visibleCases(cases, "failed", null).map((item) => item.caseKey)).toEqual(["broken"]);
  expect(visibleCases(cases, "slow", null).map((item) => item.caseKey)).toEqual(["slow"]);
  const [classification] = stageStats(cases, stages);
  expect(visibleCases(cases, "all", classification).map((item) => item.caseKey)).toEqual(["slow"]);
});
