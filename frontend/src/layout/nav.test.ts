import { expect, it } from "vitest";
import { selectedNavKey, sidebarFor } from "./nav";

function labels(platform: "AGENT" | "RAG" | "LLM" | null): string[] {
  return sidebarFor(platform).flatMap((group) => group.items.map((item) => item.label));
}

it("keeps the evaluation report on agent projects", () => {
  expect(labels("AGENT")).toContain("评测报告");
  expect(labels("LLM")).toContain("评测报告");
  expect(selectedNavKey("/reports/run-1", "AGENT")).toBe("/reports");
});

it("leaves the electrical RAG sidebar without the agent report", () => {
  const rag = labels("RAG");
  expect(rag).not.toContain("评测报告");
  expect(rag).toContain("Trace 记录");
  expect(rag).toContain("评测方案");
  expect(selectedNavKey("/reports", "RAG")).toBe("/runs");
  expect(selectedNavKey("/trace-records/analysis", "RAG")).toBe("/trace-records");
});
