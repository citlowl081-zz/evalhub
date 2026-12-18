import { describe, expect, it } from "vitest";
import { SCORING_LANES, latestProviderVersions, scoringLanesForPlatform, secretEnvLabel } from "./scoringLanes";

describe("scoring model lanes", () => {
  it("keeps the newest version of each scoring model", () => {
    const rows = latestProviderVersions([
      { providerId: "a", version: 1, modelId: "old" },
      { providerId: "a", version: 2, modelId: "new" },
      { providerId: "b", version: 1, modelId: "only" },
    ]);
    expect(rows.map((item) => item.modelId)).toEqual(["new", "only"]);
  });

  it("shows the environment variable name instead of the secret reference", () => {
    expect(secretEnvLabel("env://EVALHUB_QWEN_API_KEY")).toBe("EVALHUB_QWEN_API_KEY");
  });

  it("uses 知识库 for the user-visible RAG lane label", () => {
    expect(SCORING_LANES.find((item) => item.value === "RAG")?.label).toBe("知识库打分模型");
  });

  it("shows only the scoring lane selected by the current project", () => {
    expect(scoringLanesForPlatform("RAG").map((item) => item.value)).toEqual(["RAG"]);
    expect(scoringLanesForPlatform("AGENT").map((item) => item.value)).toEqual(["AGENT"]);
    expect(scoringLanesForPlatform(null).map((item) => item.value)).toEqual(["RAG", "LLM", "AGENT"]);
  });
});
