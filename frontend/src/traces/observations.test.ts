import { describe, expect, it } from "vitest";
import { formatDuration, layoutObservations } from "./observations";

describe("trace observations", () => {
  it("indents children and keeps a missing duration empty", () => {
    const rows = layoutObservations([
      {
        id: "root",
        type: "AGENT",
        name: "可比分析",
        status: "OK",
        startedAt: "2026-12-14T00:00:00.000Z",
        durationMs: 100,
      },
      {
        id: "tool",
        parentId: "root",
        type: "TOOL",
        name: "查询编码",
        status: "ERROR",
        startedAt: "2026-12-14T00:00:00.020Z",
        durationMs: null,
        input: { goodsName: "保温杯" },
        output: null,
      },
    ]);

    expect(rows.map((row) => [row.name, row.depth, row.durationMs])).toEqual([
      ["可比分析", 0, 100],
      ["查询编码", 1, null],
    ]);
    expect(rows[1]?.input).toEqual({ goodsName: "保温杯" });
    expect(rows[1]?.left).toBeGreaterThan(0);
    expect(formatDuration(null)).toBe("未采集");
    expect(formatDuration(80)).toBe("80 ms");
  });
});
