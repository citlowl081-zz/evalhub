import { expect, it } from "vitest";
import { reportSections } from "./sections";

it("agent, rag and llm reports keep their own metrics", () => {
  const agent = reportSections("AGENT", [
    { key: "tool_execution_success_rate", value: 1 },
    { key: "recovery_success_rate", value: null, status: "NOT_APPLICABLE" },
    { key: "recall_at_k", value: 0.5 },
  ]);
  expect(agent.map((section) => section.title)).toEqual(["工具与过程", "其他指标"]);
  expect(agent[0]?.rows.map((row) => row.key)).toEqual([
    "tool_execution_success_rate",
    "recovery_success_rate",
  ]);

  const rag = reportSections("RAG", [
    { key: "recall_at_k", value: 0.4 },
    { key: "ragas_faithfulness", value: null },
  ]);
  expect(rag.map((section) => section.title)).toEqual(["检索", "回答"]);

  const llm = reportSections("LLM", [{ key: "exact_match", value: 1 }]);
  expect(llm).toEqual([{ title: "回答质量", rows: [{ key: "exact_match", value: 1 }] }]);
});
