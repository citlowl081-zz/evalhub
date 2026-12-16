export const DATASET_CATEGORIES = [
  { kind: "GOLDEN", label: "黄金集" },
  { kind: "CANDIDATE", label: "候选集" },
  { kind: "CUSTOM", label: "自定义" },
  { kind: "DEMO", label: "演示集" },
  { kind: "REGRESSION", label: "回归集" },
  { kind: "FAILURE", label: "失败集" },
  { kind: "PUBLIC", label: "公开集" },
] as const;

export const TASK_TYPES = [
  { value: "RAG", label: "知识库" },
  { value: "AGENT", label: "Agent" },
  { value: "LLM", label: "通用 LLM" },
] as const;

export type DatasetLane = (typeof TASK_TYPES)[number]["value"];

export const DATASET_LANES: { kind: DatasetLane; label: string; summary: string }[] = [
  { kind: "RAG", label: "知识库", summary: "知识库检索和回答数据。" },
  { kind: "AGENT", label: "Agent", summary: "需要工具或终态的任务数据。" },
  { kind: "LLM", label: "通用 LLM", summary: "直接问答，不依赖检索或工具。" },
];

export function datasetLane(kind: string): DatasetLane | null {
  const trimmed = kind.trim();
  const upper = trimmed.toUpperCase();
  if (upper === "RAG" || upper === "AGENT" || upper === "LLM") {
    return upper;
  }
  const byLabel = DATASET_LANES.find((item) => item.label === trimmed);
  return byLabel?.kind ?? null;
}

export const PARSEABLE_FORMATS = ["json", "jsonl", "csv", "zip"] as const;

export type DatasetListItem = {
  id: string;
  name: string;
  kind: string;
  description: string;
  caseCount: number;
  dataType?: string;
  caseType?: string;
  caseTypes?: string[];
};

export function datasetTaskLane(
  item: Pick<DatasetListItem, "kind" | "caseType" | "caseTypes">,
): DatasetLane | null {
  if (Array.isArray(item.caseTypes)) {
    if (item.caseTypes.length === 0) {
      return null;
    }
    const lanes = item.caseTypes.map(datasetLane);
    const first = lanes[0] ?? null;
    return first && lanes.every((lane) => lane === first) ? first : null;
  }
  if (item.caseType) {
    const lane = datasetLane(item.caseType);
    if (lane) {
      return lane;
    }
  }
  return datasetLane(item.kind);
}

export function folderShape(names: string[]): { label: string; parseable: boolean } {
  const files = names.map((name) => name.replace(/\\/g, "/").toLowerCase()).filter((name) => name && !name.endsWith("/"));
  if (files.some((name) => name === "manifest.json" || name.endsWith("/manifest.json"))) {
    return { label: "海关用例（manifest.json）", parseable: true };
  }
  if (files.some((name) => name === "case.json" || name.endsWith("/case.json"))) {
    const pdf = files.some((name) => name.endsWith(".pdf"));
    return { label: pdf ? "海关用例（case.json 和 PDF）" : "海关用例（case.json）", parseable: true };
  }
  const kinds = [
    files.some((name) => name.endsWith(".json")) ? "JSON" : "",
    files.some((name) => name.endsWith(".jsonl")) ? "JSONL" : "",
    files.some((name) => name.endsWith(".csv")) ? "CSV" : "",
  ].filter(Boolean);
  if (kinds.length === 0) {
    return { label: "没有可解析的 JSON、JSONL 或 CSV", parseable: false };
  }
  const pdf = files.some((name) => name.endsWith(".pdf"));
  return { label: `${kinds.join("、")}${pdf ? "，另有 PDF 附件" : ""}`, parseable: true };
}

export type DatasetGroup = {
  key: string;
  label: string;
  datasets: DatasetListItem[];
};

export function categoryOf(kind: string): { key: string; label: string } {
  const lane = datasetLane(kind);
  if (lane) {
    return { key: lane, label: DATASET_LANES.find((item) => item.kind === lane)?.label ?? lane };
  }
  const trimmed = kind.trim();
  const preset = DATASET_CATEGORIES.find(
    (item) => item.kind === trimmed.toUpperCase() || item.label === trimmed,
  );
  if (preset) {
    return { key: preset.kind, label: preset.label };
  }
  if (!trimmed) {
    return { key: "UNSET", label: "未分类" };
  }
  return { key: trimmed, label: trimmed };
}

export function kindForCategory(input: string): string {
  const trimmed = input.trim();
  const preset = DATASET_CATEGORIES.find(
    (item) => item.label === trimmed || item.kind === trimmed.toUpperCase(),
  );
  return (preset?.kind ?? trimmed).slice(0, 32);
}

export function normalizedSourceKind(value: string | undefined, fallback = "CUSTOM"): string {
  const trimmed = (value ?? "").trim();
  return trimmed ? kindForCategory(trimmed) : fallback;
}

export function sourceKindOptions(current?: string): { value: string; label: string }[] {
  const selected = normalizedSourceKind(current);
  const options: { value: string; label: string }[] = DATASET_CATEGORIES.map((item) => ({
    value: item.kind,
    label: item.label,
  }));
  if (!options.some((item) => item.value === selected)) {
    options.push({ value: selected, label: categoryOf(selected).label });
  }
  return options;
}

export function groupDatasets(items: DatasetListItem[]): DatasetGroup[] {
  const groups = new Map<string, DatasetGroup>();
  for (const item of items) {
    const category = categoryOf(item.kind);
    const current = groups.get(category.key) ?? { key: category.key, label: category.label, datasets: [] };
    current.datasets.push(item);
    groups.set(category.key, current);
  }
  const presetOrder = DATASET_CATEGORIES.map((item) => item.kind);
  return [...groups.values()].sort((left, right) => rank(left.key, presetOrder) - rank(right.key, presetOrder) || left.label.localeCompare(right.label, "zh"));
}

function rank(key: string, presetOrder: readonly string[]): number {
  if (key === "UNSET") {
    return 10_000;
  }
  const index = presetOrder.indexOf(key);
  return index === -1 ? 1_000 : index;
}

export function parseFormatList(raw: string): string[] {
  const seen = new Set<string>();
  const formats: string[] = [];
  for (const part of raw.split(/[,，\s]+/)) {
    const format = part.trim().toLowerCase().replace(/^\.+/, "");
    if (!format || seen.has(format) || !/^[a-z0-9]{1,16}$/.test(format)) {
      continue;
    }
    seen.add(format);
    formats.push(format);
  }
  return formats;
}

export function acceptAttribute(formats: string[]): string {
  return formats.map((item) => `.${item}`).join(",");
}

export function fileDecision(
  filename: string,
  formats: string[],
): { ok: true; extension: string } | { ok: false; reason: string } {
  if (formats.length === 0) {
    return { ok: false, reason: "请先写上要接收的文件格式" };
  }
  const extension = filename.includes(".") ? (filename.split(".").pop()?.trim().toLowerCase() ?? "") : "";
  if (!extension) {
    return { ok: false, reason: "文件需要带扩展名" };
  }
  if (!formats.includes(extension)) {
    return { ok: false, reason: `当前只接收 ${formats.join("、")}` };
  }
  if (!PARSEABLE_FORMATS.includes(extension as (typeof PARSEABLE_FORMATS)[number])) {
    return { ok: false, reason: "平台目前只解析 JSON、JSONL、CSV，以及包含用例的 ZIP 或文件夹" };
  }
  return { ok: true, extension };
}
