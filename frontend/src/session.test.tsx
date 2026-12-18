import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import {
  RECENT_PROJECT_STORAGE_KEY,
  SessionProvider,
  readRecentProject,
  useSession,
} from "./session";

function SessionProbe() {
  const { session, enter, openProject } = useSession();
  return (
    <>
      <span>{session?.projectId ?? "no-project"}</span>
      <button
        type="button"
        onClick={() => enter({ username: "admin", token: "session-secret" })}
      >
        登录
      </button>
      <button
        type="button"
        onClick={() =>
          openProject({
            projectId: "project-1",
            projectName: "质量管理",
            category: "RAG",
          })
        }
      >
        打开项目
      </button>
    </>
  );
}

describe("recent project persistence", () => {
  afterEach(() => {
    cleanup();
    localStorage.clear();
    sessionStorage.clear();
  });

  it("remembers the last opened project without persisting the session token", async () => {
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <SessionProvider>
          <SessionProbe />
        </SessionProvider>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "登录" }));
    await screen.findByText("no-project");
    fireEvent.click(screen.getByRole("button", { name: "打开项目" }));

    await waitFor(() => expect(screen.getByText("project-1")).toBeTruthy());
    expect(readRecentProject()).toEqual({
      projectId: "project-1",
      projectName: "质量管理",
      category: "RAG",
    });
    expect(localStorage.getItem(RECENT_PROJECT_STORAGE_KEY) ?? "").not.toContain("session-secret");
  });

  it("ignores malformed recent-project data", () => {
    localStorage.setItem(RECENT_PROJECT_STORAGE_KEY, "{broken");
    expect(readRecentProject()).toBeNull();
  });
});
