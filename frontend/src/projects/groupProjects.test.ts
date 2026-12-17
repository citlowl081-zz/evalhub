import { describe, expect, it } from "vitest";
import { groupProjects, projectById, projectViews, visibleProjectViews } from "./groupProjects";

describe("groupProjects", () => {
  it("keeps projects under their category", () => {
    const groups = groupProjects([
      { id: "1", name: "海关", category: "海关" },
      { id: "2", name: "附件", category: "海关" },
      { id: "3", name: "其他", category: "通用" },
    ]);
    expect(groups.map((group) => group.category)).toEqual(["海关", "通用"]);
    expect(groups[0]?.projects.map((item) => item.name)).toEqual(["海关", "附件"]);
  });

  it("only returns an explicitly selected project and never falls back to the oldest one", () => {
    const projects = [
      { id: "preview", name: "customs-trace-preview", category: "海关" },
      { id: "main", name: "海关", category: "海关" },
    ];
    expect(projectById(projects, "main")?.id).toBe("main");
    expect(projectById(projects, "missing")).toBeNull();
    expect(projectById([], "main")).toBeNull();
  });

  it("turns automated project ids into readable labels and keeps formal projects first", () => {
    const localTime = (hour: number, minute: number, second: number) =>
      new Date(2026, 11, 10, hour, minute, second).toISOString();
    const views = projectViews([
      {
        id: "e2e",
        name: "phase1b-e2e-1796901975",
        category: "未分类",
        createdAt: localTime(19, 26, 15),
      },
      {
        id: "debug",
        name: "debug-1796901996093260000",
        category: "未分类",
        createdAt: localTime(19, 26, 36),
      },
      {
        id: "rag-old",
        name: "RAG-base-1797240577838",
        category: "海关",
        createdAt: localTime(17, 29, 37),
      },
      {
        id: "electric",
        name: "电气知识库检索评测",
        category: "电气",
        createdAt: localTime(14, 57, 4),
      },
      {
        id: "demo",
        name: "RAG 客户演示 · 知识库问答",
        category: "客户演示",
        createdAt: localTime(20, 43, 12),
      },
    ]);

    expect(views.map((item) => item.id)).toEqual([
      "electric",
      "demo",
      "debug",
      "e2e",
      "rag-old",
    ]);
    expect(views[0]).toMatchObject({
      displayName: "电气知识库检索评测",
      automated: false,
      optionLabel: "知识库 / 电气知识库检索评测",
    });
    expect(views[1]).toMatchObject({
      displayName: "客户演示 · 知识库问答",
      optionLabel: "客户演示 · 知识库问答",
    });
    expect(views[2]).toMatchObject({
      automated: true,
      displayName: "调试 · 12-10 19:26",
      optionLabel: "调试 · 12-10 19:26",
    });
    expect(views[3]?.displayName).toBe("Phase 1B E2E · 12-10 19:26");
    expect(views[3]?.displayName).not.toContain("1796901975");
    expect(views[3]?.searchText).toContain("phase1b-e2e-1796901975");
    expect(views[4]?.displayName).toBe("知识库联调 · 12-10 17:29");
  });

  it("hides automated projects unless requested or matched by search", () => {
    const views = projectViews([
      { id: "electric", name: "电气知识库检索评测", category: "电气" },
      {
        id: "e2e",
        name: "phase1b-e2e-1796901975",
        category: "未分类",
        createdAt: "2026-12-10T11:26:15Z",
      },
      {
        id: "debug",
        name: "debug-1796901996093260000",
        category: "未分类",
        createdAt: "2026-12-10T11:26:36Z",
      },
    ]);

    expect(
      visibleProjectViews(views, { showAutomated: false, query: "", selectedId: "e2e" }).map(
        (item) => item.id,
      ),
    ).toEqual(["electric", "e2e"]);
    expect(
      visibleProjectViews(views, { showAutomated: true, query: "", selectedId: null }).map(
        (item) => item.id,
      ),
    ).toEqual(["electric", "debug", "e2e"]);
    expect(
      visibleProjectViews(views, {
        showAutomated: false,
        query: "1796901975",
        selectedId: null,
      }).map((item) => item.id),
    ).toEqual(["e2e"]);
  });
});
