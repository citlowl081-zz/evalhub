import { useEffect, useMemo, useState } from "react";
import { asRecord, numberOrNull, text } from "../lib/display";
import { PayloadView } from "./PayloadView";

type RetrievalStage = {
  key: string;
  label: string;
  items: unknown[];
};

const STAGES: { key: string; label: string }[] = [
  { key: "initialItems", label: "初检" },
  { key: "fusedItems", label: "融合" },
  { key: "rerankedItems", label: "重排" },
  { key: "finalContextItems", label: "最终上下文" },
  { key: "items", label: "最终结果" },
];

export function RetrievalView({ retrieval }: { retrieval: unknown }) {
  const record = asRecord(retrieval);
  const stages = useMemo<RetrievalStage[]>(() => {
    if (!record) {
      return [];
    }
    const candidates = STAGES.flatMap((stage) => {
      const value = record[stage.key];
      return Array.isArray(value) && value.length > 0
        ? [{ ...stage, items: value }]
        : [];
    });
    const withoutDuplicateItems =
      candidates.length > 1 && candidates.some((stage) => stage.key === "finalContextItems")
        ? candidates.filter((stage) => stage.key !== "items" || !record.finalContextItems)
        : candidates;
    if (withoutDuplicateItems.length > 0) {
      return withoutDuplicateItems;
    }
    const items = record.items;
    return Array.isArray(items) ? [{ key: "items", label: "最终结果", items }] : [];
  }, [record]);

  const preferred =
    stages.find((stage) => stage.key === "rerankedItems")?.key ??
    stages.find((stage) => stage.key === "finalContextItems")?.key ??
    stages.find((stage) => stage.key === "items")?.key ??
    stages[0]?.key ??
    "";
  const [activeKey, setActiveKey] = useState(preferred);
  useEffect(() => {
    if (!stages.some((stage) => stage.key === activeKey)) {
      setActiveKey(preferred);
    }
  }, [activeKey, preferred, stages]);

  if (!record) {
    return null;
  }
  const active = stages.find((stage) => stage.key === activeKey) ?? stages[0] ?? null;
  const topK = numberOrNull(record.topK);
  const generationContexts = Array.isArray(record.actualGenerationContexts)
    ? record.actualGenerationContexts
    : [];
  return (
    <section className="retrieval-view" aria-label="检索结果">
      <header className="retrieval-head">
        <div>
          <span className="trace-kicker">检索证据</span>
          <h3 className="retrieval-title">检索结果</h3>
        </div>
        {topK !== null ? <span className="retrieval-topk">Top {topK}</span> : null}
      </header>
      {stages.length > 0 ? (
        <>
          <div className="retrieval-tabs" role="tablist" aria-label="检索阶段">
            {stages.map((stage) => (
              <button
                key={stage.key}
                type="button"
                role="tab"
                aria-selected={active?.key === stage.key}
                className={active?.key === stage.key ? "active" : ""}
                onClick={() => setActiveKey(stage.key)}
              >
                {stage.label}
                <span>{stage.items.length}</span>
              </button>
            ))}
          </div>
          <div className="retrieval-items" role="tabpanel">
            {active?.items.map((raw, index) => (
              <RetrievalItem key={`${active.key}-${index}`} item={raw} index={index} />
            ))}
          </div>
        </>
      ) : (
        <p className="retrieval-empty">已采集检索结果，返回 0 条。空检索不会被画成失败。</p>
      )}
      {generationContexts.length > 0 ? (
        <details className="retrieval-contexts">
          <summary>实际生成上下文 {generationContexts.length} 条</summary>
          <PayloadView title="实际生成上下文" tone="meta" value={generationContexts} />
        </details>
      ) : null}
    </section>
  );
}

function RetrievalItem({ item, index }: { item: unknown; index: number }) {
  const row = asRecord(item) ?? {};
  const rank = numberOrNull(row.rank) ?? index + 1;
  const score = numberOrNull(row.score);
  const document = text(row.documentId) || text(row.documentName) || text(row.itemId) || "未命名文档";
  const chunk = text(row.chunkId);
  const version = text(row.documentVersion);
  const content = row.content ?? row.text ?? row;
  return (
    <details className="retrieval-item" open={index === 0}>
      <summary>
        <span className="retrieval-rank">#{rank}</span>
        <strong>{document}</strong>
        {score !== null ? <span className="retrieval-score">{score.toFixed(3)}</span> : null}
        <span className="retrieval-open">内容</span>
      </summary>
      <div className="retrieval-item-body">
        {chunk || version ? (
          <div className="retrieval-meta">
            {chunk ? <span>切片 {chunk}</span> : null}
            {version ? <span>版本 {version}</span> : null}
          </div>
        ) : null}
        <PayloadView title="命中内容" tone="meta" value={content} />
      </div>
    </details>
  );
}
