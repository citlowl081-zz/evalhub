import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, type JsonRecord } from "../api/client";
import { ExperimentsPage, chooseDefaultRunPair } from "./ExperimentsPage";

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
    status: "COMPLETED",
    lane: "RAG",
    datasetName: "知识库题集",
    datasetVersion: 1,
    targetName: "知识库 A",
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
    expect(screen.getByRole("button", { name: "创建RAG测评" })).toBeTruthy();
  });

  it("auto selects the latest same-lane runs and explains why they cannot be compared", async () => {
    vi.spyOn(api, "runBoard").mockResolvedValue(
      pageBoard([
        runRow({
          id: "run-rag-2",
          pipelineCode: "PL-0003",
          name: "最新 RAG 运行",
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
    });

    renderPage();

    expect(await screen.findByText("两次运行不可比")).toBeTruthy();
    await waitFor(() =>
      expect(compare).toHaveBeenCalledWith(
        "token",
        "project-1",
        "run-rag-1",
        "run-rag-2",
        expect.any(AbortSignal),
      ),
    );
    expect(screen.getAllByText("最新 RAG 运行").length).toBeGreaterThan(0);
    expect(screen.getAllByText("上一个 RAG 运行").length).toBeGreaterThan(0);
    expect(screen.getByText("数据集版本不同")).toBeTruthy();
    expect(screen.getByText("评测方案不同")).toBeTruthy();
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
    });
    vi.spyOn(api, "report").mockImplementation(async (_token, _projectId, runId) => ({
      metrics:
        runId === "run-b"
          ? {
              recall_at_k: {
                metricKey: "recall_at_k",
                value: 0.8,
                validCount: 5,
                notApplicableCount: 0,
              },
            }
          : {
              recall_at_k: {
                metricKey: "recall_at_k",
                value: 0.7,
                validCount: 5,
                notApplicableCount: 0,
              },
            },
    }));
    vi.spyOn(api, "listTrials").mockResolvedValue({
      data: [],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 0 },
    });

    renderPage();

    expect(await screen.findByText("指标对比")).toBeTruthy();
    expect(screen.getByText("召回率")).toBeTruthy();
    expect(screen.getByText("0.700")).toBeTruthy();
    expect(screen.getByText("0.800")).toBeTruthy();
    expect(screen.getByText("+0.100")).toBeTruthy();
    expect(screen.getByText("被测系统版本不同")).toBeTruthy();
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
});
