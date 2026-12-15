import { describe, expect, it } from "vitest";
import { SCORE_PROMPTS, promptProblems, scorePromptLabel } from "./scorePrompts";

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

  it("names a saved prompt when it matches a standard", () => {
    const rubric = SCORE_PROMPTS[0];
    expect(scorePromptLabel(rubric.template)).toBe("综合符合度");
    expect(scorePromptLabel(SCORE_PROMPTS.find((item) => item.id === "customs")?.template ?? "")).toBe(
      "海关可比分析",
    );
    expect(scorePromptLabel("自定义\n{input}\n{expected}\n{output}")).toBe("自定义提示词");
  });
});
