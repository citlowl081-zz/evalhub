import { describe, expect, it } from "vitest";
import { METRIC_COPY, describeMetric, groupMetrics, metricNeeds, metricSource } from "./catalog";

const BUILTIN_NAMES = [
  "recall_at_k",
  "precision_at_k",
  "mrr",
  "ndcg_at_k",
  "citation_accuracy",
  "refusal_accuracy",
  "rubric_judge",
  "task_completion",
  "environment_state",
  "tool_selection",
  "tool_argument_correctness",
  "critical_rule_compliance",
  "mandatory_goal_coverage",
  "forbidden_action",
  "tool_execution_success_rate",
  "invalid_tool_call_rate",
  "redundant_tool_call_count",
  "step_count",
  "step_efficiency",
  "recovery_success_rate",
  "exact_match",
  "json_schema",
  "ragas_context_precision",
  "ragas_context_recall",
  "ragas_faithfulness",
  "ragas_answer_correctness",
  "ragas_answer_relevancy",
  "deepeval_task_completion",
  "deepeval_tool_correctness",
  "deepeval_argument_correctness",
  "deepeval_step_efficiency",
  "deepeval_g_eval",
];

describe("evaluator catalog", () => {
  it("gives every builtin metric a Chinese title, kind and summary", () => {
    expect(Object.keys(METRIC_COPY).sort()).toEqual([...BUILTIN_NAMES].sort());
    for (const name of BUILTIN_NAMES) {
      const copy = describeMetric(name);
      expect(copy.explained).toBe(true);
      expect(copy.title).not.toBe(name);
      expect(copy.summary.length).toBeGreaterThan(8);
    }
  });

  it("splits registered metrics into RAG, Agent and shared groups", () => {
    const groups = groupMetrics([
      { name: "task_completion", appliesTo: ["AGENT"] },
      { name: "recall_at_k", appliesTo: ["RAG"] },
      { name: "exact_match", appliesTo: ["RAG", "AGENT", "LLM"] },
      { name: "future_metric", appliesTo: [] },
    ]);
    expect(groups.map((group) => group.label)).toEqual(["RAG", "Agent", "通用", "未分类"]);
    expect(groups[0]?.rows.map((row) => row.name)).toEqual(["recall_at_k"]);
    expect(groups[1]?.rows.map((row) => row.name)).toEqual(["task_completion"]);
    expect(describeMetric("future_metric")).toMatchObject({
      title: "future_metric",
      kind: "未分类",
      summary: "还没有中文说明。",
      explained: false,
    });
  });

  it("names the plugin and model a metric needs", () => {
    expect(metricSource({ implementation: "ragas" })).toBe("Ragas");
    expect(metricSource({ implementation: "deepeval" })).toBe("DeepEval");
    expect(metricSource({ implementation: "judge" })).toBe("评分模型");
    expect(metricSource({})).toBe("内置");
    expect(metricNeeds({ requiresLLM: true, requiresEmbedding: true, thirdPartyVersion: "4.3.7" })).toEqual([
      "评分模型",
      "向量模型",
      "插件 4.3.7",
    ]);
    expect(metricNeeds({})).toEqual([]);
  });
});
