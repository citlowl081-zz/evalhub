import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TraceRecordView } from "../traces/TraceRecordView";
import { TraceExplorer } from "./TraceExplorer";

describe("Agent telemetry", () => {
  it.each([
    [undefined, [], "未采集"],
    [null, [], "未采集"],
    [false, [], "未采集"],
    [true, undefined, "未采集"],
    [true, [], "0 次"],
    [true, [{}, {}], "2 次"],
  ])("respects tool collection %s with %j", (flag, toolCalls, expected) => {
    const trace = { collection: { toolCalls: flag }, toolCalls };
    expect(renderToStaticMarkup(<TraceExplorer trace={trace} />)).toContain(`工具调用 ${expected}`);
  });

  it("keeps execution errors distinct from missing usage and score states", () => {
    const trace = { status: "TARGET_FAILED", scores: [{ status: "DATA_MISSING" }, { status: "NOT_APPLICABLE" }] };
    const html = renderToStaticMarkup(<TraceExplorer trace={trace} />);
    for (const label of ["目标执行失败", "数据缺失", "不适用", "输入 Token 未采集", "输出 Token 未采集", "延迟 未采集"]) {
      expect(html).toContain(label);
    }
  });

  it("preserves measured zero and partial usage on both trace surfaces", () => {
    const usage = { inputTokens: 0, outputTokens: null, latencyMs: 0 };
    for (const view of [<TraceExplorer key="agent" trace={{ usage }} />, <TraceRecordView key="record" record={usage} />]) {
      const html = renderToStaticMarkup(view);
      for (const label of ["输入 Token 0", "输出 Token 未采集", "延迟 0 ms"]) expect(html).toContain(label);
    }
  });

  it("shows execution input, output, retrieval, and skill calls in trace records", () => {
    const html = renderToStaticMarkup(
      <TraceRecordView
        record={{
          input: { query: "退货规则" },
          output: { answer: "七天无理由退货" },
          retrieval: {
            topK: 3,
            items: [
              {
                chunkId: "chunk-1",
                documentId: "policy.md",
                documentVersion: "sha256:abc",
                rank: 1,
                score: 0.93,
                content: "退货政策原文",
              },
            ],
            rerankedItems: [
              {
                chunkId: "chunk-1",
                documentId: "policy.md",
                documentVersion: "sha256:abc",
                rank: 1,
                score: 0.93,
                content: "退货政策原文",
              },
            ],
          },
          toolCalls: [{ toolName: "query_knowledge_hub", arguments: { query: "退货规则" } }],
          observations: [
            {
              id: "tool-root",
              type: "TOOL",
              observationType: "TOOL",
              name: "query_knowledge_hub",
              status: "OK",
              startedAt: "2026-12-16T04:00:00Z",
              durationMs: 120,
              input: { query: "退货规则" },
              output: { resultCount: 1 },
            },
          ],
        }}
      />,
    );

    for (const expected of ["本次执行", "退货规则", "七天无理由退货", "检索结果", "退货政策原文", "query_knowledge_hub"]) {
      expect(html).toContain(expected);
    }
  });
});
