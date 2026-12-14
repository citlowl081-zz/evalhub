import { describe, expect, it } from "vitest";
import { categoryOf, fileDecision, groupDatasets, kindForCategory, parseFormatList } from "./catalog";

describe("dataset catalog", () => {
  it("groups datasets by category and keeps preset order", () => {
    const groups = groupDatasets([
      { id: "1", name: "自定义问答", kind: "海关问答", description: "" },
      { id: "2", name: "候选", kind: "CANDIDATE", description: "" },
      { id: "3", name: "黄金", kind: "黄金集", description: "" },
      { id: "4", name: "空类别", kind: "  ", description: "" },
    ]);
    expect(groups.map((group) => group.label)).toEqual(["黄金集", "候选集", "海关问答", "未分类"]);
    expect(groups[0]?.datasets.map((item) => item.name)).toEqual(["黄金"]);
  });

  it("stores a known category as its kind code", () => {
    expect(kindForCategory(" 回归集 ")).toBe("REGRESSION");
    expect(kindForCategory("附件解析")).toBe("附件解析");
    expect(categoryOf("GOLDEN").label).toBe("黄金集");
  });

  it("lets the user name formats and rejects ones the platform cannot parse", () => {
    expect(parseFormatList("JSON, .JSONL，csv parquet")).toEqual(["json", "jsonl", "csv", "parquet"]);
    expect(fileDecision("cases.csv", ["csv"])).toEqual({ ok: true, extension: "csv" });
    expect(fileDecision("cases.json", ["csv"]).ok).toBe(false);
    expect(fileDecision("cases.parquet", ["parquet"])).toEqual({
      ok: false,
      reason: "平台目前只解析 JSON、JSONL、CSV，以及包含用例的 ZIP 或文件夹",
    });
    expect(fileDecision("customs.zip", ["zip"])).toEqual({ ok: true, extension: "zip" });
  });
});
