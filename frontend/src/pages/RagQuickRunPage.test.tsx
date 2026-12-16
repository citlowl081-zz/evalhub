import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { RagQuickRunPage } from "./RagQuickRunPage";

const current = vi.hoisted(() => ({ token: "t", projectId: "p" }));
vi.mock("../session", () => ({
  useSession: () => ({ session: current }),
}));
afterEach(() => {
  current.projectId = "p";
  cleanup();
  vi.restoreAllMocks();
});

it("abandons an outstanding compatibility check when projects change", async () => {
  vi.spyOn(api, "bootstrap").mockResolvedValue({
    baselineIds: ["e"],
    availableIds: ["e"],
    ragMode: "END_TO_END",
    benchmarkVersionId: "b",
    targetVersionId: "target",
  });
  vi.spyOn(api, "listJudgeConfigs").mockResolvedValue([]);
  vi.spyOn(api, "listEvaluators").mockResolvedValue([{ id: "e", name: "mrr" }]);
  let finish!: () => void;
  const pending = new Promise<{ incompatibleMetrics: never[] }>((resolve) => {
    finish = () => resolve({ incompatibleMetrics: [] });
  });
  const check = vi.spyOn(api, "checkCompatibility").mockReturnValue(pending);
  const create = vi.spyOn(api, "createRun");
  const client = new QueryClient();
  const tree = () => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <RagQuickRunPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const page = render(tree());
  expect(screen.getByRole("heading", { name: "知识库快速评测" })).toBeTruthy();
  fireEvent.click(screen.getByText("准备评测资产"));
  await screen.findByLabelText("mrr");
  fireEvent.click(screen.getByText("开始评测"));
  expect(check).toHaveBeenCalledOnce();
  current.projectId = "another";
  page.rerender(tree());
  finish();
  await pending;
  expect(create).not.toHaveBeenCalled();
  expect(screen.getByText("准备评测资产")).toBeTruthy();
});

it("submits exactly the checked baseline once without Judge", async () => {
  vi.spyOn(api, "bootstrap").mockResolvedValue({
    caseCount: 8,
    targetVersionId: "target",
    benchmarkVersionId: "bench",
    ragMode: "END_TO_END",
    baselineIds: ["e"],
    availableIds: ["e", "r"],
  });
  vi.spyOn(api, "listEvaluators").mockResolvedValue([
    { id: "e", name: "mrr" },
    { id: "r", name: "ragas_faithfulness" },
  ]);
  vi.spyOn(api, "listJudgeConfigs").mockResolvedValue([]);
  const check = vi.spyOn(api, "checkCompatibility").mockResolvedValue({ incompatibleMetrics: [] });
  const create = vi.spyOn(api, "createRun").mockResolvedValue({ id: "run" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <RagQuickRunPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("准备评测资产"));
  expect(((await screen.findByLabelText("mrr")) as HTMLInputElement).checked).toBe(true);
  expect((screen.getByLabelText("ragas_faithfulness") as HTMLInputElement).disabled).toBe(true);
  const start = screen.getByText("开始评测");
  fireEvent.click(start);
  fireEvent.click(start);
  await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
  expect(check.mock.calls[0][3]).toMatchObject({
    evaluatorVersionIds: ["e"],
    judgeConfigVersionIds: [],
    ragMode: "END_TO_END",
  });
  expect(create).toHaveBeenCalledWith(
    "t",
    "p",
    expect.objectContaining(check.mock.calls[0][3]),
    expect.any(String),
  );
});

it("uses the extended frozen version after Judge verification and blocks incompatible submissions", async () => {
  vi.spyOn(api, "bootstrap").mockResolvedValue({
    baselineIds: ["e"],
    availableIds: ["e", "r"],
    ragMode: "END_TO_END",
    benchmarkVersionId: "b",
    ragasBenchmarkVersionId: "ext",
    targetVersionId: "t",
  });
  vi.spyOn(api, "listEvaluators").mockResolvedValue([
    { id: "e", name: "mrr" },
    { id: "r", name: "ragas_context_recall" },
  ]);
  vi.spyOn(api, "listJudgeConfigs").mockResolvedValue([
    { id: "judge", name: "Mock", providerVersionId: "provider" },
  ]);
  vi.spyOn(api, "testJudge").mockResolvedValue({ status: "PASSED" });
  const check = vi.spyOn(api, "checkCompatibility").mockResolvedValue({ incompatibleMetrics: [] });
  const create = vi
    .spyOn(api, "createRun")
    .mockRejectedValueOnce(new DOMException("timeout", "TimeoutError"))
    .mockResolvedValue({ id: "run" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <RagQuickRunPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("准备评测资产"));
  await screen.findByText(/Mock/);
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "judge" } });
  fireEvent.click(screen.getByText("测试 Judge 连接"));
  await screen.findByText("连接通过");
  fireEvent.click(screen.getByLabelText("ragas_context_recall"));
  const start = screen.getByText("开始评测");
  fireEvent.click(start);
  await screen.findByText(/限定时间/);
  fireEvent.click(start);
  await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
  expect(create.mock.calls[0][3]).toBe(create.mock.calls[1][3]);
  expect(create.mock.calls[0][2]).toMatchObject({
    judgeConfigVersionIds: ["judge"],
    evaluatorVersionIds: ["e", "r"],
    benchmarkVersionId: "ext",
  });
  const button = (await screen.findByRole("button", { name: /开始评测/ })) as HTMLButtonElement;
  await waitFor(() => expect(button.disabled).toBe(false));
  check.mockResolvedValue({ incompatibleMetrics: [{ name: "mrr", reasons: ["missing fields"] }] });
  fireEvent.click(button);
  await screen.findByText(/missing fields/);
  expect(create).toHaveBeenCalledTimes(2);
  expect(button.disabled).toBe(true);
});
