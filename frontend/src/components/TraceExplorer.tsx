import { useEffect, useMemo, useState } from "react";
import type { JsonRecord } from "../api/client";
import { asRecord, text } from "../lib/display";
import { SafeJson } from "./States";

type TraceRow = {
  id: string;
  name: string;
  kind: "llm" | "tool" | "agent" | "other";
  depth: number;
  start: number | null;
  duration: number | null;
  input: unknown;
  output: unknown;
  evidence: unknown;
  status: string;
};

const SAMPLE_ROWS: TraceRow[] = [
  { id: "agent", name: "售后退款 Agent", kind: "agent", depth: 0, start: 0, duration: 8, input: null, output: null, evidence: null, status: "OK" },
  { id: "llm-1", name: "LLM Call", kind: "llm", depth: 1, start: 0.2, duration: 1.6, input: { messages: ["查询订单并申请退款"] }, output: { tool: "查询订单" }, evidence: null, status: "OK" },
  { id: "tool-1", name: "查询订单", kind: "tool", depth: 1, start: 2, duration: 0.8, input: { order_id: "demo_order" }, output: { status: "paid" }, evidence: null, status: "OK" },
  { id: "tool-2", name: "查询退款规则", kind: "tool", depth: 1, start: 3, duration: 0.7, input: {}, output: { window: "7d" }, evidence: null, status: "OK" },
  { id: "llm-2", name: "LLM Call", kind: "llm", depth: 1, start: 3.9, duration: 1.4, input: null, output: { tool: "创建退款申请" }, evidence: null, status: "OK" },
  {
    id: "tool-3",
    name: "创建退款申请",
    kind: "tool",
    depth: 1,
    start: 5.4,
    duration: 1.1,
    input: { order_id: "demo_order", reason: "售后退款" },
    output: { refund_request: "created" },
    evidence: { spanId: "tool-3" },
    status: "OK",
  },
  { id: "tool-4", name: "查询退款状态", kind: "tool", depth: 1, start: 6.7, duration: 0.6, input: { order_id: "demo_order" }, output: { status: "pending" }, evidence: null, status: "OK" },
  { id: "final", name: "Final Response", kind: "other", depth: 1, start: 7.5, duration: 0.4, input: null, output: { answer: "已创建退款申请" }, evidence: null, status: "OK" },
];

const SAMPLE_DIFF: { path: string; change: "add" | "remove" | "change"; detail?: string }[] = [
  { path: "refund_request", change: "add" },
];

export function TraceExplorer({
  trace,
  sampleWhenEmpty = false,
}: {
  trace: JsonRecord | null;
  sampleWhenEmpty?: boolean;
}) {
  const realRows = useMemo(() => rowsFromTrace(trace), [trace]);
  const usingSample = sampleWhenEmpty && realRows.length === 0;
  const rows = usingSample ? SAMPLE_ROWS : realRows;
  const [selectedId, setSelectedId] = useState(usingSample ? "tool-3" : rows[0]?.id ?? "");
  useEffect(() => {
    setSelectedId(usingSample ? "tool-3" : realRows[0]?.id ?? "");
  }, [usingSample, realRows]);
  const selected = rows.find((row) => row.id === selectedId) ?? rows[0] ?? null;
  const [tab, setTab] = useState<"input" | "output" | "evidence">("input");
  const diff = usingSample ? SAMPLE_DIFF : diffLines(asRecord(asRecord(trace?.environment)?.diff));

  return (
    <div>
      <div className="trace-shell">
        <aside className="trace-tree">
          <div className="trace-kicker">TRACE TREE</div>
          {rows.length === 0 ? <p className="muted">这条执行没有 Trace。页面不会根据回答补造轨迹。</p> : null}
          {rows.map((row) => (
            <button
              key={row.id}
              className={`trace-node${selected?.id === row.id ? " selected" : ""}${row.status === "ERROR" ? " error" : ""}`}
              style={{ paddingLeft: 8 + row.depth * 14 }}
              onClick={() => setSelectedId(row.id)}
            >
              <span>{kindMark(row.kind)}</span>
              {row.name}
            </button>
          ))}
        </aside>
        <section className="trace-main">
          <div className="trace-kicker">SPAN TIMELINE</div>
          <Timeline rows={rows} selectedId={selected?.id ?? ""} onSelect={setSelectedId} />
          <div className="legend">
            <span><i className="dot" style={{ background: "#5b8def" }} />LLM</span>
            <span><i className="dot" style={{ background: "#3cbea0" }} />Tool</span>
          </div>
          {selected ? (
            <div>
              <h3>{selected.name}</h3>
              <div className="legend">
                {(["input", "output", "evidence"] as const).map((item) => (
                  <button key={item} className={tab === item ? "trace-node selected" : "trace-node"} onClick={() => setTab(item)}>
                    {item === "input" ? "Input" : item === "output" ? "Output" : "Evidence"}
                  </button>
                ))}
              </div>
              <SafeJson value={tab === "input" ? selected.input : tab === "output" ? selected.output : selected.evidence} />
            </div>
          ) : null}
          <h3>Environment State Diff</h3>
          {diff.length === 0 ? <p className="muted">未采集状态差异。</p> : null}
          {diff.map((item) => (
            <div key={item.path} className={item.change === "remove" ? "diff-remove" : "diff-add"}>
              {item.change === "remove" ? "− " : "+ "}
              {item.path}
              {item.detail ? ` ${item.detail}` : ""}
            </div>
          ))}
          <p className="muted">关联任务终态验证与评分证据</p>
        </section>
      </div>
      <p className="disclaimer">
        {usingSample
          ? "Agent Trace 分析界面概念示意，轨迹和参数仅用于说明布局，不代表实际模型运行结果。"
          : "节点、参数和状态差异来自已保存的 ExecutionResult。未采集字段保持为空。"}
      </p>
    </div>
  );
}

function Timeline({
  rows,
  selectedId,
  onSelect,
}: {
  rows: TraceRow[];
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  const positioned = positionRows(rows);
  return (
    <div className="gantt">
      {positioned.map((row) => (
        <button key={row.id} className="gantt-row" onClick={() => onSelect(row.id)} style={{ display: "block", width: "100%", border: 0, background: "transparent", padding: 0 }}>
          <span
            className={`gantt-bar ${row.kind}`}
            style={{
              left: `${row.left}%`,
              width: `${row.width}%`,
              outline: row.id === selectedId ? "2px solid #2f6fed" : undefined,
            }}
          />
        </button>
      ))}
    </div>
  );
}

function positionRows(rows: TraceRow[]): (TraceRow & { left: number; width: number })[] {
  if (rows.length === 0) {
    return [];
  }
  const known = rows.filter((row) => row.start !== null);
  const min = known.length > 0 ? Math.min(...known.map((row) => row.start ?? 0)) : 0;
  const max = Math.max(
    ...rows.map((row, index) => (row.start ?? index) + (row.duration ?? 1)),
    min + 1,
  );
  const span = max - min;
  return rows.map((row, index) => {
    const start = row.start ?? index;
    const duration = row.duration ?? 1;
    return {
      ...row,
      left: ((start - min) / span) * 100,
      width: Math.max(3, (duration / span) * 100),
    };
  });
}

function rowsFromTrace(trace: JsonRecord | null): TraceRow[] {
  const timeline = asRecord(trace?.trace)?.timeline;
  const items = Array.isArray(timeline) ? timeline : [];
  const toolCalls = Array.isArray(trace?.toolCalls) ? trace.toolCalls : [];
  return items.map((item, index) => {
    const row = asRecord(item) ?? {};
    const kind = kindOf(text(row.spanType));
    const started = Date.parse(text(row.startedAt));
    const tool = toolCalls.map(asRecord).find((call) => text(call?.name) === text(row.name) || text(call?.toolName) === text(row.name));
    return {
      id: text(row.spanId) || `span-${index}`,
      name: text(row.name) || text(row.spanType) || "未命名节点",
      kind,
      depth: text(row.parentSpanId) ? 1 : 0,
      start: Number.isFinite(started) ? started : null,
      duration: typeof row.durationMs === "number" ? row.durationMs : null,
      input: tool?.arguments ?? row.attributes ?? null,
      output: tool?.result ?? null,
      evidence: row.attributes ?? null,
      status: text(row.status) || "OK",
    };
  });
}

function kindOf(spanType: string): TraceRow["kind"] {
  if (spanType === "LLM") {
    return "llm";
  }
  if (spanType === "TOOL") {
    return "tool";
  }
  if (spanType === "AGENT") {
    return "agent";
  }
  return "other";
}

function kindMark(kind: TraceRow["kind"]): string {
  if (kind === "llm") {
    return "LLM";
  }
  if (kind === "tool") {
    return "工具";
  }
  if (kind === "agent") {
    return "Agent";
  }
  return "节点";
}

function diffLines(diff: JsonRecord | null): { path: string; change: "add" | "remove" | "change"; detail?: string }[] {
  if (!diff) {
    return [];
  }
  return Object.entries(diff).map(([path, value]) => {
    const change = asRecord(value);
    const before = change?.before;
    const after = change?.after;
    if (before === "<missing>") {
      return { path, change: "add" as const };
    }
    if (after === "<missing>") {
      return { path, change: "remove" as const };
    }
    return { path, change: "change" as const, detail: "已修改" };
  });
}
