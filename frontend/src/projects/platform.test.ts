import { describe, expect, it } from "vitest";
import { platformLabel, projectPlatform } from "./platform";

describe("projectPlatform", () => {
  it("reads the three platform codes and keeps the existing customs project on Agent", () => {
    expect(projectPlatform("AGENT")).toBe("AGENT");
    expect(projectPlatform("rag")).toBe("RAG");
    expect(projectPlatform("通用 LLM")).toBe("LLM");
    expect(projectPlatform("海关")).toBe("AGENT");
    expect(projectPlatform("未分类")).toBeNull();
  });

  it("labels a customs project as Agent", () => {
    expect(platformLabel("海关")).toBe("Agent");
    expect(platformLabel("RAG")).toBe("RAG");
  });
});
