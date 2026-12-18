import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import {
  RunCreateForm,
  runBenchmarkOptions,
  runDatasetOptions,
  runTargetOptions,
} from "./RunCreatePage";

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

const sessionState = vi.hoisted(() => ({ category: undefined as string | undefined }));

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      token: "token",
      projectId: "project-1",
      category: sessionState.category,
    },
  }),
}));

function renderPage() {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <RunCreateForm onCreated={vi.fn()} onCancel={vi.fn()} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("run create page", () => {
  beforeEach(() => {
    sessionState.category = undefined;
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps the evaluation plan optional in the dataset-first form and previews imported candidates", async () => {
    vi.spyOn(api, "listDatasets").mockResolvedValue({ data: [], pagination: { page: 1, pageSize: 20, hasMore: false, total: 0 } });
    vi.spyOn(api, "listEvaluators").mockResolvedValue([]);
    vi.spyOn(api, "listModelProviders").mockResolvedValue([]);
    vi.spyOn(api, "listEvaluationStandards").mockResolvedValue([]);
    vi.spyOn(api, "listBenchmarks").mockResolvedValue([
      { id: "benchmark-1", name: "Benchmark A" },
    ]);
    vi.spyOn(api, "listTargets").mockResolvedValue([
      { id: "target-1", name: "Target A" },
    ]);

    renderPage();

    expect(await screen.findByText("选择被测系统")).toBeTruthy();
    fireEvent.click(screen.getByText("高级选项"));
    expect(await screen.findByText("评测方案（可不填）")).toBeTruthy();
    vi.spyOn(api,"bootstrap").mockResolvedValue({caseCount:40});
    fireEvent.click(screen.getByText("载入知识库未审核候选集"));
    await waitFor(()=>expect(api.bootstrap).toHaveBeenCalledWith("token", "project-1", "rag"));
    expect(await screen.findByText(/caseCount/)).toBeTruthy();
    expect(await screen.findByText("操作结果")).toBeTruthy();
  });

  it("filters datasets by the latest case type instead of the source kind", () => {
    const rows = [
      { id: "golden", name: "黄金知识库", kind: "GOLDEN", caseTypes: ["RAG"] },
      { id: "demo", name: "Agent 演示", kind: "DEMO", caseTypes: ["AGENT"] },
      { id: "empty", name: "待导入", kind: "CUSTOM", caseTypes: [] },
    ];
    expect(runDatasetOptions(rows, "RAG").map((row) => row.id)).toEqual(["golden"]);
    expect(runDatasetOptions(rows, "AGENT").map((row) => row.id)).toEqual(["demo"]);
    expect(runDatasetOptions(rows, null).map((row) => row.id)).toEqual(["golden", "demo", "empty"]);
  });

  it("filters targets and plans to the current project platform", () => {
    const targets = [
      { id: "rag-target", name: "知识库 A", targetType: "RAG" },
      { id: "agent-target", name: "Agent A", targetType: "AGENT" },
    ];
    const plans = [
      { id: "rag-plan", name: "知识库方案", benchmarkType: "RAG" },
      { id: "agent-plan", name: "Agent 方案", benchmarkType: "AGENT" },
      { id: "mixed-plan", name: "混合方案", benchmarkType: "MIXED" },
    ];

    expect(runTargetOptions(targets, "RAG").map((row) => row.id)).toEqual(["rag-target"]);
    expect(runTargetOptions(targets, "AGENT").map((row) => row.id)).toEqual(["agent-target"]);
    expect(runTargetOptions(targets, null).map((row) => row.id)).toEqual(["rag-target", "agent-target"]);
    expect(runBenchmarkOptions(plans, "RAG").map((row) => row.id)).toEqual(["rag-plan"]);
    expect(runBenchmarkOptions(plans, "AGENT").map((row) => row.id)).toEqual(["agent-plan"]);
    expect(runBenchmarkOptions(plans, null).map((row) => row.id)).toEqual([
      "rag-plan",
      "agent-plan",
      "mixed-plan",
    ]);
  });
});
