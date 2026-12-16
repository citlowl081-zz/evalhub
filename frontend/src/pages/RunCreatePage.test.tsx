import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { RunCreateForm } from "./RunCreatePage";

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

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      token: "token",
      projectId: "project-1",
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
    fireEvent.click(screen.getByText("载入 RAG 未审核候选集"));
    await waitFor(()=>expect(api.bootstrap).toHaveBeenCalledWith("token", "project-1", "rag"));
    expect(await screen.findByText(/caseCount/)).toBeTruthy();
  });
});
