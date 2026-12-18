import { describe, expect, it } from "vitest";
import { promptAssignments, scoringModelLabel } from "./promptStandards";

describe("prompt assignments", () => {
  it("keeps one prompt for each system and names the active scoring model", () => {
    const rows = promptAssignments(
      "project-1",
      [
        { id: "a", name: "海关可比分析", caseType: "AGENT" },
        { id: "b", name: "另一条", caseType: "RAG" },
        { id: "c", name: "再一条", caseType: "RAG" },
      ],
      [
        { providerId: "m1", version: 1, name: "旧模型", modelId: "old", caseType: "AGENT", active: true, purpose: "JUDGE" },
        { providerId: "m1", version: 2, name: "海关评分", modelId: "Qwen3.6-27B", caseType: "AGENT", active: true, purpose: "JUDGE" },
        { providerId: "m2", version: 1, name: "未选用", modelId: "other", caseType: "LLM", active: false, purpose: "JUDGE" },
      ],
    );
    expect(rows.map((row) => row.label)).toEqual(["知识库", "通用 LLM", "Agent"]);
    expect(rows[0]).toMatchObject({ projectId: "project-1", standard: null, extras: [{ id: "b" }, { id: "c" }] });
    expect(rows[1]).toMatchObject({ modelName: "", standard: null, extras: [] });
    expect(rows[2]?.standard).toMatchObject({ id: "a" });
    expect(scoringModelLabel(rows[2])).toBe("海关评分（Qwen3.6-27B）");
    expect(scoringModelLabel(rows[1])).toBe("未设置");
  });
});
