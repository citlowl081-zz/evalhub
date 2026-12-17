import type { ScoringLane } from "./scoringLanes";

export type ScorePromptId =
  | "rubric"
  | "correctness"
  | "completeness"
  | "reference_free"
  | "rag"
  | "customs"
  | "custom";

export type ScorePrompt = {
  id: ScorePromptId;
  name: string;
  summary: string;
  standard: string;
  template: string;
  lanes?: ScoringLane[];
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
    standard: "1 表示完全符合，0 表示完全不符合。材料不够时不要编成 0 分。",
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
    standard: "事实相同即算对。与标准答案矛盾或缺少关键结论才降分。",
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
    standard: "按标准答案要点的覆盖比例给 0 到 1。无关的额外内容不加分。",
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
    id: "reference_free",
    name: "回答质量（无标准答案）",
    summary: "没有标准答案时，只看问题和回答本身：是否切题、准确、完整、可执行。",
    standard: "切题、无明显错误、要点齐全且能直接指导操作时接近 1。答非所问或有明显错误时接近 0。",
    template: [
      "你是评测评分员。只根据下面的材料打分，不要补充材料里没有的事实。",
      "标准答案可能为空（null 或 {{}}）。为空时不要因为缺少标准答案扣分，只根据任务输入判断实际输出的质量；不为空时把它当作参考。",
      "按这几方面判断：是否回答了所问的问题；事实和规定有没有明显错误；关键要点是否齐全；是否清楚、能直接指导下一步。",
      "回答只是在追问或索要资料时，判断这样追问对这个问题是否合理，合理时不要给 0 分。",
      "分数使用 0 到 1。只返回一个 JSON 对象，字段是 score 和 reason。reason 用中文，写清扣分原因。",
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
    id: "rag",
    name: "知识库问答",
    lanes: ["RAG"],
    summary: "看回答是否切题、是否和标准答案一致。没有标准答案时只看回答本身，不打 0 分。",
    standard: "回答切题、关键事实和标准答案一致、没有编造时接近 1。答非所问、和标准答案矛盾或编造规定时接近 0。标准答案为空时不要打 0 分。",
    template: [
      "你是评测评分员。这是一次知识库问答。只根据下面的材料打分，不要补充材料里没有的事实。",
      "任务输入是用户的问题。标准答案可能为空（null 或 {{}}）。实际输出是知识库给出的回答。",
      "标准答案为空时，只判断回答是否切题、是否清楚、有没有明显编造；不要因为缺少标准答案打 0 分。",
      "标准答案不为空时，核对回答里的结论、数值、条款和步骤是否与标准答案一致。表达不同但事实相同算对。标准答案没有要求的额外内容，只要不矛盾就不扣分。",
      "分数使用 0 到 1。只返回一个 JSON 对象，字段是 score 和 reason。reason 用中文，写清扣分原因。材料不足以判断时在 reason 里说明，不要猜一个分数。",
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
    id: "customs",
    name: "海关可比分析",
    lanes: ["AGENT"],
    summary: "按报告正文和结论核对画像、财务、分类和报告要点。可比企业的行业类别按方向判断，不必逐字相同。名单不在材料里时不打 0 分。",
    standard: "画像和财务关键字段一致、可比企业的行业方向正确、报告要点齐全时接近 1。同一大类或相近业务不算分类错误。企业认错、财务大面积矛盾，或把明确排除的行业当成可比时接近 0。名单不在报告里时不打 0 分。某一项没有材料时不要编成 0 分。",
    template: [
      "你是转让定价评测评分员。只根据下面三份材料打分，不要补充材料里没有的事实，也不要自己去筛可比公司。",
      "这是海关可比分析的一次结果。任务输入是企业、货物和附件说明，附件正文已经省略，不参与打分。标准答案是这条链路应核对的结果。实际输出只有两段文字：answer 是结论，report 是去掉样式后的报告正文。企业名单、各阶段结构化结果和工具调用不在实际输出里，不要因为它们没出现而扣分。",
      "按这些环节核对，只评报告正文和结论里写出来的内容：",
      "1. 企业画像：企业名称、统一社会信用代码、注册地址、成立时间、注册资本、人数是否与标准答案里的画像一致。",
      "2. 财务：对照标准答案各年度的营业收入、营业成本、净利润、资产总额和负债总额。年份必须对应。金额允许四舍五入到元，数量级或年度错了算实质不符。",
      "3. 关联交易：关联方名称、角色和销售占比。占比允许很小的舍入差。",
      "4. 行业分类：可比企业的行业类别按方向判断，不必和标准答案的行业名称、编码或关键词逐字相同。同一大类、上下位行业、相近业务或关键词有重叠，都算方向正确。只有落在标准答案明确排除的行业，或业务完全不相干，才算分类不符。",
      "5. 可比公司：报告或结论里如果点名了留下的企业，核对这些名称是否符合标准答案。留下或排除的企业类型同样按方向看，相近类别不要因为叫法不同就判错。没有点名、也没有名单时，这一项不打分，在理由里写明名单不在本次材料里，不要写成 0 分。",
      "6. 报告：标准答案要求写到的部分应出现在报告或结论里，包括企业基本情况、功能风险、可比公司、转让定价方法和结论。含义到了即可，不要因为没用同样的词而扣分；缺了一块应写的内容再降低完整性。",
      "分数使用 0 到 1。画像和财务关键字段一致、可比企业的行业方向正确、报告要点齐全时接近 1。相近行业类别不要因此把分数压到中间。身份正确但财务有实质错误时取中间。企业认错、财务大面积矛盾，或把明确排除的行业当成可比时接近 0。某一项材料不足以判断时，不要把缺失编成 0 分，在理由里写缺什么。",
      "只返回一个 JSON 对象，字段是 score 和 reason。reason 用中文，按上面的顺序写差异，不要复述整份材料。",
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
    summary: "自己写提示词和标准。评分器只会替换 {input}、{expected}、{output}。",
    standard: "",
    template: "",
  },
];

export function promptsForLane(lane: ScoringLane | null): ScorePrompt[] {
  return SCORE_PROMPTS.filter((item) => lane == null || item.lanes == null || item.lanes.includes(lane));
}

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
  const names = placeholderNames(value);
  if (names == null || names.some((name) => !name || /^\d+$/.test(name))) {
    return "提示词里的大括号只能用于 {input}、{expected}、{output}；其他大括号要写成 {{ 和 }}";
  }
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

// Mirrors Python str.format, which the rubric judge uses to fill the template.
function placeholderNames(value: string): string[] | null {
  const names: string[] = [];
  let index = 0;
  while (index < value.length) {
    const char = value[index];
    const next = value[index + 1];
    if ((char === "{" && next === "{") || (char === "}" && next === "}")) {
      index += 2;
    } else if (char === "}") {
      return null;
    } else if (char === "{") {
      const end = value.indexOf("}", index + 1);
      const name = end < 0 ? null : value.slice(index + 1, end);
      if (name == null || name.includes("{")) {
        return null;
      }
      names.push(name);
      index = end + 1;
    } else {
      index += 1;
    }
  }
  return names;
}
