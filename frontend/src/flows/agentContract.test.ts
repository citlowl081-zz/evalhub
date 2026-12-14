import { describe, expect, it } from "vitest";
import { contractBlockers, contractFromCase, scoreFieldSummary, sentInputSummary } from "./agentContract";

const agentCase = {
  caseKey: "agent-1",
  caseType: "AGENT",
  evaluationFieldNames: ["profile", "report"],
  targetInput: {
    query: "寻找可比公司",
    messages: [{ role: "user", content: "寻找可比公司" }],
    options: { companyName: "示例企业", auditReport: { filename: "报告.pdf", attached: true, contentBase64: "AAAA" } },
  },
};

describe("agent contract", () => {
  it("describes what is sent and what is only scored", () => {
    const sample = contractFromCase(agentCase);
    expect(sample.hasQuery).toBe(true);
    expect(sample.hasMessages).toBe(true);
    expect(sample.fieldNames).toEqual(["companyName"]);
    expect(sample.hasAttachment).toBe(true);
    expect(JSON.stringify(sample)).not.toContain("AAAA");
    expect(sentInputSummary([sample])).toEqual(["问题文本", "多轮消息", "companyName", "附件"]);
    expect(scoreFieldSummary([sample])).toEqual(["profile", "report"]);
  });

  it("blocks a contract the samples cannot satisfy", () => {
    const queryOnly = contractFromCase({
      caseKey: "rag-1",
      caseType: "RAG",
      evaluationFieldNames: [],
      targetInput: { query: "什么是可比分析" },
    });
    expect(contractBlockers({ input: "messages", output: "text" }, [queryOnly])[0]).toContain("多轮消息");
    expect(contractBlockers({ input: "fields", output: "tools" }, [queryOnly]).join(" ")).toContain("AGENT");
    expect(contractBlockers({ input: "query", output: "fields" }, [queryOnly])[0]).toContain("评分字段");
    expect(contractBlockers({ input: "query", output: "text" }, [queryOnly])).toEqual([]);
  });
});
