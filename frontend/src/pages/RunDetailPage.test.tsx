import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, type Page } from "../api/client";
import { RunDetailPage } from "./RunDetailPage";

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
      token: "token",
      projectId: "project-1",
    },
  }),
}));

function emptyPage<T>(): Page<T> {
  return {
    data: [],
    pagination: { page: 1, pageSize: 100, hasMore: false, total: 0 },
  };
}

function progress(status: string, lane = "AGENT") {
  return {
    status,
    lane,
    totalTrials: 6,
    completed: status === "COMPLETED" ? 6 : 0,
    failed: 0,
    running: status === "RUNNING" ? 6 : 0,
    pending: status === "QUEUED" ? 6 : 0,
    incomplete: 0,
    cancelled: 0,
  };
}

function emptyReport(lane = "AGENT") {
  return {
    lane,
    assistant: { lane, modelName: "judge", available: false },
    evaluationCoverage: 1,
    judgeErrorRate: 0,
    infrastructureErrorRate: 0,
    metricResults: [],
  };
}

function renderPage(initialEntry = "/runs/run-1") {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/runs/:runId" element={<RunDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("run detail reports", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(api, "getRun").mockResolvedValue({ spec: { name: "DEMO" } });
    vi.spyOn(api, "runBoard").mockResolvedValue({
      ...emptyPage(),
      laneCounts: { ALL: 1, AGENT: 1 },
      statusCounts: { COMPLETED: 1 },
    });
    vi.spyOn(api, "listJudgeScores").mockResolvedValue({ data: [] });
    vi.spyOn(api, "listTrials").mockResolvedValue(emptyPage());
    vi.spyOn(api, "listTraceRecords").mockResolvedValue(emptyPage());
    vi.spyOn(api, "stability").mockResolvedValue({});
    vi.spyOn(api, "failures").mockResolvedValue([]);
    vi.spyOn(api, "attributions").mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("opens the ljc overview for an Agent run from the legacy tab alias", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    const agentReport = vi.spyOn(api, "agentReport").mockResolvedValue(emptyReport());

    renderPage("/runs/run-1?tab=agent");

    expect(await screen.findByRole("heading", { name: /DEMO/ })).toBeTruthy();
    expect(await screen.findByText("这次没有算出指标")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "概览" }).getAttribute("aria-selected")).toBe("true");
    expect(agentReport).toHaveBeenCalled();
  });

  it("shows the active-run waiting state instead of fabricated scores", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("RUNNING"));
    vi.spyOn(api, "agentReport").mockRejectedValue(
      new ApiError("run summary not found", 404, "RESOURCE_NOT_FOUND"),
    );
    vi.spyOn(api, "listTrials").mockResolvedValue({
      data: [{ id: "trial-1", caseKey: "account-2", status: "PENDING" }],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 1 },
    });

    renderPage("/runs/run-1?tab=overview");

    expect((await screen.findAllByText(/这条测评还在跑/)).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "取消未完成任务" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "重新打分" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows the case table and opens the new Trace panel from the cases tab", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    vi.spyOn(api, "agentReport").mockResolvedValue(emptyReport());
    vi.spyOn(api, "listTrials").mockResolvedValue({
      data: [
        {
          id: "trial-1",
          caseKey: "account-2",
          executionResultId: "execution-1",
          status: "COMPLETED",
        },
      ],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 1 },
    });

    renderPage("/runs/run-1?tab=trials");

    expect(await screen.findByText("account-2")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "看 Trace" }));

    expect(await screen.findByText(/这个样本没有保存 Trace/)).toBeTruthy();
  });
});
