import { latestProviderVersions, laneOf, type ScoringLane } from "./scoringLanes";

export type PromptStandard = {
  id?: unknown;
  name?: unknown;
  caseType?: unknown;
  standard?: unknown;
  promptTemplate?: unknown;
};

export type ScoringModelRef = {
  providerId?: unknown;
  version?: unknown;
  name?: unknown;
  modelId?: unknown;
  caseType?: unknown;
  active?: unknown;
  purpose?: unknown;
};

export type PromptAssignment = {
  lane: ScoringLane;
  label: string;
  projectId: string;
  modelName: string;
  modelId: string;
  standard: PromptStandard | null;
  extras: PromptStandard[];
};

export const PROMPT_SYSTEMS: { value: ScoringLane; label: string }[] = [
  { value: "RAG", label: "知识库" },
  { value: "LLM", label: "通用 LLM" },
  { value: "AGENT", label: "Agent" },
];

export function promptAssignments(
  projectId: string,
  standards: PromptStandard[],
  providers: ScoringModelRef[],
): PromptAssignment[] {
  return PROMPT_SYSTEMS.map((system) => {
    const matched = standards
      .filter((item) => laneOf(item.caseType) === system.value)
      .sort((left, right) => String(left.name ?? "").localeCompare(String(right.name ?? ""), "zh-CN") ||
        String(left.id ?? "").localeCompare(String(right.id ?? ""), "en"));
    const versions = latestProviderVersions(
      providers.filter(
        (item) => String(item.purpose ?? "JUDGE") === "JUDGE" && laneOf(item.caseType) === system.value,
      ),
    );
    const active = versions.find((item) => item.active === true);
    return {
      lane: system.value,
      label: system.label,
      projectId,
      modelName: active ? String(active.name ?? "") || "未命名" : "",
      modelId: active ? String(active.modelId ?? "") : "",
      standard: matched.length === 1 ? matched[0] : null,
      extras: matched.length > 1 ? matched : [],
    };
  });
}

export function scoringModelLabel(row: Pick<PromptAssignment, "modelName" | "modelId">): string {
  if (!row.modelName && !row.modelId) {
    return "未设置";
  }
  return row.modelId ? `${row.modelName}（${row.modelId}）` : row.modelName;
}
