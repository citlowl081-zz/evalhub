import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { BenchmarksPage, benchmarkMetricOptions } from "./BenchmarksPage";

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

describe("benchmark page", () => {
  beforeEach(() => {
    vi.spyOn(api, "listDatasets").mockResolvedValue({
      data: [],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 0 },
    });
    vi.spyOn(api, "listEvaluators").mockResolvedValue([]);
    vi.spyOn(api, "listBenchmarks").mockResolvedValue([
      {
        id: "benchmark-1",
        name: "Modular RAG · 检索方案",
        benchmarkType: "RAG",
        description: "5 题检索与 Trace",
      },
      {
        id: "benchmark-agent",
        name: "海关 Agent 方案",
        benchmarkType: "AGENT",
        description: "另一个项目类型的方案",
      },
    ]);
    vi.spyOn(api, "listTargets").mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("uses the available width with a live summary and existing plans rail", async () => {
    const view = renderPage();

    expect(await screen.findByRole("heading", { name: "评测方案" })).toBeTruthy();
    expect(view.container.querySelector(".benchmark-layout")).toBeTruthy();
    expect(view.container.querySelector(".benchmark-aside")).toBeTruthy();
    expect(await screen.findByText("当前配置")).toBeTruthy();
    expect(await screen.findByText("已有评测方案")).toBeTruthy();
    expect(screen.getByText("知识库评测方式")).toBeTruthy();
    expect(screen.getByText("Modular RAG · 检索方案")).toBeTruthy();
    expect(screen.queryByText("海关 Agent 方案")).toBeNull();
    expect(screen.queryByText("混合")).toBeNull();
    expect(screen.queryByText("Modular RAG · 检索方案 · RAG · benchmark-1")).toBeNull();
  });

  it("deduplicates evaluator versions and keeps only metrics for the selected type", () => {
    const options = benchmarkMetricOptions(
      [
        {
          id: "metric-v1",
          name: "recall_at_k",
          version: 1,
          appliesTo: ["RAG"],
          config: {},
        },
        {
          id: "metric-v2",
          name: "recall_at_k",
          version: 2,
          appliesTo: ["RAG"],
          config: { implementationVersion: "v2" },
        },
        {
          id: "metric-agent",
          name: "tool_selection",
          version: 1,
          appliesTo: ["AGENT"],
          config: {},
        },
      ],
      "RAG",
    );

    expect(options).toHaveLength(1);
    expect(options[0]?.value).toBe("recall_at_k");
    expect(options[0]?.label).toContain("召回率");
  });
});
