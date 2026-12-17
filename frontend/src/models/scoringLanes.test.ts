import { describe, expect, it } from "vitest";
import { lanesForPlatform, latestProviderVersions, secretEnvLabel } from "./scoringLanes";

describe("scoring model lanes", () => {
  it("keeps the newest version of each scoring model", () => {
    const rows = latestProviderVersions([
      { providerId: "a", version: 1, modelId: "old" },
      { providerId: "a", version: 2, modelId: "new" },
      { providerId: "b", version: 1, modelId: "only" },
    ]);
    expect(rows.map((item) => item.modelId)).toEqual(["new", "only"]);
  });

  it("shows only the lane that matches the project type", () => {
    expect(lanesForPlatform("RAG").map((item) => item.value)).toEqual(["RAG"]);
    expect(lanesForPlatform("AGENT").map((item) => item.value)).toEqual(["AGENT"]);
    expect(lanesForPlatform(null).map((item) => item.value)).toEqual(["RAG", "LLM", "AGENT"]);
  });

  it("shows the environment variable name instead of the secret reference", () => {
    expect(secretEnvLabel("env://EVALHUB_QWEN_API_KEY")).toBe("EVALHUB_QWEN_API_KEY");
  });
});
