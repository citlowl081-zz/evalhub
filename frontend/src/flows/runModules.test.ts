import { describe, expect, it } from "vitest";
import { EVAL_MODULES, incompatibilityText, metricsForModule, validationDetails } from "./runModules";

const metrics = [
  { id: "exact", name: "exact_match", appliesTo: ["RAG", "LLM", "AGENT"] },
  { id: "tool", name: "deepeval_tool_correctness", appliesTo: ["AGENT"] },
  { id: "recall", name: "recall_at_k", appliesTo: ["RAG"] },
];

describe("evaluation modules", () => {
  it("keeps only the metrics that belong to the selected module", () => {
    const plan = metricsForModule(metrics, ["exact", "tool", "recall"], "LLM");
    expect(plan.selected.map((item) => item.name)).toEqual(["exact_match"]);
    expect(plan.skipped.map((item) => item.name)).toEqual(["deepeval_tool_correctness", "recall_at_k"]);
  });

  it("leaves duplicate and structure metrics off an agent benchmark", () => {
    const plan = metricsForModule(metrics, ["exact", "tool", "recall"], "AGENT");
    expect(plan.selected).toEqual([]);
    expect(plan.skipped.map((item) => item.name)).toEqual(["recall_at_k"]);
  });

  it("names the metric and the missing result", () => {
    const message = incompatibilityText(
      [{ name: "deepeval_tool_correctness", reasons: ["missing fields ['execution.toolCalls']"] }],
      [],
    );
    expect(message).toContain("deepeval_tool_correctness");
    expect(message).toContain("工具调用");
    expect(message).toContain("没有声明检索、工具或轨迹");
    expect(message).toContain("任务没有提交");
  });

  it("explains a rejected extra field", () => {
    expect(
      validationDetails([{ loc: ["body", "ragMode"], msg: "Extra inputs are not permitted" }]),
    ).toBe("多传了接口不接受的字段 ragMode");
  });

  it("uses 知识库 for the user-visible RAG module label", () => {
    expect(EVAL_MODULES.find((item) => item.value === "RAG")?.label).toBe("知识库");
  });
});
