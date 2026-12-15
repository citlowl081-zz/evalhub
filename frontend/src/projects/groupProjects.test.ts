import { describe, expect, it } from "vitest";
import { defaultProject, groupProjects } from "./groupProjects";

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

  it("opens 海关 when it exists, otherwise the first project", () => {
    const projects = [
      { id: "preview", name: "customs-trace-preview", category: "海关" },
      { id: "main", name: "海关", category: "海关" },
    ];
    expect(defaultProject(projects)?.id).toBe("main");
    expect(defaultProject([{ id: "only", name: "附件", category: "海关" }])?.id).toBe("only");
    expect(defaultProject([])).toBeNull();
  });
});
