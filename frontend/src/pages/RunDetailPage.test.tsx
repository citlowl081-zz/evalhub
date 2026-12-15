import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  it("shows only measured Agent totals and latency", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    vi.spyOn(api, "agentReport").mockResolvedValue({
      ...report(), totalInputTokens: 0, totalOutputTokens: null, averageTargetLatencyMs: 0, p95TargetLatencyMs: 12,
    });
    renderPage("/runs/run-1?tab=agent");
    await screen.findByText("12 ms");
    for (const value of ["0", "未采集", "0 ms"]) expect(screen.getAllByText(value).length).toBeGreaterThan(0);
  });

  it("keeps measured zero buckets and leaves missing distributions empty", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    vi.spyOn(api, "stability").mockResolvedValue({ cases: [{
      caseKey: "a", validTrials: 3, toolCallCountDistribution: { 0: 1, 2: 1 }, inputTokenDistribution: {},
      outputTokenDistribution: null, latencyMsDistribution: { 0: 2 },
    }] });
    renderPage("/runs/run-1?tab=stability");
    await screen.findByText("0 × 1、2 × 1");
    expect(screen.getByText("0 × 2")).toBeTruthy();
    expect(screen.getAllByText("未采集")).toHaveLength(2);
  });

  it("shows ranked document versions and no generation for retrieval-only runs", async () => {
    vi.mocked(api.getRun).mockResolvedValue({spec:{ragMode:"RETRIEVAL_ONLY"}});
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    vi.spyOn(api, "listTrials").mockResolvedValue({data:[{id:"t",caseKey:"probe",executionResultId:"x"}],pagination:{total:1,page:1,pageSize:20,hasMore:false}});
    vi.spyOn(api, "listBatches").mockResolvedValue([]);
    vi.spyOn(api, "getExecution").mockResolvedValue({retrieval:{items:[{
      rank:1,chunkId:"c1",documentVersion:"3",metadata:{documentName:"维护手册"},score:0
    }],actualGenerationContexts:[]}});
    renderPage("/runs/run-1?tab=trials");
    fireEvent.click(await screen.findByText("probe"));
    expect(await screen.findByText(/维护手册 · 版本 3 · c1 · 相似度 0/)).toBeTruthy();
    expect(screen.getByText("仅检索，不评测生成上下文")).toBeTruthy();
  });

  it("reads MAIN scores and keeps unavailable values distinct from zero", async () => {
    const states = ["PASSED", "FAILED", "NOT_APPLICABLE", "DATA_MISSING", "EVALUATOR_ERROR", "JUDGE_ERROR"];
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED"));
    vi.spyOn(api, "listTrials").mockResolvedValue({data:[{id:"t",caseKey:"example",executionResultId:"x"}],pagination:{total:1,page:1,pageSize:20,hasMore:false}});
    vi.spyOn(api, "getExecution").mockResolvedValue({output:{answer:"退款"}});
    vi.spyOn(api,"listBatches").mockResolvedValue([{kind:"RESCORE",id:"other"},{kind:"MAIN",id:"main"}]);
    const batch=vi.spyOn(api,"getBatch").mockResolvedValue({results:states.map((status,i)=>({id:status,status,score:{metricKey:`metric-${i}`,value:{numeric:i<2?i:null}}}))});
    renderPage("/runs/run-1?tab=trials");
    fireEvent.click(await screen.findByText("example"));
    await screen.findByText("JUDGE_ERROR");
    expect(batch.mock.calls[0][2]).toBe("main");
    for(const state of states)expect(screen.getByText(state)).toBeTruthy();
    expect(screen.getAllByText("无分数")).toHaveLength(4);
  });
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(api,"getRun").mockResolvedValue({spec:{name:"DEMO"}});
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

  it("refreshes a selected pending sample after the run completes", async () => {
    const sample = { id: "trial-1", caseKey: "account-2", status: "PENDING" };
    const pagination = { total: 1, page: 1, pageSize: 20, hasMore: false };
    vi.spyOn(api, "progress").mockResolvedValue(progress("RUNNING"));
    const listTrials = vi.spyOn(api, "listTrials").mockResolvedValue({ data: [sample], pagination });
    vi.spyOn(api, "getExecution").mockResolvedValue({
      status: "SUCCEEDED", trace: { traceId: "trace-1" },
    });
    vi.spyOn(api, "listBatches").mockResolvedValue([]);
    const view = renderPage("/runs/run-1?tab=trials");
    fireEvent.click(await screen.findByRole("button", { name: "account-2" }));
    expect(screen.getByText("尚无执行结果")).toBeTruthy();

    listTrials.mockResolvedValue({
      data: [{ ...sample, status: "COMPLETED", executionResultId: "execution-1" }], pagination,
    });
    act(() => {
      view.client.setQueryData(["progress", "project-1", "run-1"], progress("COMPLETED"));
    });

    expect((await screen.findByRole("link", { name: "查看 Trace" })).getAttribute("href"))
      .toBe("/trace-records/trace-1");
    expect(screen.queryByText("尚无执行结果")).toBeNull();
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
