import { expect, it, vi } from 'vitest';
import { allCases, retrievalProblem } from './allCases';

it('identifies the invalid evidence row after the first page', () => {
  const rows = Array.from({ length: 21 }, () => ({ caseType: 'RAG', targetInput: { query: 'q' }, evaluationFieldNames: ['evidence'] }));
  rows[20].evaluationFieldNames = [];
  expect(retrievalProblem(rows)).toContain('21');
  expect(retrievalProblem(rows.slice(0, 20))).toBe('');
});

it('includes the invalid 21st sample in contract checks', async () => {
  const load = vi.fn(async (page: number) => ({
    data: page === 1 ? Array.from({ length: 20 }, (_, i) => ({ id: String(i), question: 'q' })) : [{ id: '20', question: '' }],
    pagination: { total: 21 },
  }));
  expect((await allCases(load))[20].question).toBe('');
  expect(load).toHaveBeenCalledTimes(2);
});

it('rejects truncated pages and repeated case IDs', async () => {
  for (const data of [[], [{ id: 'one' }]]) {
    await expect(allCases(async page => ({ data: page === 1 ? [{ id: 'one' }] : data, pagination: { total: 2 } }))).rejects.toThrow();
  }
});
