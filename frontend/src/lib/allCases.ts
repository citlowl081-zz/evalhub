import type { JsonRecord } from '../api/client';

type CasePage = { data: JsonRecord[]; pagination: { total: number } };

export function retrievalProblem(rows: JsonRecord[]) {
  for (const [index, row] of rows.entries()) {
    const input = row.targetInput as JsonRecord | undefined;
    if (typeof input?.query !== 'string' || !input.query.trim()) {
      return `第 ${index + 1} 条缺少检索问题`;
    }
    if (!Array.isArray(row.evaluationFieldNames) || !row.evaluationFieldNames.includes('evidence')) {
      return `第 ${index + 1} 条缺少标准检索证据`;
    }
  }
  return '';
}

export async function allCases(load: (page: number) => Promise<CasePage>) {
  const rows: JsonRecord[] = [];
  const seen = new Set<string>();
  let total: number | undefined;
  for (let page = 1; ; page++) {
    const result = await load(page);
    total ??= result.pagination.total;
    if (!Number.isSafeInteger(total) || result.pagination.total !== total ||
        !result.data.length || rows.length + result.data.length > total) {
      throw new Error('用例为空或分页不完整，请重新加载数据集');
    }
    for (const row of result.data) {
      const id = String(row.caseKey ?? row.id ?? '').trim();
      if (!id || seen.has(id)) throw new Error(`第 ${rows.length + 1} 条用例编号缺失或重复`);
      seen.add(id);
      rows.push(row);
    }
    if (rows.length === total) return rows;
  }
}
