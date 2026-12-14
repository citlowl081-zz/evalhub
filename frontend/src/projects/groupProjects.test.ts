import { describe, expect, it } from "vitest";
import { groupProjects } from "./groupProjects";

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
});
