import type { ProjectPlatform } from "../projects/platform";

export type SidebarItem = { key: string; label: string };
export type SidebarGroup = { label: string; items: SidebarItem[] };

const workbench: SidebarGroup = {
  label: "工作台",
  items: [
    { key: "/", label: "项目总览" },
    { key: "/runs", label: "测评流水线" },
  ],
};

const configuration: SidebarGroup = {
  label: "评测配置",
  items: [
    { key: "/datasets", label: "数据集" },
    { key: "/targets", label: "被测系统" },
    { key: "/benchmarks", label: "评测方案" },
    { key: "/evaluators", label: "评测指标" },
    { key: "/models", label: "模型配置" },
    { key: "/standards", label: "提示词管理" },
  ],
};

const agentAnalysis: SidebarGroup = {
  label: "评测分析",
  items: [
    { key: "/reports", label: "评测报告" },
    { key: "/trace-records", label: "Trace 记录" },
    { key: "/experiments", label: "实验对比" },
  ],
};

const ragAnalysis: SidebarGroup = {
  label: "评测分析",
  items: [
    { key: "/trace-records", label: "Trace 记录" },
    { key: "/experiments", label: "实验对比" },
  ],
};

export function sidebarFor(platform: ProjectPlatform | null): SidebarGroup[] {
  return [workbench, configuration, platform === "RAG" ? ragAnalysis : agentAnalysis];
}

export function selectedNavKey(pathname: string, platform: ProjectPlatform | null): string {
  if (platform === "RAG" && (pathname.startsWith("/reports") || pathname.startsWith("/runs"))) {
    return "/runs";
  }
  if (pathname.startsWith("/reports")) {
    return "/reports";
  }
  if (pathname.startsWith("/runs")) {
    return "/runs";
  }
  if (pathname.startsWith("/trace-records") || pathname.startsWith("/traces")) {
    return "/trace-records";
  }
  const match = sidebarFor(platform)
    .flatMap((group) => group.items)
    .find((item) => item.key === pathname);
  return match?.key ?? "/";
}
