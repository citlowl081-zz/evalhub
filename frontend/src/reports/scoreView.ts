export function shownScore(row: {
  status?: string;
  value?: number | null;
  normalized?: number | null;
}): number | null {
  const status = row.status ?? "";
  if (
    status === "NOT_APPLICABLE" ||
    status === "DATA_MISSING" ||
    status === "JUDGE_ERROR" ||
    status === "EVALUATOR_ERROR"
  ) {
    return null;
  }
  if (typeof row.normalized === "number") {
    return row.normalized;
  }
  return typeof row.value === "number" ? row.value : null;
}

export function reasonPoints(reason: string): string[] {
  const body = reason.trim();
  if (!body) {
    return [];
  }
  const parts = body
    .split(/(?:\s+|(?<=[。；;！？!?]))(?=\d+\.\s?\D)/)
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length < 2) {
    return [body];
  }
  return parts.map((part) => part.replace(/^\d+\.\s*/, ""));
}
