import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import {
  TRACE_RUN_COLUMNS,
  TRACE_RUN_TABLE_SCROLL_X,
  TraceRecordsPage,
  formatTraceTime,
} from "./TraceRecordsPage";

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
        <TraceRecordsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("trace record grouping", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("keeps the run title column usable and formats timestamps as local minute precision", () => {
    expect(TRACE_RUN_COLUMNS.runName).toBeGreaterThanOrEqual(320);
    const total = Object.values(TRACE_RUN_COLUMNS).reduce((sum, width) => sum + width, 0);
    expect(TRACE_RUN_TABLE_SCROLL_X).toBe(total);
    const formatted = formatTraceTime("2026-12-16T04:53:58.386988Z");
    expect(formatted).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
    expect(formatted).not.toContain("T");
    expect(formatted).not.toContain("Z");
    expect(formatted).not.toContain(".");
  });

  it("uses the canonical pipeline title instead of the raw run name", async () => {
    const timestamp = "2026-12-16T04:53:58.386988Z";
    const listRecords = vi.spyOn(api, "listTraceRecords").mockResolvedValue({
      data: [
        {
          runId: "run-1",
          pipelineCode: "PL-0001",
          runName: "旧自由名称",
          canonicalName: "PL-0001 · 知识库 · 质量管理 v2 · 检索评测",
          runStatus: "COMPLETED",
          timestamp,
          traceCount: 5,
          failedCount: 0,
          avgLatencyMs: 120,
          observationCounts: { LLM: 5 },
          defaultTraceId: "trace-1",
          traces: [{ id: "trace-1" }],
        },
      ],
      pagination: { page: 1, pageSize: 20, hasMore: false, total: 1 },
    });

    renderPage();

    expect(
      await screen.findByText("PL-0001 · 知识库 · 质量管理 v2 · 检索评测"),
    ).toBeTruthy();
    expect(screen.queryByText("旧自由名称")).toBeNull();
    expect(screen.getByText(formatTraceTime(timestamp))).toBeTruthy();
    expect(listRecords.mock.calls[0]?.[2]).toEqual(expect.objectContaining({ lane: "RAG" }));
  });
});
