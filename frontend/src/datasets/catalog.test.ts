import { describe, expect, it } from "vitest";
import {
  categoryOf,
  datasetLane,
  datasetTaskLane,
  fileDecision,
  folderShape,
  groupDatasets,
  kindForCategory,
  normalizedSourceKind,
  parseFormatList,
  sourceKindOptions,
} from "./catalog";

describe("dataset catalog", () => {
  it("groups datasets by category and keeps preset order", () => {
    const groups = groupDatasets([
      { id: "1", name: "自定义问答", kind: "海关问答", description: "", caseCount: 0 },
      { id: "2", name: "候选", kind: "CANDIDATE", description: "", caseCount: 0 },
      { id: "3", name: "黄金", kind: "黄金集", description: "", caseCount: 0 },
      { id: "4", name: "空类别", kind: "  ", description: "", caseCount: 0 },
    ]);
    expect(groups.map((group) => group.label)).toEqual(["黄金集", "候选集", "海关问答", "未分类"]);
    expect(groups[0]?.datasets.map((item) => item.name)).toEqual(["黄金"]);
  });

  it("reads RAG, Agent and LLM as the dataset lane", () => {
    expect(datasetLane(" rag ")).toBe("RAG");
    expect(datasetLane("Agent")).toBe("AGENT");
    expect(datasetLane("通用 LLM")).toBe("LLM");
    expect(datasetLane("候选集")).toBeNull();
    expect(categoryOf("AGENT").label).toBe("Agent");
  });

  it("uses the latest version case types instead of the source kind", () => {
    expect(datasetTaskLane({ kind: "GOLDEN", caseTypes: ["RAG"] })).toBe("RAG");
    expect(datasetTaskLane({ kind: "CUSTOM", caseTypes: ["LLM"] })).toBe("LLM");
    expect(datasetTaskLane({ kind: "CUSTOM", caseTypes: [] })).toBeNull();
    expect(datasetTaskLane({ kind: "CUSTOM", caseTypes: ["RAG", "AGENT"] })).toBeNull();
    expect(datasetTaskLane({ kind: "RAG" })).toBe("RAG");
  });

  it("stores a known category as its kind code", () => {
    expect(kindForCategory(" 回归集 ")).toBe("REGRESSION");
    expect(kindForCategory("附件解析")).toBe("附件解析");
    expect(normalizedSourceKind("黄金集")).toBe("GOLDEN");
    expect(normalizedSourceKind("")).toBe("CUSTOM");
    expect(sourceKindOptions("附件解析")).toContainEqual({
      value: "附件解析",
      label: "附件解析",
    });
    expect(categoryOf("GOLDEN").label).toBe("黄金集");
    expect(categoryOf("DEMO").label).toBe("演示集");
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

  it("names the files inside a folder", () => {
    expect(folderShape(["notes.pdf", "a.csv", "nested/b.json"])).toEqual({
      label: "JSON、CSV，另有 PDF 附件",
      parseable: true,
    });
    expect(folderShape(["ny-terminal/case.json", "ny-terminal/report.pdf"])).toEqual({
      label: "海关用例（case.json 和 PDF）",
      parseable: true,
    });
    expect(folderShape(["readme.txt"]).parseable).toBe(false);
  });
});
