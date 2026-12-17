import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { TARGET_TABLE_COLUMNS, TARGET_TABLE_SCROLL_X, TargetsPage } from "./TargetsPage";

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
      <MemoryRouter>
        <TargetsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("target table layout", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("reserves usable widths for names and URLs and scrolls inside the table on narrower screens", () => {
    expect(TARGET_TABLE_COLUMNS.name).toBeGreaterThanOrEqual(220);
    expect(TARGET_TABLE_COLUMNS.address).toBeGreaterThanOrEqual(220);
    const total = Object.values(TARGET_TABLE_COLUMNS).reduce((sum, width) => sum + width, 0);
    expect(TARGET_TABLE_SCROLL_X).toBe(total);
  });

  it("shows only targets that belong to the current project platform", async () => {
    vi.spyOn(api, "listTargets").mockResolvedValue([
      {
        id: "rag-target",
        name: "质量管理",
        displayName: "知识库 · 质量管理",
        targetType: "RAG",
      },
      {
        id: "agent-target",
        name: "海关后台",
        displayName: "Agent · 海关后台",
        targetType: "AGENT",
      },
    ]);
    vi.spyOn(api, "listVersions").mockImplementation(async (_token, _projectId, _kind, id) => [
      { id: `${id}-v1`, version: 1, status: "PUBLISHED" },
    ]);
    vi.spyOn(api, "getTargetVersion").mockImplementation(async (_token, _projectId, versionId) => ({
      version: "1",
      adapterName: versionId.startsWith("rag") ? "electric-kb" : "customs-gateway",
      adapterConfig: {},
      executionClass: "EXTERNAL_UNVALIDATED",
    }));

    renderPage();

    expect(await screen.findByText("知识库 · 质量管理")).toBeTruthy();
    expect(screen.queryByText("Agent · 海关后台")).toBeNull();
  });
});
