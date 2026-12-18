export function linkedSample<T extends {traceId?: string}>(rows: T[] | undefined, id: string) {
  if (!id || !Array.isArray(rows)) return;
  const matches = rows.filter(row => row.traceId === id);
  return matches.length === 1 ? matches[0] : undefined;
}
