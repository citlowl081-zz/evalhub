import { describe, expect, it } from "vitest";
import { chainSteps, evaluationTitle, sampleChoice, sampleLabel } from "./runTrace";

describe("agent run trace", () => {
  it("uses the evaluation name instead of the run id", () => {
    expect(evaluationTitle({ spec: { name: "海关可比分析试跑" } })).toBe("海关可比分析试跑");
    expect(evaluationTitle({ spec: { name: "  " } })).toBe("未命名测评");
  });

  it("keeps only the saved analysis stages, in order", () => {
    const steps = chainSteps({
      observations: [
        { id: "root", observationType: "AGENT", name: "整段执行" },
        { id: "ask", observationType: "CHAIN", name: "需求输入", status: "OK" },
        { id: "note", observationType: "EVENT", name: "日志" },
        { id: "profile", observationType: "CHAIN", name: "企业画像", status: "ERROR" },
      ],
    });
    expect(steps.map((step) => step.name)).toEqual(["需求输入", "企业画像"]);
    expect(steps[1]?.status).toBe("ERROR");
  });

  it("defaults to the first sample and can switch", () => {
    const samples = [
      { id: "trial-a", caseKey: "沪关可比A", executionResultId: "exec-a" },
      { id: "trial-b", caseKey: "沪关可比B", executionResultId: "exec-b" },
    ];
    expect(sampleChoice(samples, "")?.id).toBe("trial-a");
    expect(sampleChoice(samples, "trial-b")?.id).toBe("trial-b");
    expect(sampleLabel(samples[1], samples)).toBe("沪关可比B");
  });

  it("opens a sample that already has a result when the first one has not run", () => {
    const samples = [
      { id: "trial-a", caseKey: "a" },
      { id: "trial-b", caseKey: "b", executionResultId: "exec-b" },
    ];
    expect(sampleChoice(samples, "")?.id).toBe("trial-b");
    expect(sampleChoice(samples, "trial-a")?.id).toBe("trial-a");
  });
});