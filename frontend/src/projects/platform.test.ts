import { describe, expect, it } from "vitest";
import { platformCreateLabel, platformLabel, projectPlatform } from "./platform";

describe("projectPlatform", () => {
  it("reads the three platform codes and keeps the existing customs project on Agent", () => {
    expect(projectPlatform("AGENT")).toBe("AGENT");
    expect(projectPlatform("rag")).toBe("RAG");
    expect(projectPlatform("通用 LLM")).toBe("LLM");
    expect(projectPlatform("海关")).toBe("AGENT");
    expect(projectPlatform("Agent Demo")).toBe("AGENT");
    expect(projectPlatform("电气")).toBe("RAG");
    expect(projectPlatform("未分类")).toBeNull();
  });

  it("labels a customs project as Agent", () => {
    expect(platformLabel("海关")).toBe("Agent");
    expect(platformLabel("RAG")).toBe("知识库");
    expect(platformCreateLabel("AGENT")).toBe("创建 Agent 测评");
    expect(platformCreateLabel("RAG")).toBe("创建知识库测评");
    expect(platformCreateLabel("LLM")).toBe("创建通用 LLM 测评");
  });
});
