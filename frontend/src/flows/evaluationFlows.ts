import type { JsonRecord } from "../api/client";

const STORAGE_KEY = "evalhub.task-flow.v1";
const BASE = Date.parse("2026-12-14T04:00:00.000Z");

export type FlowStep = {
  id: string;
  name: string;
  skill: string;
  kind: "llm" | "tool";
  usesModel: boolean;
  usesExternal: boolean;
  confirmBefore: boolean;
  summary: string;
};

export type EvaluationFlow = {
  id: string;
  name: string;
  source: string;
  summary: string;
  task: string;
  reply: string;
  steps: FlowStep[];
};

const CUSTOMS_COMPARABLE: EvaluationFlow = {
  id: "customs-comparable",
  name: "海关可比分析",
  source: "海关测评 demo 的七步分析图",
  summary: "需求输入到报告生成。行业分类、硬性筛选和定量精筛之后各有一次用户确认。",
  task: "为示例企业「沪关可比A」寻找转让定价可比公司，并生成分析报告。",
  reply: "已完成可比分析示例：行业分类后经确认进入筛选，定量精筛后再做定性优选，最后生成报告。此回复不是模型结果。",
  steps: [
    step("input", "需求输入", "input_parsing", "llm", true, false, false, "抽出企业名称和业务描述。"),
    step("profile", "企业画像", "enterprise_profile", "llm", true, true, false, "结合工商与财务资料形成画像。"),
    step("classification", "行业分类", "classification_match", "llm", true, false, false, "匹配 SIC 行业编码。"),
    step("screening", "硬性筛选", "screening", "tool", false, true, true, "按行业、财务和独立性过滤。"),
    step("scoring", "定量精筛", "scoring", "tool", false, false, true, "按多维相似度排序候选企业。"),
    step("qualitative", "定性优选", "assistant_filter_dialogue", "llm", true, false, true, "人工审核，并可使用助手说明取舍。"),
    step("report", "报告生成", "report_generation", "llm", true, false, false, "写出分析报告和定价说明。"),
  ],
};

const CUSTOMS_FILE_PARSING: EvaluationFlow = {
  id: "customs-file-parsing",
  name: "附件解析对比",
  source: "海关测评 demo 的附件解析评测",
  summary: "同一份附件在改动前后各解析一次，比较画像字段是否变化。",
  task: "解析示例附件，对比改动前后抽出的营收、利润和资产字段。",
  reply: "附件解析示例已写出对比摘要。字段差异只作示意，不是真实财报结论。",
  steps: [
    step("read", "读取附件", "file_parsing", "tool", false, false, false, "读入待解析文件。"),
    step("extract", "解析财报字段", "file_parsing", "llm", true, false, false, "抽出营收、利润和资产。"),
    step("profile", "汇总画像", "enterprise_profile", "tool", false, false, false, "整理成企业画像。"),
    step("compare", "写出对比摘要", "run_eval", "tool", false, false, false, "并排放出改动前后的字段。"),
  ],
};

export const EVALUATION_FLOWS: EvaluationFlow[] = [CUSTOMS_COMPARABLE, CUSTOMS_FILE_PARSING];

export function flowById(flows: EvaluationFlow[], id: string | null | undefined): EvaluationFlow {
  return flows.find((item) => item.id === id) ?? flows[0] ?? CUSTOMS_COMPARABLE;
}

export function readTaskFlowId(): string {
  return sessionStorage.getItem(STORAGE_KEY) || CUSTOMS_COMPARABLE.id;
}

export function writeTaskFlowId(id: string): void {
  sessionStorage.setItem(STORAGE_KEY, id);
}

export function traceFromFlow(flow: EvaluationFlow): JsonRecord {
  const pieces: { id: string; name: string; kind: string; summary: string }[] = [];
  for (const item of flow.steps) {
    if (item.confirmBefore) {
      pieces.push({ id: `confirm-${item.id}`, name: "用户确认", kind: "agent", summary: `确认后进入${item.name}` });
    }
    pieces.push({ id: item.id, name: item.name, kind: item.kind === "llm" ? "LLM" : "TOOL", summary: item.summary });
  }
  const timeline = [
    span("agent", null, "AGENT", flow.name, 0, pieces.length * 800, "OK", {
      output: { text: flow.reply },
    }),
    ...pieces.map((item, index) =>
      span(item.id, "agent", item.kind === "agent" ? "AGENT" : item.kind, item.name, 200 + index * 800, 640, "OK", {
        input: { step: item.name, note: item.summary },
        output: { text: item.summary },
      }),
    ),
  ];
  return {
    executionId: `example-${flow.id}`,
    status: "SUCCEEDED",
    finishReason: "COMPLETED",
    executionClass: "DETERMINISTIC_TEST_DOUBLE",
    reviewStatus: "UNREVIEWED_SYNTHETIC",
    workflowId: flow.id,
    example: {
      title: flow.name,
      task: flow.task,
      successDefinition: flow.summary,
      reply: flow.reply,
    },
    trace: { traceId: `example-${flow.id}`, schema: "CUSTOM", status: "OK", timeline },
    toolCalls: [],
    environment: { diff: {} },
    scores: [],
  };
}

function step(
  id: string,
  name: string,
  skill: string,
  kind: "llm" | "tool",
  usesModel: boolean,
  usesExternal: boolean,
  confirmBefore: boolean,
  summary: string,
): FlowStep {
  return { id, name, skill, kind, usesModel, usesExternal, confirmBefore, summary };
}

function span(
  spanId: string,
  parentSpanId: string | null,
  spanType: string,
  name: string,
  offsetMs: number,
  durationMs: number,
  status: string,
  attributes: JsonRecord,
): JsonRecord {
  return {
    spanId,
    parentSpanId,
    spanType,
    name,
    status,
    startedAt: new Date(BASE + offsetMs).toISOString(),
    endedAt: new Date(BASE + offsetMs + durationMs).toISOString(),
    durationMs,
    attributes,
  };
}
