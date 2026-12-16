import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, type JsonRecord } from "../api/client";
import { ExperimentsPage, chooseDefaultRunPair, runOptionDisplay } from "./ExperimentsPage";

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

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      username: "admin",
      token: "token",
      projectId: "project-1",
      projectName: "质量管理",
      category: "RAG",
    },
  }),
}));

function runRow(overrides: JsonRecord = {}): JsonRecord {
  return {
    id: "run-1",
    pipelineCode: "PL-0001",
    name: "运行 A",
    canonicalName: "知识库 · 知识库 A v1 · 检索评测",
    displayName: "PL-0001 · 知识库 · 知识库 A v1 · 检索评测",
    status: "COMPLETED",
    lane: "RAG",
    datasetName: "知识库题集",
    datasetVersion: 1,
    targetName: "知识库 A",
    targetDisplayName: "知识库 · 知识库 A",
    targetVersion: 1,
    totalTrials: 3,
    completedTrials: 3,
    failedTrials: 0,
    scoredCount: 3,
    averageScore: 0.8,
    createdAt: "2026-12-16T05:00:00+00:00",
    spec: {
      datasetVersionId: "dataset-v1",
      benchmarkVersionId: "benchmark-v1",
      targetVersionId: "target-a",
      evaluatorVersionIds: ["eval-v1"],
      judgeConfigVersionIds: [],
      ragMode: "END_TO_END",
    },
    ...overrides,
  };
}

function pageBoard(rows: JsonRecord[]) {
  return {
    data: rows,
    pagination: { page: 1, pageSize: 100, hasMore: false, total: rows.length },
    laneCounts: { ALL: rows.length },
    statusCounts: { COMPLETED: rows.length },
  };
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ExperimentsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("experiments page", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("explains how to continue when the project has no runs", async () => {
    vi.spyOn(api, "runBoard").mockResolvedValue(pageBoard([]));

    renderPage();

    expect(await screen.findByText("当前项目还没有评测任务")).toBeTruthy();
    expect(screen.getByRole("button", { name: "创建知识库测评" })).toBeTruthy();
  });

  it("auto selects the latest same-lane runs and explains why they cannot be compared", async () => {
    vi.spyOn(api, "runBoard").mockResolvedValue(
      pageBoard([
        runRow({
          id: "run-rag-2",
          pipelineCode: "PL-0003",
          name: "最新 RAG 运行",
          canonicalName: "知识库 · 质量管理 v2 · 生成评测",
          displayName: "PL-0003 · 知识库 · 质量管理 v2 · 生成评测",
          createdAt: "2026-12-16T05:20:00+00:00",
          spec: {
            datasetVersionId: "dataset-v2",
            benchmarkVersionId: "benchmark-v2",
            targetVersionId: "target-b",
            evaluatorVersionIds: ["eval-v2"],
            judgeConfigVersionIds: [],
            ragMode: "GENERATION_ONLY",
          },
        }),
        runRow({
          id: "run-rag-1",
          pipelineCode: "PL-0002",
          name: "上一个 RAG 运行",
          canonicalName: "知识库 · 质量管理 v1 · 检索评测",
          displayName: "PL-0002 · 知识库 · 质量管理 v1 · 检索评测",
          createdAt: "2026-12-16T05:10:00+00:00",
        }),
        runRow({
          id: "run-agent-1",
          pipelineCode: "PL-0001",
          name: "Agent 运行",
          lane: "AGENT",
          createdAt: "2026-12-16T04:00:00+00:00",
        }),
      ]),
    );
    const compare = vi.spyOn(api, "compareRuns").mockResolvedValue({
      comparable: false,
      allowedChanges: [],
      undeclaredChanges: ["dataset_version_id", "benchmark_version_id"],
      missingFactors: [],
      reason: "runs contain missing controls or undeclared changes",
      factors: [
        {
          factor: "dataset_version_id",
          left: "dataset-v1",
          right: "dataset-v2",
          status: "UNDECLARED_CHANGE",
          allowed: false,
          required: true,
        },
        {
          factor: "benchmark_version_id",
          left: "benchmark-v1",
          right: "benchmark-v2",
          status: "UNDECLARED_CHANGE",
          allowed: false,
          required: true,
        },
      ],
      leftMetrics: ["recall_at_k"],
      rightMetrics: ["recall_at_k"],
      verdict: {
        status: "INCOMPARABLE",
        label: "固定条件不可比",
        summary: "固定条件不一致，不能比较分数。",
        reasons: [],
      },
    });

    renderPage();

    expect(await screen.findByText("固定条件不可比")).toBeTruthy();
    await waitFor(() =>
      expect(compare).toHaveBeenCalledWith(
        "token",
        "project-1",
        "run-rag-1",
        "run-rag-2",
        expect.any(AbortSignal),
      ),
    );
    expect(screen.getAllByText(/知识库 · 质量管理 v2 · 生成评测/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/知识库 · 质量管理 v1 · 检索评测/).length).toBeGreaterThan(0);
    expect(screen.getByText("数据集版本")).toBeTruthy();
    expect(screen.getByText("评测方案版本")).toBeTruthy();
    expect(screen.getAllByText("未声明的变化").length).toBe(2);
  });

  it("shows per-metric differences when runs are comparable", async () => {
    vi.spyOn(api, "runBoard").mockResolvedValue(
      pageBoard([
        runRow({
          id: "run-b",
          pipelineCode: "PL-0002",
          name: "新版运行",
          targetName: "知识库 B",
          createdAt: "2026-12-16T05:10:00+00:00",
          spec: {
            datasetVersionId: "dataset-v1",
            benchmarkVersionId: "benchmark-v1",
            targetVersionId: "target-b",
            evaluatorVersionIds: ["eval-v1"],
            judgeConfigVersionIds: [],
            ragMode: "END_TO_END",
          },
        }),
        runRow({
          id: "run-a",
          pipelineCode: "PL-0001",
          name: "旧版运行",
          createdAt: "2026-12-16T05:00:00+00:00",
        }),
      ]),
    );
    vi.spyOn(api, "compareRuns").mockResolvedValue({
      comparable: true,
      allowedChanges: ["target_version_id"],
      undeclaredChanges: [],
      missingFactors: [],
      reason: "runs share required controls and differ only in declared variables",
      factors: [
        {
          factor: "dataset_version_id",
          left: "dataset-v1",
          right: "dataset-v1",
          status: "SAME",
          allowed: false,
          required: true,
        },
        {
          factor: "target_version_id",
          left: "target-a",
          right: "target-b",
          status: "ALLOWED_CHANGE",
          allowed: true,
          required: true,
        },
      ],
      leftMetrics: ["recall_at_k"],
      rightMetrics: ["recall_at_k"],
      verdict: {
        status: "IMPROVED",
        label: "整体改善",
        summary: "1 项指标变好，0 项指标变差。",
        reasons: [],
      },
    });
    vi.spyOn(api, "report").mockImplementation(async (_token, _projectId, runId) => {
      const value = runId === "run-a" ? 0.7 : 0.8;
      return {
        metricResults: [
          {
            trialId: `trial-${runId}`,
            trialIndex: 0,
            caseKey: "case-1",
            metricKey: "recall_at_k",
            status: "PASSED",
            value,
            normalized: value,
            ratio: null,
            reason: "",
          },
        ],
      };
    });
    vi.spyOn(api, "listJudgeScores").mockResolvedValue({ data: [] });

    renderPage();

    expect(await screen.findByText("逐项指标")).toBeTruthy();
    expect(screen.getByText("整体改善")).toBeTruthy();
    expect(screen.getAllByText("召回率").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/0\.700/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/0\.800/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/0\.100/).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "查看完整诊断" })).toBeTruthy();
    expect(screen.getByText("被测系统版本")).toBeTruthy();
  });

  it("prefers a same-configuration pair over newer mismatched runs", () => {
    const runs = [
      runRow({
        id: "new-mismatch",
        createdAt: "2026-12-16T05:20:00+00:00",
        spec: {
          datasetVersionId: "dataset-v2",
          benchmarkVersionId: "benchmark-v2",
          targetVersionId: "target-b",
          evaluatorVersionIds: ["eval-v2"],
          judgeConfigVersionIds: [],
          ragMode: "END_TO_END",
        },
      }),
      runRow({
        id: "same-new",
        createdAt: "2026-12-16T05:10:00+00:00",
        spec: {
          datasetVersionId: "dataset-v1",
          benchmarkVersionId: "benchmark-v1",
          targetVersionId: "target-a",
          evaluatorVersionIds: ["eval-v1"],
          judgeConfigVersionIds: [],
          ragMode: "END_TO_END",
        },
      }),
      runRow({
        id: "same-old",
        createdAt: "2026-12-16T05:00:00+00:00",
        spec: {
          datasetVersionId: "dataset-v1",
          benchmarkVersionId: "benchmark-v1",
          targetVersionId: "target-b",
          evaluatorVersionIds: ["eval-v1"],
          judgeConfigVersionIds: [],
          ragMode: "END_TO_END",
        },
      }),
    ];

    expect(chooseDefaultRunPair(runs, "RAG")).toEqual(["same-old", "same-new"]);
  });

  it("never pairs cancelled runs", () => {
    const runs = [
      runRow({ id: "cancelled", status: "CANCELLED", createdAt: "2026-12-16T05:20:00+00:00" }),
      runRow({ id: "completed-1", createdAt: "2026-12-16T05:10:00+00:00" }),
      runRow({ id: "completed-2", createdAt: "2026-12-16T05:00:00+00:00" }),
    ];

    const pair = chooseDefaultRunPair(runs, "RAG");
    expect(pair).not.toContain("cancelled");
    expect(pair).toEqual(["completed-2", "completed-1"]);
  });

  it("shortens long run selector labels while keeping the full title for hover", () => {
    const option = runOptionDisplay({
      id: "run-long",
      pipelineCode: "PL-0009",
      canonicalName:
        "PL-0009 · 知识库 · 质量管理 50题 V4 完整检索诊断 · 检索加生成评测",
      status: "COMPLETED",
    });

    expect(option.label.length).toBeLessThan(option.title.length);
    expect(option.label).toContain("PL-0009");
    expect(option.label.endsWith("· 已完成")).toBe(true);
    expect(option.title).toContain("检索加生成评测");
  });
});
