import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { AppShell } from "./AppShell";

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

const sessionMocks = vi.hoisted(() => ({
  openProject: vi.fn(),
  leave: vi.fn(),
}));

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      username: "admin",
      token: "token",
      projectId: "project-1",
      projectName: "质量管理",
      category: "RAG",
    },
    ...sessionMocks,
  }),
}));

function renderShell() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/benchmarks"]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/benchmarks" element={<div>评测方案内容</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("application shell", () => {
  beforeEach(() => {
    vi.spyOn(api, "listWorkspaceProjects").mockResolvedValue({
      data: [
        {
          id: "project-1",
          name: "质量管理",
          category: "RAG",
        },
      ],
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("keeps the project switcher available outside the overview page", async () => {
    const view = renderShell();

    expect(await screen.findByText("当前项目")).toBeTruthy();
    expect(screen.getByText("评测方案内容")).toBeTruthy();
    expect(view.container.querySelector(".workspace-category")).toBeNull();
  });

  it("removes duplicate screens and keeps the consolidated navigation", async () => {
    renderShell();

    expect(await screen.findByRole("button", { name: /评测方案/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /评测指标/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Trace 记录/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /评测报告/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Trace 分析/ })).toBeNull();
    expect(screen.getByRole("button", { name: "打开导航" })).toBeTruthy();
  });
});
