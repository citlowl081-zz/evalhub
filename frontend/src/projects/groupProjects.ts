import { platformLabel, projectPlatform } from "./platform";

export type ProjectCard = {
  id: string;
  name: string;
  category: string;
  createdAt?: string;
};

export type ProjectView = ProjectCard & {
  rawName: string;
  displayName: string;
  automated: boolean;
  optionLabel: string;
  searchText: string;
};

export function projectById(projects: ProjectCard[], id: string): ProjectCard | null {
  return projects.find((project) => project.id && project.id === id) ?? null;
}

const AUTOMATED_PROJECTS: { pattern: RegExp; label: string }[] = [
  { pattern: /^phase1b-e2e-/i, label: "Phase 1B E2E" },
  { pattern: /^phase2-rag-e2e-/i, label: "知识库 E2E" },
  { pattern: /^pytest-e2e-/i, label: "pytest E2E" },
  { pattern: /^rag-e2e$/i, label: "知识库 E2E" },
  { pattern: /^debug2?-/i, label: "调试" },
  { pattern: /^worker-judge-/i, label: "Judge 联调" },
  { pattern: /^agent-golden-path-/i, label: "Agent 示例" },
  { pattern: /^agent-demo-response-/i, label: "Agent Demo" },
  { pattern: /^ragas-probe-/i, label: "Ragas 探测" },
  { pattern: /^real-qwen-/i, label: "Qwen 验证" },
  { pattern: /^RAG-(?:base|mock|invalid)-/i, label: "知识库联调" },
  { pattern: /^phase4-smoke-/i, label: "Phase 4 冒烟" },
  { pattern: /^claim-(?:debug|fixed)-/i, label: "租约验证" },
  { pattern: /^concurrency-fixed-/i, label: "并发验证" },
  { pattern: /^score-recovery-/i, label: "评分恢复" },
  { pattern: /^redis-outage-/i, label: "Redis 恢复" },
  { pattern: /^worker-restart-/i, label: "Worker 重启" },
  { pattern: /^dispatch-crash-/i, label: "Dispatcher 恢复" },
  { pattern: /^cancel-/i, label: "取消验证" },
  { pattern: /^batch-compare-/i, label: "批次对比" },
  { pattern: /^codex-review-/i, label: "Codex 复核" },
  { pattern: /^wz-/i, label: "浏览器验收" },
  { pattern: /^Codex-/i, label: "Codex 验收" },
  { pattern: /^接管审查-/i, label: "接管审查" },
  { pattern: /^工作台联调$/, label: "工作台联调" },
  { pattern: /^demo-project$/i, label: "演示项目" },
];

export function projectViews(projects: ProjectCard[]): ProjectView[] {
  const views = projects.filter((project) => project.id).map(projectView).sort(compareProjectViews);
  const seen = new Map<string, number>();
  return views.map((view) => {
    const count = (seen.get(view.optionLabel) ?? 0) + 1;
    seen.set(view.optionLabel, count);
    if (count === 1) {
      return view;
    }
    const suffix = ` (${count})`;
    return {
      ...view,
      displayName: `${view.displayName}${suffix}`,
      optionLabel: `${view.optionLabel}${suffix}`,
    };
  });
}

export function visibleProjectViews(
  views: ProjectView[],
  options: { showAutomated: boolean; query: string; selectedId: string | null },
): ProjectView[] {
  const needle = options.query.trim().toLocaleLowerCase();
  return views.filter((view) => {
    if (needle) {
      return view.searchText.toLocaleLowerCase().includes(needle);
    }
    return !view.automated || options.showAutomated || view.id === options.selectedId;
  });
}

function projectView(project: ProjectCard): ProjectView {
  const rawName = project.name;
  const automated = AUTOMATED_PROJECTS.find((item) => item.pattern.test(rawName));
  if (automated) {
    const stamp = compactTime(project.createdAt);
    const displayName = stamp ? `${automated.label} · ${stamp}` : automated.label;
    return {
      ...project,
      rawName,
      displayName,
      automated: true,
      optionLabel: displayName,
      searchText: `${displayName} ${rawName} ${project.category}`,
    };
  }
  const displayName = rawName.replace(/^RAG\s+/i, "").trim() || rawName;
  const categoryLabel = platformLabel(project.category);
  const optionLabel = displayName.startsWith(categoryLabel)
    ? displayName
    : `${categoryLabel} / ${displayName}`;
  return {
    ...project,
    rawName,
    displayName,
    automated: false,
    optionLabel,
    searchText: `${displayName} ${rawName} ${project.category} ${categoryLabel}`,
  };
}

function compareProjectViews(left: ProjectView, right: ProjectView): number {
  if (left.automated !== right.automated) {
    return Number(left.automated) - Number(right.automated);
  }
  if (!left.automated) {
    const leftPlatform = projectPlatform(left.category) ? 0 : 1;
    const rightPlatform = projectPlatform(right.category) ? 0 : 1;
    if (leftPlatform !== rightPlatform) {
      return leftPlatform - rightPlatform;
    }
  }
  const time = compactTimeValue(right.createdAt) - compactTimeValue(left.createdAt);
  return time || left.displayName.localeCompare(right.displayName, "zh-CN");
}

function compactTime(value?: string): string {
  const timestamp = compactTimeValue(value);
  if (!Number.isFinite(timestamp)) {
    return "";
  }
  const date = new Date(timestamp);
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function compactTimeValue(value?: string): number {
  if (!value) {
    return Number.NEGATIVE_INFINITY;
  }
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : Number.NEGATIVE_INFINITY;
}

export function groupProjects(projects: ProjectCard[]): { category: string; projects: ProjectCard[] }[] {
  const groups = new Map<string, ProjectCard[]>();
  for (const project of projects) {
    const category = project.category || "未分类";
    const list = groups.get(category) ?? [];
    list.push(project);
    groups.set(category, list);
  }
  return [...groups.entries()].map(([category, items]) => ({ category, projects: items }));
}
