import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, type Page } from "../api/client";
import { OverviewPage } from "./OverviewPage";

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      token: "token",
      projectId: "project-1",
      projectName: "空项目",
      category: "测试",
    },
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

function renderPage() {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/runs/:runId" element={<div>Run 详情已打开</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function mockEmptyProject() {
  vi.spyOn(api, "listDatasets").mockResolvedValue(emptyPage());
  vi.spyOn(api, "listRuns").mockResolvedValue(emptyPage());
}

describe("overview golden path", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows the deterministic agent entry for an empty project", async () => {
    mockEmptyProject();

    renderPage();

    expect(
      await screen.findByRole("button", { name: /运行确定性 Agent 示例/ }),
    ).toBeTruthy();
    expect(screen.getByText(/DEMO \/ DETERMINISTIC_TEST_DOUBLE/)).toBeTruthy();
    expect(screen.getByText(/非真实模型/)).toBeTruthy();
    expect(screen.getByText(/非公司黄金集/)).toBeTruthy();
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

    expect(await screen.findByText("Run 详情已打开")).toBeTruthy();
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
    await waitFor(() => expect(screen.getByText("Run 详情已打开")).toBeTruthy());
  });
});
