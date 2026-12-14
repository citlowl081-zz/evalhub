import { describe, expect, it } from "vitest";
import type { JsonRecord } from "../api/client";
import { rowsFromTrace } from "./traceRows";

describe("trace rows", () => {
  it("keeps two calls of the same tool distinct by toolCallId", () => {
    const trace: JsonRecord = {
      trace: {
        timeline: [
          { spanId: "a", spanType: "TOOL", name: "查询商品编码", status: "ERROR", durationMs: 10, attributes: { toolCallId: "q2" } },
          { spanId: "b", spanType: "TOOL", name: "查询商品编码", status: "OK", durationMs: 10, attributes: { toolCallId: "q3" } },
        ],
      },
      toolCalls: [
        { toolCallId: "q2", toolName: "查询商品编码", arguments: { goodsName: "保温杯" }, result: { error: "超时" } },
        { toolCallId: "q3", toolName: "查询商品编码", arguments: { goodsName: "保温杯" }, result: { hsCode: "9617.00.19" } },
      ],
    };
    const rows = rowsFromTrace(trace);
    expect(rows[0]?.output).toEqual({ error: "超时" });
    expect(rows[1]?.output).toEqual({ hsCode: "9617.00.19" });
  });
});
