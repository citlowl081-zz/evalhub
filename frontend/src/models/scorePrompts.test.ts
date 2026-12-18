import { describe, expect, it } from "vitest";
import { SCORE_PROMPTS, promptProblems, promptsForLane, scorePromptLabel } from "./scorePrompts";

describe("scoring prompt standards", () => {
  it("keeps built-in prompts on the placeholders the rubric judge fills", () => {
    for (const prompt of SCORE_PROMPTS.filter((item) => item.id !== "custom")) {
      expect(promptProblems(prompt.template)).toBeNull();
      expect(prompt.template).toContain("score");
      expect(prompt.template).toContain("reason");
      expect(prompt.template).not.toContain("{answer}");
    }
  });

  it("rejects a prompt the runner cannot fill", () => {
    expect(promptProblems("answer={answer}")).toContain("{answer}");
    expect(promptProblems("只看输出 {output}")).toContain("{input}");
    expect(promptProblems("   ")).toBe("请填写评分提示词");
  });

  it("rejects braces Python str.format cannot fill and accepts escaped ones", () => {
    const fields = "\n{input}\n{expected}\n{output}";
    for (const stray of ["为空（null 或 {}）", "第 {0} 项", "单个 { 括号", "单个 } 括号", "{ input }"]) {
      expect(promptProblems(stray + fields)).not.toBeNull();
    }
    expect(promptProblems('返回 {{"score": 1}}，空答案写作 {{}}' + fields)).toBeNull();
  });

  it("names a saved prompt when it matches a standard", () => {
    const rubric = SCORE_PROMPTS[0];
    expect(scorePromptLabel(rubric.template)).toBe("综合符合度");
    const rag = SCORE_PROMPTS.find((item) => item.id === "rag");
    expect(scorePromptLabel(rag?.template ?? "")).toBe("知识库问答");
    expect(rag?.template).toContain("知识库问答");
    const customs = SCORE_PROMPTS.find((item) => item.id === "customs");
    expect(scorePromptLabel(customs?.template ?? "")).toBe("海关可比分析");
    expect(customs?.template).toContain("不必和标准答案的行业名称、编码或关键词逐字相同");
    expect(customs?.template).toContain("相近行业类别不要因此把分数压到中间");
    expect(scorePromptLabel("自定义\n{input}\n{expected}\n{output}")).toBe("自定义提示词");
    expect(promptsForLane("RAG").map((item) => item.id)).not.toContain("customs");
    expect(promptsForLane("RAG").map((item) => item.id)).toContain("rag");
    expect(promptsForLane("AGENT").map((item) => item.id)).not.toContain("rag");
  });
});
