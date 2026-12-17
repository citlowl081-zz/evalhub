export function scenarioSummary(rows: { scenario: string; status: string }[]) {
  const groups = new Map<
    string,
    { name: string; hits: number; valid: number; total: number }
  >();
  for (const { scenario: name, status } of rows) {
    const group = groups.get(name) ?? { name, hits: 0, valid: 0, total: 0 };
    group.total++;
    if (status === "命中") group.hits++;
    if (status === "命中" || status === "未命中") group.valid++;
    groups.set(name, group);
  }
  return Array.from(groups.values());
}
