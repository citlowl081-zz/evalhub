import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { DatasetsPage } from "./DatasetsPage";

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
      projectName: "知识库项目",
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
        <DatasetsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("dataset task grouping", () => {
  beforeEach(() => {
    vi.spyOn(api, "listDatasets").mockResolvedValue({
      data: [
        {
          id: "golden-1",
          name: "黄金知识库集",
          kind: "GOLDEN",
          caseTypes: ["RAG"],
          caseCount: 5,
          description: "",
          dataType: "JSONL",
        },
        {
          id: "demo-1",
          name: "Agent 演示集",
          kind: "DEMO",
          caseTypes: ["AGENT"],
          caseCount: 6,
          description: "",
          dataType: "JSONL",
        },
        {
          id: "custom-1",
          name: "待导入自定义集",
          kind: "CUSTOM",
          caseTypes: [],
          caseCount: 0,
          description: "",
          dataType: "未导入",
        },
      ],
      pagination: { page: 1, pageSize: 100, hasMore: false, total: 3 },
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("groups by real case types, keeps source kinds separate, and hides empty groups", async () => {
    renderPage();

    expect(await screen.findByText("黄金知识库集")).toBeTruthy();
    expect(screen.getByText(/当前项目「知识库项目」/)).toBeTruthy();
    const headings = screen
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent);
    expect(headings).toEqual(["知识库"]);
    expect(screen.getByText("黄金集")).toBeTruthy();
    expect(screen.getByText("自定义")).toBeTruthy();
    expect(screen.getByText("待导入自定义集")).toBeTruthy();
    expect(screen.queryByText("Agent 演示集")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Agent" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "未分类" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "通用 LLM" })).toBeNull();
  });
});
