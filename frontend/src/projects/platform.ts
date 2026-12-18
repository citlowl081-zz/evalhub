export type ProjectPlatform = "AGENT" | "RAG" | "LLM";

export const PROJECT_PLATFORMS: { value: ProjectPlatform; label: string; detail: string }[] = [
  {
    value: "AGENT",
    label: "Agent",
    detail: "评智能体的回答、工具和轨迹。被测系统没采集到的部分会写明。",
  },
  {
    value: "RAG",
    label: "知识库",
    detail: "评检索和生成。创建测评时选择只评检索、只评生成，或检索加生成。",
  },
  {
    value: "LLM",
    label: "通用 LLM",
    detail: "只评最终回答。不使用工具调用、轨迹或检索指标。",
  },
];

export function projectPlatform(category: string | null | undefined): ProjectPlatform | null {
  const value = (category ?? "").trim();
  const upper = value.toUpperCase();
  if (upper === "AGENT" || upper === "AGENT DEMO") {
    return "AGENT";
  }
  if (upper === "RAG") {
    return "RAG";
  }
  if (upper === "LLM") {
    return "LLM";
  }
  if (value === "海关") {
    return "AGENT";
  }
  if (value === "电气") {
    return "RAG";
  }
  return PROJECT_PLATFORMS.find((item) => item.label === value)?.value ?? null;
}

export function platformLabel(category: string | null | undefined): string {
  const platform = projectPlatform(category);
  return PROJECT_PLATFORMS.find((item) => item.value === platform)?.label ?? (category?.trim() || "未分类");
}

export function platformCreateLabel(platform: ProjectPlatform | null): string {
  if (platform === "AGENT") {
    return "创建 Agent 测评";
  }
  if (platform === "RAG") {
    return "创建知识库测评";
  }
  if (platform === "LLM") {
    return "创建通用 LLM 测评";
  }
  return "创建测评";
}

export function platformDetail(platform: ProjectPlatform): string {
  return PROJECT_PLATFORMS.find((item) => item.value === platform)?.detail ?? "";
}
