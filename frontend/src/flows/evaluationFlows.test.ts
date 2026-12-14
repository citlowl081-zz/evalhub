import { describe, expect, it } from "vitest";
import { EVALUATION_FLOWS, flowById, traceFromFlow } from "./evaluationFlows";
import { rowsFromTrace } from "../components/traceRows";

describe("evaluation task flows", () => {
  it("builds the customs comparable trace from the configured steps", () => {
    const flow = flowById(EVALUATION_FLOWS, "customs-comparable");
    const names = rowsFromTrace(traceFromFlow(flow)).map((row) => row.name);

    expect(names).toEqual([
      "海关可比分析",
      "需求输入",
      "企业画像",
      "行业分类",
      "用户确认",
      "硬性筛选",
      "用户确认",
      "定量精筛",
      "用户确认",
      "定性优选",
      "报告生成",
    ]);
    expect(traceFromFlow(flow).scores).toEqual([]);
  });

  it("uses a different trace when the task flow changes", () => {
    const parsing = rowsFromTrace(traceFromFlow(flowById(EVALUATION_FLOWS, "customs-file-parsing"))).map((row) => row.name);
    expect(parsing).toEqual(["附件解析对比", "读取附件", "解析财报字段", "汇总画像", "写出对比摘要"]);
  });
});