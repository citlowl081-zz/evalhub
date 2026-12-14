import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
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

vi.mock("../components/MetricBars", () => ({
  MetricBars: () => <div>指标图</div>,
}));

function progress(status: string) {
  return {
    status,
    totalTrials: 6,
    completed: status === "COMPLETED" ? 6 : 0,
    failed: 0,
    running: status === "RUNNING" ? 6 : 0,
    pending: status === "QUEUED" ? 6 : 0,
    incomplete: 0,
    cancelled: 0,
  };
}

function report(metricKey = "task_completion") {
  return {
    executionSuccessRate: 1,
    endToEndTaskSuccessRate: 0.5,
    evaluationCoverage: 1,
    infrastructureErrorRate: 0,
    judgeErrorRate: null,
    conditionalQualityScore: 0.8,
    metrics: {
      [metricKey]: {
        value: 0.5,
        validCount: 6,
        passedCount: 3,
        failedCount: 3,
        notApplicableCount: 0,
        dataMissingCount: 0,
        evaluatorErrorCount: 0,
        judgeErrorCount: 0,
      },
    },
  };
}

function renderPage(initialEntry = "/runs/run-1") {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  const result = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/runs/:runId" element={<RunDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { client, ...result };
}

describe("run detail reports", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("does not request the report while queued and requests it after completion", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("QUEUED"));
    const reportRequest = vi.spyOn(api, "report").mockResolvedValue(report());
    const view = renderPage();

    expect(await screen.findByText("报告将在运行完成后生成")).toBeTruthy();
    expect(reportRequest).not.toHaveBeenCalled();

    act(() => {
      view.client.setQueryData(
        ["progress", "project-1", "run-1"],
        progress("COMPLETED"),
      );
    });

    expect(await screen.findByText("目标执行成功")).toBeTruthy();
    expect(await screen.findByText("task_completion")).toBeTruthy();
    await waitFor(() => expect(reportRequest).toHaveBeenCalledOnce());
  });

  it("opens Agent report from the generic tab parameter", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    const agentReport = vi.spyOn(api, "agentReport").mockResolvedValue(
      report("agent_metric"),
    );
    const ragReport = vi.spyOn(api, "report");

    renderPage("/runs/run-1?tab=agent");

    expect(await screen.findByText("agent_metric")).toBeTruthy();
    expect(agentReport).toHaveBeenCalledOnce();
    expect(ragReport).not.toHaveBeenCalled();
  });
});
