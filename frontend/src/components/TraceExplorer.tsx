import { useEffect, useMemo, useState } from "react";
import type { JsonRecord } from "../api/client";
import { asRecord, text } from "../lib/display";
import { SafeJson } from "./States";
import { diffLines, rowsFromTrace, spanWindow, type TraceRow } from "./traceRows";

const SCORE_LABEL: Record<string, string> = {
  PASSED: "通过",
  FAILED: "不通过",
  NOT_APPLICABLE: "不适用",
  DATA_MISSING: "未采集",
  EVALUATOR_ERROR: "评分失败",
  JUDGE_ERROR: "裁判失败",
  INFRASTRUCTURE_ERROR: "平台失败",
  CANCELLED: "已取消",
};

export function TraceExplorer({
  trace,
  example = false,
}: {
  trace: JsonRecord | null;
  example?: boolean;
}) {
  const rows = useMemo(() => rowsFromTrace(trace), [trace]);
  const [selectedId, setSelectedId] = useState(rows[0]?.id ?? "");
  useEffect(() => {
    setSelectedId(rows.find((row) => row.status === "ERROR")?.id ?? rows[0]?.id ?? "");
  }, [rows]);
  const selected = rows.find((row) => row.id === selectedId) ?? rows[0] ?? null;
  const diff = diffLines(asRecord(asRecord(trace?.environment)?.diff));
  const scores = Array.isArray(trace?.scores) ? trace.scores : [];
  const brief = asRecord(trace?.example);
  const elapsed = spanWindow(rows);

  return (
    <div className="trace-board">
      <section className="trace-brief">
        <div className="trace-brief-top">
          <div>
            <div className="trace-kicker">{example ? "流程示例" : "本次执行"}</div>
            <h2>{text(brief?.title) || "执行轨迹"}</h2>
          </div>
          {elapsed !== null ? <span className="trace-time">步骤跨度 {formatDuration(elapsed)}</span> : <span className="trace-time">耗时未采集</span>}
        </div>
        {text(brief?.task) ? <p className="trace-task">{text(brief?.task)}</p> : null}
        {text(brief?.successDefinition) ? (
          <p className="trace-success">成功定义：{text(brief?.successDefinition)}</p>
        ) : null}
        {text(brief?.reply) ? <div className="trace-reply">{text(brief?.reply)}</div> : null}
        <p className="muted">Token 和费用未在这条轨迹里采集，不会显示成 0。</p>
      </section>
      {rows.length === 0 ? <p className="muted">这条执行没有 Trace。页面不会根据回答补造轨迹。</p> : null}
      <div className="trace-shell">
        <aside className="trace-tree">
          <div className="trace-kicker">步骤</div>
          {rows.map((row) => (
            <button
              key={row.id}
              className={`trace-step${selected?.id === row.id ? " selected" : ""}${row.status === "ERROR" ? " error" : ""}`}
              style={{ paddingLeft: 10 + row.depth * 16 }}
              onClick={() => setSelectedId(row.id)}
            >
              <span className={`kind-pill ${row.kind}`}>{kindMark(row.kind)}</span>
              <span className="trace-step-name">{row.name}</span>
              <span className="trace-step-meta">{row.duration === null ? "未采集" : formatDuration(row.duration)}</span>
            </button>
          ))}
        </aside>
        <section className="trace-main">
          <div className="trace-kicker">时间轴</div>
          <Timeline rows={rows} selectedId={selected?.id ?? ""} onSelect={setSelectedId} />
          <div className="legend">
            <span><i className="dot llm" />模型</span>
            <span><i className="dot tool" />工具</span>
            <span><i className="dot agent" />Agent</span>
          </div>
          {selected ? (
            <div className="trace-detail">
              <div className="trace-detail-head">
                <h3>{selected.name}</h3>
                <span className={selected.status === "ERROR" ? "trace-status bad" : "trace-status"}>{selected.status === "ERROR" ? "失败" : "完成"}</span>
              </div>
              <div className="trace-io">
                <div>
                  <div className="trace-kicker">输入</div>
                  <Payload value={selected.input} />
                </div>
                <div>
                  <div className="trace-kicker">输出</div>
                  <Payload value={selected.output} />
                </div>
              </div>
            </div>
          ) : null}
          <h3>终态差异</h3>
          {diff.length === 0 ? <p className="muted">未采集状态差异。</p> : null}
          <div className="diff-list">
            {diff.map((item) => (
              <div key={item.path} className={item.change === "remove" ? "diff-line remove" : "diff-line"}>
                <span>{item.change === "remove" ? "删除" : item.change === "add" ? "新增" : "变更"}</span>
                <strong>{item.path}</strong>
                {item.detail ? <em>{item.detail}</em> : null}
              </div>
            ))}
          </div>
          <h3>评分</h3>
          {scores.length === 0 ? <p className="muted">没有评分记录。缺失分数不会显示成 0。</p> : null}
          <ul className="score-list">
            {scores.map((item, index) => {
              const score = asRecord(item);
              const status = text(score?.status);
              return (
                <li key={`${text(score?.metricKey)}-${index}`}>
                  <span className={status === "FAILED" || status.endsWith("ERROR") ? "trace-status bad" : "trace-status"}>
                    {SCORE_LABEL[status] || status || "未知"}
                  </span>
                  <strong>{text(score?.metricKey) || "未命名指标"}</strong>
                  {text(score?.reason) ? <em>{text(score?.reason)}</em> : null}
                </li>
              );
            })}
          </ul>
        </section>
      </div>
      <p className="disclaimer">
        {example
          ? "这是按当前测评流程展开的确定性示例。它不是模型运行结果，也不是公司黄金集。"
          : "节点、参数和状态差异来自已保存的 ExecutionResult。未采集字段保持为空。"}
      </p>
    </div>
  );
}

function Payload({ value }: { value: unknown }) {
  if (value === null || value === undefined) {
    return <p className="muted">未采集</p>;
  }
  return <SafeJson value={value} />;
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
        <button key={row.id} className={`gantt-row${row.id === selectedId ? " selected" : ""}`} onClick={() => onSelect(row.id)}>
          <span className="gantt-label">{row.name}</span>
          <span className="gantt-track">
            <span className={`gantt-bar ${row.kind}${row.status === "ERROR" ? " error" : ""}`} style={{ left: `${row.left}%`, width: `${row.width}%` }} />
          </span>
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
      width: Math.max(4, (duration / span) * 100),
    };
  });
}

function formatDuration(ms: number): string {
  if (ms < 1000) {
    return `${Math.round(ms)} ms`;
  }
  return `${(ms / 1000).toFixed(1)} s`;
}

function kindMark(kind: TraceRow["kind"]): string {
  if (kind === "llm") {
    return "模型";
  }
  if (kind === "tool") {
    return "工具";
  }
  if (kind === "agent") {
    return "Agent";
  }
  return "节点";
}
