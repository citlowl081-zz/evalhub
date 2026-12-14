import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { RunCreatePage } from "./RunCreatePage";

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
        <RunCreatePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("run create page", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows what must be selected before a dependent version", async () => {
    vi.spyOn(api, "listBenchmarks").mockResolvedValue([
      { id: "benchmark-1", name: "Benchmark A" },
    ]);
    vi.spyOn(api, "listTargets").mockResolvedValue([
      { id: "target-1", name: "Target A" },
    ]);

    renderPage();

    expect(await screen.findByText("请选择 Benchmark")).toBeTruthy();
    expect(screen.getByText("请先选择 Benchmark")).toBeTruthy();
    expect(await screen.findByRole("combobox", { name: "被测系统" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "被测系统版本" })).toBeTruthy();
    vi.spyOn(api,"bootstrap").mockResolvedValue({caseCount:40});
    fireEvent.click(screen.getByText("载入 RAG 未审核候选集"));
    await waitFor(()=>expect(api.listBenchmarks).toHaveBeenCalledTimes(2));
    expect(api.listTargets).toHaveBeenCalledTimes(2);
    expect(await screen.findByText(/已载入 40/)).toBeTruthy();
  });
});
