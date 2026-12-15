import { describe, expect, it } from "vitest";
import { score } from "./electricScore";
const gold = {
  dataset: "v1",
  index: "i",
  cases: [{ id: "q", question: "测试", groups: [["a", "copy"], ["b"]] }],
};
const trace = {
  dataset: "v1",
  index: "i",
  run: "r",
  rows: [
    { id: "q", traceId: "t", rerank: ["x", "copy", "a", "b"], prompt: ["a"] },
  ],
};
describe("电气检索复算", () => {
  it("按组去重和原顺序计排名", () => {
    const r = score(gold, trace).rows[0];
    expect([r.rank, r.hit, r.rr, r.rerank?.matched, r.prompt?.matched]).toEqual(
      [2, 1, 0.5, 2, 1],
    );
  });
  it("缺失不等于空", () => {
    const row = score(gold, {
      ...trace,
      rows: [{ ...trace.rows[0], rerank: [], prompt: null }],
    }).rows[0];
    expect([row.hit, row.rr, row.prompt]).toEqual([0, 0, null]);
    expect(score(gold, { ...trace, rows: [] }).rows[0].rr).toBeNull();
  });
  it("第六位、十名外及实际送模单列", () => {
    const row = score(gold, {
      ...trace,
      rows: [
        {
          ...trace.rows[0],
          rerank: ["1", "2", "3", "4", "5", "a", "7", "8", "9", "10", "b"],
          prompt: ["b", "copy"],
        },
      ],
    }).rows[0];
    expect([row.hit, row.rr, row.rerank?.matched, row.prompt?.matched]).toEqual(
      [0, 1 / 6, 1, 2],
    );
  });
  it("拒绝错版本、重复题、探针冒充主链路", () => {
    for (const t of [
      { ...trace, index: "other" },
      { ...trace, rows: trace.rows.concat(trace.rows) },
      { ...trace, rows: [{ ...trace.rows[0], probe: [] }] },
    ])
      expect(() => score(gold, t)).toThrow();
  });
});

it("本机诊断仅核对题目，禁止把 Top3 当精排", () => {
  const cases = [
    {
      caseKey: "q",
      targetInput: { query: "测试" },
      evaluationContext: {
        expected: {
          evidence: [
            {
              locator: { documentId: "a", documentVersion: "v", chunkId: "1" },
            },
          ],
        },
      },
    },
  ];
  const result = score(cases, {
    config: { strategy: "local.bm25" },
    runId: "x",
    rows: [{ caseKey: "q", query: "测试", sourceRank: 1 }],
  });
  expect(result.rows[0].hit).toBeNull();
  expect(result.status).toContain("非业务");
});
