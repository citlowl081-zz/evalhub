import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { BenchmarksPage } from "./BenchmarksPage";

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

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <BenchmarksPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function benchmark(id: string, type: string, name: string) {
  return {
    id,
    name,
    benchmarkType: type,
    auto: false,
    versions: [
      {
        id: `${id}-v1`,
        version: 1,
        status: "PUBLISHED",
        createdAt: "2026-12-16T08:00:00+00:00",
        datasetId: "dataset-1",
        datasetName: "知识库题集",
        datasetVersion: 1,
        caseCount: 50,
        metrics: ["recall_at_k"],
        trialsPerCase: 1,
        ragMode: "RETRIEVAL_ONLY",
        runCount: 1,
      },
    ],
    runs: [
      {
        id: `${id}-run`,
        pipelineCode: "PL-0001",
        name: "运行",
        status: "COMPLETED",
        lane: type,
        targetName: "知识库 A",
        createdAt: "2026-12-16T08:10:00+00:00",
        averageScore: 0.8,
        scoredCount: 1,
        metricCount: 1,
        benchmarkVersion: 1,
      },
    ],
  };
}

describe("benchmark page", () => {
  beforeEach(() => {
    vi.spyOn(api, "benchmarkOverview").mockResolvedValue([
      benchmark("rag-plan", "RAG", "质量管理知识库方案"),
      benchmark("agent-plan", "AGENT", "海关 Agent 方案"),
    ]);
    vi.spyOn(api, "listDatasets").mockResolvedValue({
      data: [],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 0 },
    });
    vi.spyOn(api, "listEvaluators").mockResolvedValue([
      { id: "recall-v1", name: "recall_at_k", version: 1, appliesTo: ["RAG"], config: {} },
      { id: "recall-v2", name: "recall_at_k", version: 2, appliesTo: ["RAG"], config: {} },
      { id: "tool-v1", name: "tool_selection", version: 1, appliesTo: ["AGENT"], config: {} },
    ]);
    vi.spyOn(api, "listTargets").mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows the current project's plan overview and hides other platforms", async () => {
    renderPage();

    expect(await screen.findByRole("heading", { name: "评测方案" })).toBeTruthy();
    expect((await screen.findAllByText("质量管理知识库方案")).length).toBeGreaterThan(0);
    expect(screen.queryByText("海关 Agent 方案")).toBeNull();
    expect(screen.getAllByText("知识库").length).toBeGreaterThan(0);
    expect(screen.queryByText("混合")).toBeNull();
  });

  it("opens a platform-locked plan form and keeps only the latest applicable metrics", async () => {
    renderPage();
    await screen.findAllByText("质量管理知识库方案");

    fireEvent.click(screen.getByRole("button", { name: "新建评测方案" }));

    expect(await screen.findByText("1 · 基本信息")).toBeTruthy();
    const modal = document.querySelector(".ant-modal") as HTMLElement;
    expect(await within(modal).findByText("召回率")).toBeTruthy();
    expect(within(modal).getAllByText("召回率")).toHaveLength(1);
    expect(within(modal).queryByText("工具选择")).toBeNull();
    expect(within(modal).getByText("类型")).toBeTruthy();
  });
});
