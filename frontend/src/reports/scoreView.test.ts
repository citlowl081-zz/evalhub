import { describe, expect, it } from "vitest";
import { reasonPoints, shownScore } from "./scoreView";

describe("score view", () => {
  it("shows a high score when a lower-is-better count has no faults", () => {
    expect(shownScore({ status: "PASSED", value: 0, normalized: 1 })).toBe(1);
    expect(shownScore({ status: "NOT_APPLICABLE", value: null, normalized: null })).toBeNull();
    expect(shownScore({ status: "PASSED", value: 1, normalized: null })).toBe(1);
  });

  it("splits a numbered reason into points", () => {
    expect(reasonPoints("1. 画像一致。 2. 财务缺两年。")).toEqual(["画像一致。", "财务缺两年。"]);
    expect(reasonPoints("重复 0 次，共 7 次调用")).toEqual(["重复 0 次，共 7 次调用"]);
    expect(reasonPoints("1. 画像一致，员工缺失。2. 财务占比 0.45 正确。3. 结构完整。")).toEqual([
      "画像一致，员工缺失。",
      "财务占比 0.45 正确。",
      "结构完整。",
    ]);
  });
});
