import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api/client";
import { ExperimentsPage } from "./ExperimentsPage";

vi.mock("../session", () => ({
  useSession: () => ({
    session: {
      token: "token",
      projectId: "project-1",
    },
  }),
}));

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
      <MemoryRouter>
        <ExperimentsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("experiments page", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("explains how to continue when the project has no runs", async () => {
    vi.spyOn(api, "runBoard").mockResolvedValue({
      data: [],
      pagination: {
        page: 1,
        pageSize: 100,
        hasMore: false,
        total: 0,
      },
      laneCounts: {},
      statusCounts: {},
    });

    renderPage();

    expect(await screen.findByText("当前项目还没有评测任务")).toBeTruthy();
    expect(screen.getByRole("button", { name: "创建评测" })).toBeTruthy();
  });
});
