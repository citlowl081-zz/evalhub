import { describe, expect, it } from "vitest";
import { ApiError } from "../api/client";
import {
  collectionLabel,
  errorPresentation,
  executionClassLabel,
  formatMetric,
  reviewStatusLabel,
} from "./display";

describe("metric display", () => {
  it("does not turn missing scores into zero", () => {
    expect(formatMetric(null)).toBe("不适用");
    expect(formatMetric(undefined)).toBe("不适用");
    expect(formatMetric(0)).toBe("0.000");
  });

  it("labels deterministic adapters without calling external models real", () => {
    expect(executionClassLabel("DETERMINISTIC_TEST_DOUBLE")).toBe("确定性测试替身");
    expect(executionClassLabel("EXTERNAL_UNVALIDATED")).toContain("未验收");
    expect(executionClassLabel("OFFLINE_REPLAY")).toContain("离线回放");
    expect(executionClassLabel("gpt-4o")).toBe("来源未知");
  });

  it("keeps synthetic datasets visibly unreviewed", () => {
    expect(reviewStatusLabel("UNREVIEWED_SYNTHETIC")).toContain("未审核合成数据");
    expect(reviewStatusLabel("")).toBe("审核状态未声明");
  });

  it("distinguishes uncollected fields from collected empty lists", () => {
    expect(collectionLabel(null, 0)).toBe("未采集");
    expect(collectionLabel(true, 0)).toBe("已采集，结果为空");
  });

  it("maps API failures without inventing a success", () => {
    expect(errorPresentation(new ApiError("invalid project token", 401, "INVALID_TOKEN")).title).toContain(
      "令牌",
    );
    expect(errorPresentation(new DOMException("timed out", "TimeoutError")).title).toBe("请求超时");
    expect(errorPresentation(new TypeError("failed")).title).toBe("网络异常");
  });
});
