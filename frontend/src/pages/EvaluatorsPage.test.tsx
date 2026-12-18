import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { EvaluatorsPage } from "./EvaluatorsPage";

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
      <EvaluatorsPage />
    </QueryClientProvider>,
  );
}

describe("evaluator metric versions", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows one current row per metric, marks its version, and expands older versions on demand", async () => {
    vi.spyOn(api, "listEvaluators").mockResolvedValue([
      { id: "recall-v1", name: "recall_at_k", version: 1, appliesTo: ["RAG"], config: {} },
      { id: "recall-v2", name: "recall_at_k", version: 2, appliesTo: ["RAG"], config: {} },
      { id: "precision-v1", name: "precision_at_k", version: 1, appliesTo: ["RAG"], config: {} },
      { id: "tool-v1", name: "tool_selection", version: 1, appliesTo: ["AGENT"], config: {} },
      { id: "exact-v1", name: "exact_match", version: 1, appliesTo: ["RAG", "AGENT", "LLM"], config: {} },
    ]);

    const view = renderPage();

    expect(await screen.findByRole("heading", { name: "知识库" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Agent" })).toBeNull();
    expect(screen.queryByText("工具选择")).toBeNull();
    expect(screen.getByText("精确匹配")).toBeTruthy();
    expect(screen.getAllByText("召回率")).toHaveLength(1);
    expect(screen.getByText("v2")).toBeTruthy();
    expect(screen.queryByText("历史版本 v1")).toBeNull();

    const expand = view.container.querySelector(".ant-table-row-expand-icon");
    expect(expand).toBeTruthy();
    fireEvent.click(expand as Element);

    expect(await screen.findByText("历史版本 v1")).toBeTruthy();
  });
});
