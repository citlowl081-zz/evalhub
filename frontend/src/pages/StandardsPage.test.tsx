import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { StandardsPage } from "./StandardsPage";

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
      username: "admin",
      token: "token",
      projectId: "project-1",
      projectName: "电气知识库检索评测",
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
      <StandardsPage />
    </QueryClientProvider>,
  );
}

describe("prompt management platform scope", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows only prompts for the current platform and opens the add dialog", async () => {
    vi.spyOn(api, "listEvaluationStandards").mockResolvedValue([
      { id: "rag-standard", name: "知识库评分标准", caseType: "RAG", standard: "标准", promptTemplate: "{input}" },
      { id: "agent-standard", name: "Agent 评分标准", caseType: "AGENT", standard: "标准", promptTemplate: "{input}" },
    ]);

    renderPage();

    expect(await screen.findByText("知识库评分标准")).toBeTruthy();
    expect(screen.queryByText("Agent 评分标准")).toBeNull();
    expect(screen.getByRole("heading", { name: "知识库提示词" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Agent 提示词" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "添加" }));

    expect(await screen.findByText("添加提示词")).toBeTruthy();
  });
});
