import { expect, it } from "vitest";
import { scenarioSummary } from "./scenarioSummary";
it("keeps unavailable observations outside the scenario denominator", () => {
  expect(
    scenarioSummary([
      { scenario: "A", status: "命中" },
      { scenario: "A", status: "未命中" },
      { scenario: "A", status: "未采集" },
      { scenario: "B", status: "执行失败" },
    ]),
  ).toEqual([
    { name: "A", hits: 1, valid: 2, total: 3 },
    { name: "B", hits: 0, valid: 0, total: 1 },
  ]);
});
