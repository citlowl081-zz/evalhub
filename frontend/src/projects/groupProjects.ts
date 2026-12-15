export type ProjectCard = {
  id: string;
  name: string;
  category: string;
};

export function defaultProject(projects: ProjectCard[]): ProjectCard | null {
  const usable = projects.filter((project) => project.id);
  return usable.find((project) => project.name === "海关") ?? usable[0] ?? null;
}

export function groupProjects(projects: ProjectCard[]): { category: string; projects: ProjectCard[] }[] {
  const groups = new Map<string, ProjectCard[]>();
  for (const project of projects) {
    const category = project.category || "未分类";
    const list = groups.get(category) ?? [];
    list.push(project);
    groups.set(category, list);
  }
  return [...groups.entries()].map(([category, items]) => ({ category, projects: items }));
}
