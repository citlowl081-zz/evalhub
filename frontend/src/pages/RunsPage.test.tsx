import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { RUN_TABLE_COLUMNS, RunsPage, runTableScrollX } from "./RunsPage";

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

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      username: "admin",
      token: "token",
      projectId: "project-1",
      projectName: "质量管理",
      category: "AGENT",
    },
  }),
}));

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <RunsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("pipeline table layout", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("keeps text columns wide and makes the table scroll inside the page", () => {
    expect(RUN_TABLE_COLUMNS.summary).toBeGreaterThanOrEqual(240);
    expect(RUN_TABLE_COLUMNS.dataset).toBeGreaterThanOrEqual(160);
    expect(RUN_TABLE_COLUMNS.progress).toBeGreaterThanOrEqual(160);
    expect(RUN_TABLE_COLUMNS.actions).toBeGreaterThanOrEqual(220);
    const fixed = Object.entries(RUN_TABLE_COLUMNS)
      .filter(([key]) => key !== "category")
      .reduce((sum, [, width]) => sum + width, 0);
    expect(runTableScrollX(false)).toBe(fixed);
    expect(runTableScrollX(true)).toBe(fixed + RUN_TABLE_COLUMNS.category);
  });

  it("merges the run name and target instead of squeezing three text columns", async () => {
    vi.spyOn(api, "runBoard").mockResolvedValue({
      data: [
        {
          id: "run-1",
          pipelineCode: "PL-0001",
          name: "旧自由名称",
          canonicalName: "知识库 · 质量管理 v1 · 检索评测",
          targetDisplayName: "知识库 · 质量管理",
          datasetName: "质量管理 · 50题",
          datasetVersion: 1,
          status: "COMPLETED",
          totalTrials: 50,
          completedTrials: 50,
          failedTrials: 0,
          runningTrials: 0,
          pendingTrials: 0,
          incompleteTrials: 0,
          cancelledTrials: 0,
          scoredCount: 50,
          averageScore: 0.8,
          judged: true,
          durationSeconds: 12,
          createdAt: "2026-12-16T04:53:58Z",
        },
      ],
      pagination: { page: 1, pageSize: 20, hasMore: false, total: 1 },
      laneCounts: { ALL: 1, AGENT: 1 },
      statusCounts: { COMPLETED: 1 },
    });

    renderPage();

    expect(await screen.findByText("知识库 · 质量管理 v1 · 检索评测")).toBeTruthy();
    expect(screen.getByText("被测系统：知识库 · 质量管理")).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "被测系统" })).toBeNull();
  });
});
