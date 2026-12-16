import { describe, expect, it } from "vitest";
import { metricChoices } from "./metricChoice";

const agentMetrics = [
  metric("success", "tool_execution_success_rate", ["AGENT"], ["execution.toolCalls"]),
  metric("invalid", "invalid_tool_call_rate", ["AGENT"], ["execution.toolCalls"]),
  metric("repeat", "redundant_tool_call_count", ["AGENT"], ["execution.toolCalls"]),
  metric("recovery", "recovery_success_rate", ["AGENT"], ["execution.toolCalls"]),
  metric("steps", "step_count", ["AGENT"], ["execution.agentSteps"]),
  metric("done", "task_completion", ["AGENT"], ["execution.environmentSnapshot.state"]),
  metric("judge", "rubric_judge", ["AGENT", "RAG", "LLM"], ["execution.output"], { implementation: "judge", requiresLLM: true }),
  metric("deep", "deepeval_task_completion", ["AGENT"], ["execution.output.answer"], { implementation: "deepeval", requiresLLM: true }),
  metric("recall", "recall_at_k", ["RAG"], ["execution.retrieval.items"]),
];

describe("metric choices", () => {
  it("defaults an agent run to the trace metrics and the prompt score", () => {
    const choices = metricChoices({
      lane: "AGENT",
      metrics: agentMetrics,
      capabilities: ["TOOLS", "TRACE"],
      adapterName: "customs-gateway",
      adapterConfig: { agent_execution_mode: "SANDBOX" },
      hasJudge: true,
    });
    const selected = choices.filter((item) => item.defaultOn).map((item) => item.name).sort();

    expect(selected).toEqual([
      "invalid_tool_call_rate",
      "recovery_success_rate",
      "redundant_tool_call_count",
      "rubric_judge",
      "tool_execution_success_rate",
    ]);
    expect(choices.find((item) => item.name === "step_count")).toMatchObject({ enabled: true, defaultOn: false });
    expect(choices.find((item) => item.name === "task_completion")).toMatchObject({
      enabled: true,
      reason: null,
    });
    expect(choices.find((item) => item.name === "deepeval_task_completion")).toMatchObject({
      enabled: true,
      defaultOn: false,
    });
    expect(choices.find((item) => item.name === "recall_at_k")).toBeUndefined();
  });

  it("keeps task completion unavailable when the target has no environment snapshot", () => {
    const choices = metricChoices({
      lane: "AGENT",
      metrics: agentMetrics,
      capabilities: ["TOOLS", "TRACE"],
      adapterName: "configurable-http",
      adapterConfig: { agent_execution_mode: "SANDBOX" },
      hasJudge: false,
    });

    expect(choices.find((item) => item.name === "task_completion")).toMatchObject({
      enabled: false,
      reason: "被测系统没有环境终态",
    });
    expect(choices.find((item) => item.name === "rubric_judge")?.defaultOn).toBe(false);
  });
});

function metric(
  id: string,
  name: string,
  appliesTo: string[],
  requiredFields: string[],
  config?: MetricConfig,
) {
  return { id, name, appliesTo, requiredFields, config: config ?? null };
}

type MetricConfig = {
  implementation?: string;
  requiresLLM?: boolean;
};
