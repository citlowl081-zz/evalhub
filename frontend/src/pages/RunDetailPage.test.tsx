import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, type Page } from "../api/client";
import { RunDetailPage } from "./RunDetailPage";

const toastMock = vi.hoisted(() => vi.fn());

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

vi.mock("../lib/toast", () => ({
  toast: toastMock,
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
    toastMock.mockReset();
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

  it("cancels an active run with a loading state and visible confirmation", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("RUNNING"));
    vi.spyOn(api, "agentReport").mockRejectedValue(
      new ApiError("run summary not found", 404, "RESOURCE_NOT_FOUND"),
    );
    let finish: (value: Record<string, unknown>) => void = () => undefined;
    const cancel = vi.spyOn(api, "cancelRun").mockImplementation(
      () => new Promise<Record<string, unknown>>((resolve) => {
        finish = resolve;
      }),
    );

    renderPage("/runs/run-1?tab=overview");

    const button = await screen.findByRole("button", { name: "取消未完成任务" });
    fireEvent.click(button);
    await waitFor(() =>
      expect(cancel).toHaveBeenCalledWith("token", "project-1", "run-1"),
    );
    expect(button.classList.contains("ant-btn-loading")).toBe(true);

    finish({});
    await waitFor(() => expect(toastMock).toHaveBeenCalledWith("已取消。"));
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

  it("renders the shared knowledge review for a RAG retrieval report", async () => {
    vi.spyOn(api, "getRun").mockResolvedValue({
      spec: { name: "电气知识库检索", datasetVersionId: "dataset-version-1" },
    });
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED", "RAG"));
    vi.spyOn(api, "report").mockResolvedValue({
      ...emptyReport("RAG"),
      metrics: {
        recall_at_k: { value: 1, validCount: 1 },
        precision_at_k: { value: 0.333, validCount: 1 },
        mrr: { value: 1, validCount: 1 },
        ndcg_at_k: { value: 1, validCount: 1 },
      },
      knowledgeReview: {
        topK: 3,
        questionCount: 1,
        trialCount: 1,
        mode: "在线检索",
        rows: [
          {
            caseKey: "case-1",
            trialId: "trial-1",
            question: "坡口焊母材厚度区间是什么？",
            status: "命中",
            rank: 1,
            items: [
              {
                documentId: "doc-1",
                documentVersion: "1",
                documentName: "规程.pdf",
                chunkId: "chunk-1",
                rank: 1,
                hit: true,
                content: "母材厚度范围",
              },
            ],
            gold: [
              {
                documentId: "doc-1",
                documentVersion: "1",
                chunkId: "chunk-1",
              },
            ],
          },
        ],
      },
    });
    vi.spyOn(api, "evaluationView").mockResolvedValue({
      cases: [
        {
          caseKey: "case-1",
          metadata: { documentName: "规程.pdf", scenario: "质量管理" },
        },
      ],
    });

    renderPage("/runs/run-1?tab=overview");

    expect(await screen.findByText("知识库检索")).toBeTruthy();
    expect(screen.getByText(/在线检索 · Top 3/)).toBeTruthy();
    expect(screen.getByText("坡口焊母材厚度区间是什么？")).toBeTruthy();
    expect(screen.getAllByText("规程.pdf").length).toBeGreaterThan(0);
  });

  it("shows target input, output, retrieval, and skill calls when a case is expanded", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED", "RAG"));
    vi.spyOn(api, "report").mockResolvedValue(emptyReport("RAG"));
    vi.spyOn(api, "listTrials").mockResolvedValue({
      data: [
        {
          id: "trial-1",
          caseKey: "rag-case-1",
          executionResultId: "execution-rag-1",
          status: "COMPLETED",
        },
      ],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 1 },
    });
    vi.spyOn(api, "getExecution").mockResolvedValue({
      targetInput: { query: "退货规则", options: { topK: 3 } },
      output: { answer: "七天无理由退货" },
      retrieval: {
        topK: 3,
        items: [
          {
            chunkId: "chunk-1",
            documentId: "policy.md",
            documentVersion: "sha256:abc",
            rank: 1,
            score: 0.92,
            content: "退货政策原文",
          },
        ],
      },
      toolCalls: [{ toolName: "query_knowledge_hub", arguments: { query: "退货规则" } }],
      toolCallsCollected: true,
    });

    renderPage("/runs/run-1?tab=cases");

    fireEvent.click(await screen.findByText("rag-case-1"));

    expect(await screen.findByText("工具 / Skill 调用")).toBeTruthy();
    expect(screen.getByText("检索结果")).toBeTruthy();
    expect(screen.getAllByText(/退货规则/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/七天无理由退货/).length).toBeGreaterThan(0);
    expect(screen.getByText("退货政策原文")).toBeTruthy();
  });

  it("uses saved trace records with input and output for RAG runs", async () => {
    vi.spyOn(api, "progress").mockResolvedValue(progress("COMPLETED", "RAG"));
    vi.spyOn(api, "listTrials").mockResolvedValue({
      data: [
        {
          id: "trial-1",
          caseKey: "rag-case-1",
          executionResultId: "execution-rag-1",
          status: "COMPLETED",
        },
      ],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 1 },
    });
    vi.spyOn(api, "listTraceRecords").mockResolvedValue({
      data: [
        {
          id: "trace-rag-1",
          runId: "run-1",
          executionResultId: "execution-rag-1",
          name: "query_knowledge_hub",
        },
      ],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 1 },
    });
    vi.spyOn(api, "getTraceRecord").mockResolvedValue({
      id: "trace-rag-1",
      name: "query_knowledge_hub",
      input: { query: "退货规则" },
      output: { answer: "七天无理由退货" },
      retrieval: {
        items: [
          {
            chunkId: "chunk-1",
            documentId: "policy.md",
            documentVersion: "sha256:abc",
            rank: 1,
            score: 0.92,
            content: "退货政策原文",
          },
        ],
      },
      observations: [],
    });

    renderPage("/runs/run-1?tab=trace");

    expect(await screen.findByText("七天无理由退货")).toBeTruthy();
    expect(screen.getByText("退货规则")).toBeTruthy();
    expect(screen.getByText("退货政策原文")).toBeTruthy();
  });
});
