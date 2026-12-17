import { useEffect, useMemo, useState } from "react";
import type { JsonRecord } from "../api/client";
import { asRecord, formatOptional, metricStatusLabel, numberOrNull, text } from "../lib/display";
import { formatDuration } from "../traces/observations";
import { SafeJson } from "./States";
import { diffLines, rowsFromTrace, spanWindow, type TraceRow } from "./traceRows";

const EXECUTION_LABEL: Record<string, string> = {
  SUCCEEDED: "执行成功",
  PARTIAL: "部分完成",
  TARGET_FAILED: "目标执行失败",
  PLATFORM_FAILED: "平台执行失败",
  TIMED_OUT: "执行超时",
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
  const usage = asRecord(trace?.usage);
  const status = text(trace?.status);
  const toolCount = asRecord(trace?.collection)?.toolCalls === true && Array.isArray(trace?.toolCalls)
    ? `${trace.toolCalls.length} 次` : "未采集";

  if (!trace) return <p className="muted">请选择一条执行记录。</p>;

  return (
    <div className="trace-board">
      <section className="trace-brief">
        <div className="trace-brief-top">
          <div>
            <div className="trace-kicker">{example ? "流程示例" : "本次执行"}</div>
            <h2>{text(brief?.title) || "执行轨迹"}</h2>
          </div>
          {elapsed !== null && <span className="trace-time">步骤跨度 {formatDuration(elapsed)}</span>}
        </div>
        {text(brief?.task) ? <p className="trace-task">{text(brief?.task)}</p> : null}
        {text(brief?.successDefinition) ? (
          <p className="trace-success">成功定义：{text(brief?.successDefinition)}</p>
        ) : null}
        {text(brief?.reply) ? <div className="trace-reply">{text(brief?.reply)}</div> : null}
        <div className="lf-metrics">
          {status && <span className={status.endsWith("FAILED") || status === "TIMED_OUT" ? "trace-status bad" : "trace-status"}>{EXECUTION_LABEL[status] ?? status}</span>}
          <span className="trace-time">工具调用 {toolCount}</span>
          <span className="trace-time">输入 Token {formatOptional(numberOrNull(usage?.inputTokens))}</span>
          <span className="trace-time">输出 Token {formatOptional(numberOrNull(usage?.outputTokens))}</span>
          <span className="trace-time">延迟 {formatDuration(numberOrNull(usage?.latencyMs))}</span>
          <span className="trace-time">费用 {formatOptional(numberOrNull(usage?.cost))}</span>
        </div>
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
                    {metricStatusLabel(status)}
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
