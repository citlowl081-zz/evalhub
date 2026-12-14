export type ScorePromptId = "rubric" | "correctness" | "completeness" | "custom";

export type ScorePrompt = {
  id: ScorePromptId;
  name: string;
  summary: string;
  template: string;
};

export const SCORE_PLACEHOLDERS = ["input", "expected", "output"] as const;

export const SCORE_RESPONSE_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["score", "reason"],
  properties: {
    score: { type: "number", minimum: 0, maximum: 1 },
    reason: { type: "string" },
  },
};

export const SCORE_PROMPTS: ScorePrompt[] = [
  {
    id: "rubric",
    name: "综合符合度",
    summary: "对照任务、标准答案和实际输出，给出 0 到 1 的总分。",
    template: [
      "你是评测评分员。只根据给定材料打分，不要补充材料里没有的事实。",
      "比较任务输入、标准答案和实际输出，判断实际输出在多大程度上完成了任务。",
      "分数使用 0 到 1：1 表示完全符合，0 表示完全不符合。理由只写判断依据。",
      "只返回一个 JSON 对象，字段是 score 和 reason。缺少依据时不要编造分数。",
      "",
      "任务输入：",
      "{input}",
      "",
      "标准答案：",
      "{expected}",
      "",
      "实际输出：",
      "{output}",
    ].join("\n"),
  },
  {
    id: "correctness",
    name: "答案正确性",
    summary: "只看结论和事实是否与标准答案一致，不因文采加减分。",
    template: [
      "你是评测评分员。只判断实际输出的结论和事实是否与标准答案一致。",
      "表达方式不同但事实相同，应视为正确。标准答案没有要求的额外内容，只要不矛盾就不扣分。",
      "与标准答案矛盾、缺少关键结论或无法判断时降低分数。分数使用 0 到 1。",
      "只返回一个 JSON 对象，字段是 score 和 reason。理由引用材料中的差异，不要把缺失写成 0 分以外的默认值。",
      "",
      "任务输入：",
      "{input}",
      "",
      "标准答案：",
      "{expected}",
      "",
      "实际输出：",
      "{output}",
    ].join("\n"),
  },
  {
    id: "completeness",
    name: "回答完整性",
    summary: "看标准答案中的要点是否都被实际输出覆盖。",
    template: [
      "你是评测评分员。只判断实际输出覆盖了标准答案中的多少要点。",
      "先按标准答案拆出必须回答的要点，再看实际输出是否逐条覆盖。无关的额外内容不额外加分。",
      "分数使用 0 到 1，按覆盖比例取值。理由列出已覆盖和未覆盖的要点。",
      "只返回一个 JSON 对象，字段是 score 和 reason。材料不足以判断时在 reason 里说明，不要猜一个分数。",
      "",
      "任务输入：",
      "{input}",
      "",
      "标准答案：",
      "{expected}",
      "",
      "实际输出：",
      "{output}",
    ].join("\n"),
  },
  {
    id: "custom",
    name: "自定义",
    summary: "自己写提示词。评分器只会替换 {input}、{expected}、{output}。",
    template: "",
  },
];

export function scorePromptById(id: ScorePromptId): ScorePrompt {
  return SCORE_PROMPTS.find((item) => item.id === id) ?? SCORE_PROMPTS[0];
}

export function scorePromptLabel(template: string): string {
  const match = SCORE_PROMPTS.find((item) => item.template && item.template === template);
  return match?.name ?? "自定义提示词";
}

export function promptProblems(template: string): string | null {
  const value = template.trim();
  if (!value) {
    return "请填写评分提示词";
  }
  const names = [...value.matchAll(/\{([^{}]+)\}/g)].map((item) => item[1].trim());
  const unknown = names.find((name) => !SCORE_PLACEHOLDERS.includes(name as (typeof SCORE_PLACEHOLDERS)[number]));
  if (unknown) {
    return `不能使用 {${unknown}}。评分时只会填入 {input}、{expected}、{output}`;
  }
  const missing = SCORE_PLACEHOLDERS.filter((name) => !names.includes(name));
  if (missing.length > 0) {
    return `提示词需要包含 ${missing.map((name) => `{${name}}`).join("、")}，分别对应任务输入、标准答案和实际输出`;
  }
  return null;
}
