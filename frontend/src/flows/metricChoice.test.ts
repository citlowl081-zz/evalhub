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
    expect(choices.find((item) => item.name === "deepeval_task_completion")).toBeUndefined();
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

  it("locks answer metrics until a retrieval run also generates an answer", () => {
    const metrics = [
      metric("recall", "recall_at_k", ["RAG"], ["execution.retrieval.items"]),
      metric("judge", "rubric_judge", ["RAG"], ["execution.output"], { implementation: "judge", requiresLLM: true }),
      metric("exact", "exact_match", ["RAG"], ["execution.output"]),
    ];
    const retrieval = metricChoices({
      lane: "RAG",
      metrics,
      capabilities: ["RETRIEVAL"],
      adapterName: "electric-kb",
      adapterConfig: null,
      hasJudge: true,
      ragMode: "RETRIEVAL_ONLY",
    });
    expect(retrieval.find((item) => item.name === "recall_at_k")).toMatchObject({ enabled: true, defaultOn: true });
    expect(retrieval.find((item) => item.name === "rubric_judge")).toMatchObject({
      enabled: false,
      reason: "只评检索不会生成回答",
    });
    expect(retrieval.find((item) => item.name === "exact_match")?.reason).toBe("只评检索不会生成回答");

    const generation = metricChoices({
      lane: "RAG",
      metrics,
      capabilities: ["RETRIEVAL"],
      adapterName: "electric-kb",
      adapterConfig: null,
      hasJudge: true,
      ragMode: "GENERATION_ONLY",
    });
    expect(generation.find((item) => item.name === "recall_at_k")).toMatchObject({
      enabled: false,
      reason: "只评生成不评检索结果",
    });
    expect(generation.find((item) => item.name === "rubric_judge")).toMatchObject({ enabled: true, defaultOn: true });
    expect(generation.find((item) => item.name === "exact_match")?.enabled).toBe(true);
  });

  it("keeps citation accuracy locked unless the target records citations", () => {
    const metrics = [
      metric("cite", "citation_accuracy", ["RAG"], ["execution.output.citations"]),
    ];
    const electric = metricChoices({
      lane: "RAG",
      metrics,
      capabilities: ["RETRIEVAL"],
      adapterName: "electric-kb",
      adapterConfig: null,
      hasJudge: false,
      ragMode: "END_TO_END",
    });
    const plain = metricChoices({
      lane: "RAG",
      metrics,
      capabilities: [],
      adapterName: "configurable-http",
      adapterConfig: null,
      hasJudge: false,
      ragMode: "END_TO_END",
    });
    expect(electric.find((item) => item.name === "citation_accuracy")?.enabled).toBe(true);
    expect(plain.find((item) => item.name === "citation_accuracy")).toMatchObject({
      enabled: false,
      reason: "这次不会采集回答里的引用",
    });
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
