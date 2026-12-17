import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { DiagnosePanel } from "./DiagnosisReport";

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => undefined,
    removeListener: () => undefined,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false,
  }),
});

const getComputedStyle = window.getComputedStyle.bind(window);
Object.defineProperty(window, "getComputedStyle", {
  writable: true,
  value: (element: Element) => getComputedStyle(element),
});

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <DiagnosePanel projectId="project-1" token="token" runId="run-1" />
    </QueryClientProvider>,
  );
}

describe("diagnosis report", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("explains why a completed run has no quality score instead of leaving a blank page", async () => {
    vi.spyOn(api, "runDiagnosis").mockResolvedValue({
      status: "READY",
      run: {
        id: "run-1",
        pipelineCode: "PL-0003",
        displayName: "PL-0003 · 知识库 · 质量管理 v1 · 检索评测",
      },
      verdict: {
        status: "INSUFFICIENT_EVIDENCE",
        label: "质量指标不足",
        summary: "5 个用例已完成并保存 Trace，但召回率不适用。",
        reasons: [],
      },
      completeness: {
        totalTrials: 5,
        completedTrials: 5,
        withExecution: 5,
        withTrace: 5,
        traceCoverage: 1,
        spanCount: 35,
        evaluationCoverage: 1,
        issues: [],
      },
      metrics: [
        {
          metricKey: "recall_at_k",
          title: "召回率",
          direction: "HIGHER_IS_BETTER",
          value: null,
          status: "NOT_APPLICABLE",
          scope: "DOMAIN",
          validCount: 0,
          notApplicableCount: 5,
          dataMissingCount: 0,
        },
      ],
      findings: [
        {
          priority: "MEDIUM",
          title: "召回率不适用",
          detail: "缺少标准证据",
          evidence: ["no expected evidence"],
        },
      ],
      failureGroups: [],
      stability: {
        evidenceSufficient: false,
        reason: "每个用例只运行了 1 次。",
      },
      resources: [
        {
          key: "averageTargetLatencyMs",
          title: "平均目标延迟",
          value: 66.6,
          unit: "ms",
          collected: true,
        },
      ],
      recommendations: [
        {
          priority: "MEDIUM",
          action: "先补齐标准证据或金标，再判断质量。",
          reason: "全部质量指标均不适用。",
        },
      ],
      limitations: ["本次是单运行诊断，不含版本对比。"],
      comparison: null,
      markdown: "# 测评诊断报告",
    });

    renderPanel();

    expect(await screen.findByText("完整诊断")).toBeTruthy();
    expect(screen.getByText("质量指标不足")).toBeTruthy();
    expect(screen.getByText("召回率")).toBeTruthy();
    expect(screen.getAllByText("不适用").length).toBeGreaterThan(0);
    expect(screen.getByText("先补齐标准证据或金标，再判断质量。")).toBeTruthy();
    expect(screen.getByText("本次是单运行诊断，不含版本对比。")).toBeTruthy();
    expect(screen.getByRole("button", { name: /导出 JSON/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /导出 Markdown/ })).toBeTruthy();
  });
});
