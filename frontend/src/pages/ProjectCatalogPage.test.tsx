import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { ProjectCatalogPage } from "./ProjectCatalogPage";

const sessionMocks = vi.hoisted(() => ({
  openProject: vi.fn(),
  recent: null as null | { projectId: string; projectName: string; category: string },
}));

vi.mock("../session", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../session")>();
  return {
    ...actual,
    readRecentProject: () => sessionMocks.recent,
    useSession: () => ({
      session: { username: "admin", token: "token" },
      openProject: sessionMocks.openProject,
    }),
  };
});

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ProjectCatalogPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("project catalog", () => {
  beforeEach(() => {
    sessionMocks.recent = null;
    vi.spyOn(api, "listWorkspaceProjects").mockResolvedValue({
      data: [
        { id: "project-1", name: "质量管理", category: "RAG" },
        { id: "project-2", name: "Agent 评测", category: "AGENT" },
        { id: "project-3", name: "待整理", category: "" },
        {
          id: "phase1b",
          name: "phase1b-e2e-1796901975",
          category: "未分类",
          createdAt: "2026-12-10T11:26:15Z",
        },
      ],
    });
  });

  afterEach(() => {
    cleanup();
    sessionMocks.openProject.mockReset();
    vi.restoreAllMocks();
  });

  it("shows a searchable project list when no recent project exists", async () => {
    renderPage();

    expect(await screen.findByRole("heading", { name: "选择项目" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "打开项目 质量管理" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "打开项目 Agent 评测" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /phase1b/ })).toBeNull();
    expect(screen.getByText("显示自动化测试记录（1）")).toBeTruthy();
    expect(sessionMocks.openProject).not.toHaveBeenCalled();

    fireEvent.change(screen.getByPlaceholderText("搜索项目名称或类型"), {
      target: { value: "Agent" },
    });
    expect(screen.queryByRole("button", { name: "打开项目 质量管理" })).toBeNull();
    expect(screen.getByRole("button", { name: "打开项目 Agent 评测" })).toBeTruthy();
  });

  it("reveals automated records with readable names instead of raw project ids", async () => {
    renderPage();
    fireEvent.click(await screen.findByText("显示自动化测试记录（1）"));

    expect(
      await screen.findByRole("button", { name: /Phase 1B E2E/ }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: /1796901975/ })).toBeNull();
  });

  it("opens a valid remembered project without falling back to another one", async () => {
    sessionMocks.recent = {
      projectId: "project-2",
      projectName: "Agent 评测",
      category: "AGENT",
    };
    renderPage();

    await waitFor(() =>
      expect(sessionMocks.openProject).toHaveBeenCalledWith({
        projectId: "project-2",
        projectName: "Agent 评测",
        category: "AGENT",
      }),
    );
  });

  it("keeps the catalog visible when the remembered project no longer exists", async () => {
    sessionMocks.recent = {
      projectId: "missing",
      projectName: "已删除项目",
      category: "RAG",
    };
    renderPage();

    expect(await screen.findByRole("heading", { name: "选择项目" })).toBeTruthy();
    expect(sessionMocks.openProject).not.toHaveBeenCalled();
  });

  it("does not auto-open an automated test project when a formal project catalog is available", async () => {
    sessionMocks.recent = {
      projectId: "phase1b",
      projectName: "phase1b-e2e-1796901975",
      category: "未分类",
    };
    renderPage();

    expect(await screen.findByRole("heading", { name: "选择项目" })).toBeTruthy();
    expect(sessionMocks.openProject).not.toHaveBeenCalled();
    expect(screen.getByText(/上次打开的是自动化测试记录/)).toBeTruthy();
  });

  it("enters the chosen project", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "打开项目 质量管理" }));

    expect(sessionMocks.openProject).toHaveBeenCalledWith({
      projectId: "project-1",
      projectName: "质量管理",
      category: "RAG",
    });
  });
});
