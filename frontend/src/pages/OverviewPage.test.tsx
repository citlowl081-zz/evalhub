import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type Page } from "../api/client";
import { OverviewPage } from "./OverviewPage";

const sessionState = vi.hoisted(() => ({
  current: {
    token: "token",
    projectId: "project-1",
    projectName: "空项目",
    category: "测试",
  },
}));

vi.mock("../session", () => ({
  useSession: () => ({
    session: sessionState.current,
  }),
}));

vi.mock("../components/CapabilityCharts", () => ({
  CapabilityCharts: () => <div>评估能力图</div>,
}));

function emptyPage(): Page<Record<string, unknown>> {
  return {
    data: [],
    pagination: {
      page: 1,
      pageSize: 100,
      hasMore: false,
      total: 0,
    },
  };
}

function renderPage(strict = false) {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  const tree = (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/runs" element={<RunsProbe />} />
          <Route path="/runs/:runId" element={<RunDetailProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { client, ...render(strict ? <StrictMode>{tree}</StrictMode> : tree) };
}

function mockEmptyProject() {
  vi.spyOn(api, "listDatasets").mockResolvedValue(emptyPage());
  vi.spyOn(api, "listRuns").mockResolvedValue(emptyPage());
  vi.spyOn(api, "runBoard").mockResolvedValue({
    ...emptyPage(),
    laneCounts: { ALL: 0 },
    statusCounts: {},
  });
}

function RunDetailProbe() {
  const location = useLocation();
  return <div>Run 详情已打开 {location.search}</div>;
}

function RunsProbe() {
  const location = useLocation();
  return <div>流水线已打开 {location.search}</div>;
}

describe("overview golden path", () => {
  beforeEach(() => {
    sessionState.current = {
      token: "token",
      projectId: "project-1",
      projectName: "空项目",
      category: "测试",
    };
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows the deterministic agent entry for an empty project", async () => {
    mockEmptyProject();

    renderPage();
    expect(await screen.findByRole("button", { name: "创建测评" })).toBeTruthy();

    expect(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    ).toBeTruthy();
    expect(screen.getByText(/DEMO \/ DETERMINISTIC_TEST_DOUBLE/)).toBeTruthy();
    expect(screen.getByText(/非真实模型/)).toBeTruthy();
    expect(screen.getByText(/非公司黄金集/)).toBeTruthy();
    expect(screen.queryByText(/海关可比分析/)).toBeNull();
  });

  it.each([
    ["RAG", "创建知识库测评", "module=RAG"],
    ["AGENT", "创建 Agent 测评", "module=AGENT"],
    ["LLM", "创建通用 LLM 测评", "module=LLM"],
  ])("routes a %s project to the matching run creation flow", async (category, label, query) => {
    sessionState.current = { ...sessionState.current, category };
    mockEmptyProject();

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: label }));

    expect(await screen.findByText(new RegExp(`流水线已打开.*${query}`))).toBeTruthy();
  });

  it.each(["RAG", "LLM"])("keeps the Agent demo entry out of a %s project", async (category) => {
    sessionState.current = { ...sessionState.current, category };
    mockEmptyProject();

    renderPage();

    expect(await screen.findByText("还没有测评。")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /运行确定性 Agent 示例/ })).toBeNull();
    expect(screen.queryByText(/DEMO \/ DETERMINISTIC_TEST_DOUBLE/)).toBeNull();
  });

  it("uses the canonical pipeline title for recent runs", async () => {
    const row = {
      id: "run-1",
      pipelineCode: "PL-0001",
      name: "旧的自由名称",
      canonicalName: "PL-0001 · 知识库 · 质量管理 v1 · 检索评测",
      status: "COMPLETED",
      averageScore: 0.8,
    };
    vi.spyOn(api, "listDatasets").mockResolvedValue(emptyPage());
    vi.spyOn(api, "listRuns").mockResolvedValue({
      ...emptyPage(),
      data: [row],
      pagination: { page: 1, pageSize: 1, hasMore: false, total: 1 },
    });
    vi.spyOn(api, "runBoard").mockResolvedValue({
      ...emptyPage(),
      data: [row],
      pagination: { page: 1, pageSize: 30, hasMore: false, total: 1 },
      laneCounts: { ALL: 1, RAG: 1 },
      statusCounts: { COMPLETED: 1 },
    });

    renderPage();

    expect(await screen.findByText(row.canonicalName)).toBeTruthy();
    expect(screen.queryByText(row.name)).toBeNull();
  });

  it("shows an Agent evaluation process instead of the customs task-flow example", async () => {
    sessionState.current = { ...sessionState.current, category: "AGENT" };
    mockEmptyProject();

    renderPage();

    expect(await screen.findByText("隔离执行")).toBeTruthy();
    expect(screen.queryByText(/海关可比分析/)).toBeNull();
  });

  it("bootstraps agent_demo, creates a run and navigates to its detail", async () => {
    mockEmptyProject();
    const bootstrap = vi.spyOn(api, "bootstrap").mockResolvedValue({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });
    const createRun = vi.spyOn(api, "createRun").mockResolvedValue({ id: "run-1" });

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );

    expect(await screen.findByText(/Run 详情已打开 \?tab=agent/)).toBeTruthy();
    expect(bootstrap).toHaveBeenCalledWith("token", "project-1", "agent_demo");
    expect(createRun).toHaveBeenCalledWith(
      "token",
      "project-1",
      expect.objectContaining({
        name: "确定性 Agent Golden Path",
        benchmarkVersionId: "benchmark-version-1",
        targetVersionId: "target-version-1",
        maxConcurrency: 2,
        timeoutSeconds: 30,
        maxAttempts: 1,
        evaluatorMaxAttempts: 1,
        seed: 42,
      }),
      expect.any(String),
    );
  });

  it("keeps the mounted guard active after StrictMode effect replay", async () => {
    mockEmptyProject();
    vi.spyOn(api, "bootstrap").mockResolvedValue({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });
    const createRun = vi.spyOn(api, "createRun").mockResolvedValue({ id: "run-1" });

    renderPage(true);
    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );

    await waitFor(() => expect(createRun).toHaveBeenCalledOnce());
    expect(await screen.findByText(/Run 详情已打开 \?tab=agent/)).toBeTruthy();
  });

  it("shows Bootstrap errors without navigating", async () => {
    mockEmptyProject();
    vi.spyOn(api, "bootstrap").mockRejectedValue(
      new DOMException("bootstrap timed out", "TimeoutError"),
    );
    const createRun = vi.spyOn(api, "createRun");

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText(/请求超时/)).toBeTruthy();
    expect(screen.queryByText("Run 详情已打开")).toBeNull();
    expect(createRun).not.toHaveBeenCalled();
  });

  it("shows Run creation errors without navigating", async () => {
    mockEmptyProject();
    vi.spyOn(api, "bootstrap").mockResolvedValue({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });
    vi.spyOn(api, "createRun").mockRejectedValue(new Error("run timeout"));

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText("Run 详情已打开")).toBeNull();
  });

  it("does not start a second flow while the first one is loading", async () => {
    mockEmptyProject();
    let resolveBootstrap: ((value: Record<string, unknown>) => void) | undefined;
    const bootstrap = vi.spyOn(api, "bootstrap").mockReturnValue(
      new Promise((resolve) => {
        resolveBootstrap = resolve;
      }),
    );
    vi.spyOn(api, "createRun").mockResolvedValue({ id: "run-1" });

    renderPage();
    const button = await screen.findByRole("button", {
      name: /运行确定性 Agent 示例/,
    });
    fireEvent.click(button);
    fireEvent.click(button);

    expect(bootstrap).toHaveBeenCalledTimes(1);
    resolveBootstrap?.({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });
    await waitFor(() => expect(screen.getByText(/Run 详情已打开 \?tab=agent/)).toBeTruthy());
  });

  it("does not create a Run or navigate when the project changes during Bootstrap", async () => {
    mockEmptyProject();
    let resolveBootstrap: ((value: Record<string, unknown>) => void) | undefined;
    vi.spyOn(api, "bootstrap").mockReturnValue(
      new Promise((resolve) => {
        resolveBootstrap = resolve;
      }),
    );
    const createRun = vi.spyOn(api, "createRun");
    const view = renderPage();

    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );
    sessionState.current = {
      ...sessionState.current,
      projectId: "project-2",
      projectName: "另一个项目",
    };
    view.rerender(
      <QueryClientProvider client={view.client}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/runs/:runId" element={<RunDetailProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    resolveBootstrap?.({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });

    await waitFor(() => expect(screen.queryByText(/Run 详情已打开/)).toBeNull());
    expect(createRun).not.toHaveBeenCalled();
  });

  it("does not reuse a Bootstrap result from a previous project", async () => {
    mockEmptyProject();
    let resolveFirstBootstrap: ((value: Record<string, unknown>) => void) | undefined;
    const bootstrap = vi
      .spyOn(api, "bootstrap")
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveFirstBootstrap = resolve;
        }),
      )
      .mockResolvedValueOnce({
        benchmarkVersionId: "benchmark-version-2",
        targetVersionId: "target-version-2",
      });
    const createRun = vi.spyOn(api, "createRun").mockResolvedValue({ id: "run-2" });
    const view = renderPage();

    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );
    sessionState.current = {
      ...sessionState.current,
      projectId: "project-2",
      projectName: "另一个项目",
    };
    view.rerender(
      <QueryClientProvider client={view.client}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/runs/:runId" element={<RunDetailProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    resolveFirstBootstrap?.({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });
    await waitFor(() => expect(createRun).not.toHaveBeenCalled());

    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );

    await waitFor(() => expect(bootstrap).toHaveBeenCalledTimes(2));
    expect(bootstrap).toHaveBeenLastCalledWith("token", "project-2", "agent_demo");
    expect(createRun).toHaveBeenCalledWith(
      "token",
      "project-2",
      expect.objectContaining({
        benchmarkVersionId: "benchmark-version-2",
        targetVersionId: "target-version-2",
      }),
      expect.any(String),
    );
  });

  it("does not navigate when the project changes while Run creation is pending", async () => {
    mockEmptyProject();
    vi.spyOn(api, "bootstrap").mockResolvedValue({
      benchmarkVersionId: "benchmark-version-1",
      targetVersionId: "target-version-1",
    });
    let resolveCreateRun: ((value: Record<string, unknown>) => void) | undefined;
    const createRun = vi.spyOn(api, "createRun").mockReturnValue(
      new Promise((resolve) => {
        resolveCreateRun = resolve;
      }),
    );
    const view = renderPage();

    fireEvent.click(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    );
    await waitFor(() => expect(createRun).toHaveBeenCalledOnce());

    sessionState.current = {
      ...sessionState.current,
      projectId: "project-2",
      projectName: "另一个项目",
    };
    view.rerender(
      <QueryClientProvider client={view.client}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/runs/:runId" element={<RunDetailProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    resolveCreateRun?.({ id: "run-1" });

    await waitFor(() => expect(screen.queryByText(/Run 详情已打开/)).toBeNull());
  });
});
