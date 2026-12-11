import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, apiUrl, errorFromResponse, setUnauthorizedHandler } from "./client";

describe("api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setUnauthorizedHandler(() => undefined);
  });

  it("builds project-scoped urls without dropping the query", () => {
    expect(apiUrl("/api/v1/projects/p1/runs", { page: 2, status: "RUNNING" })).toBe(
      "/api/v1/projects/p1/runs?page=2&status=RUNNING",
    );
  });

  it("reads the platform error envelope", () => {
    const error = errorFromResponse(new Response(null, { status: 403, statusText: "Forbidden" }), {
      error: { code: "PROJECT_MISMATCH", message: "project token mismatch", requestId: "req-1" },
    });
    expect(error.status).toBe(403);
    expect(error.code).toBe("PROJECT_MISMATCH");
    expect(error.requestId).toBe("req-1");
  });

  it("clears the session on 401 and does not echo the token", async () => {
    const cleared = vi.fn();
    setUnauthorizedHandler(cleared);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ error: { code: "INVALID_TOKEN", message: "invalid project token" } }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    await expect(
      apiRequest("GET", "/api/v1/projects/p1", { token: "project-token-value" }),
    ).rejects.toMatchObject({ status: 401 });
    expect(cleared).toHaveBeenCalledOnce();
    expect(JSON.stringify(cleared.mock.calls)).not.toContain("project-token-value");
  });
});
