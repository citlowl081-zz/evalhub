import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { ModelsPage } from "./ModelsPage";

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

function provider(id: string, caseType: string, name: string) {
  return {
    id: `${id}-v1`,
    providerId: id,
    name,
    purpose: "JUDGE",
    version: 1,
    modelId: "qwen-judge",
    baseUrl: "http://127.0.0.1:8000/v1",
    secretRef: "env://JUDGE_KEY",
    active: true,
    caseType,
    timeoutSeconds: 120,
    maxTokens: 2048,
    temperature: 0,
    maxConcurrency: 1,
    capabilities: ["CHAT", "STRUCTURED_OUTPUT"],
    extraParams: {},
  };
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ModelsPage />
    </QueryClientProvider>,
  );
}

describe("scoring model platform scope", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows only the current platform and opens a visible connection test result", async () => {
    vi.spyOn(api, "listModelProviders").mockResolvedValue([
      provider("rag", "RAG", "知识库评分模型"),
      provider("agent", "AGENT", "Agent 评分模型"),
    ]);
    vi.spyOn(api, "testModelProvider").mockResolvedValue({
      status: "PASSED",
      message: "connection ok",
    });

    renderPage();

    expect(await screen.findByText("知识库评分模型")).toBeTruthy();
    expect(screen.queryByText("Agent 评分模型")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Agent 打分模型" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "连接测试" }));

    expect(await screen.findByText("连接测试结果")).toBeTruthy();
    expect(await screen.findByText(/"status": "PASSED"/)).toBeTruthy();
  });
});
