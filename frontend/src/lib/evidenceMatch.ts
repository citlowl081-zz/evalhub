type Item = {
  documentId: string;
  documentVersion: string;
  chunkId?: string;
  rank?: number;
};
export function copyRank(items: Item[], sources: unknown, quote?: string) {
  if (!quote?.trim() || !Array.isArray(sources)) return;
  return items.find(
    (i) =>
      i.chunkId &&
      sources.some(
        (s) =>
          s?.locator?.documentId === i.documentId &&
          s.locator.documentVersion === i.documentVersion &&
          s.locator.chunkId === i.chunkId &&
          s.locator.quote === quote,
      ),
  )?.rank;
}
