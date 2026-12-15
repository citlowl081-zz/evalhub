import { useEffect, useMemo, useState } from "react";
import type { JsonRecord } from "../api/client";
import { SafeJson } from "../components/States";
import { numberOrNull, text } from "../lib/display";
import {
  OBSERVATION_LABEL,
  formatDuration,
  layoutObservations,
  observationKind,
  type ObservationRow,
} from "./observations";

const STATUS_LABEL: Record<string, string> = {
  OK: "完成",
  ERROR: "失败",
  CANCELLED: "已取消",
};

export function TraceRecordView({ record }: { record: JsonRecord }) {
  const rows = useMemo(() => layoutObservations(record.observations), [record.observations]);
  const [selectedId, setSelectedId] = useState(rows[0]?.id ?? "");
  useEffect(() => {
    setSelectedId(rows.find((row) => row.status === "ERROR")?.id ?? rows[0]?.id ?? "");
  }, [rows]);
  const selected = rows.find((row) => row.id === selectedId) ?? rows[0] ?? null;
  const latency = numberOrNull(record.latencyMs);
  const counts = record.observationCounts;

  return (
    <div className="lf-trace">
      <header className="lf-trace-head">
        <div>
          <div className="trace-kicker">Trace</div>
          <h2>{text(record.name) || "未命名轨迹"}</h2>
          <p>
            {text(record.caseKey) || "未关联样本"} · 第 {text(record.trialIndex) || "0"} 次
            {text(record.externalTraceId) ? ` · ${text(record.externalTraceId)}` : ""}
          </p>
        </div>
        <div className="lf-metrics">
          <span className={text(record.status) === "ERROR" ? "trace-status bad" : "trace-status"}>
            {STATUS_LABEL[text(record.status)] || text(record.status) || "未知"}
          </span>
          <span className="trace-time">延迟 {formatDuration(latency)}</span>
          <span className="trace-time">观测 {text(record.observationCount) || "未采集"}</span>
          <TokenMetric label="输入 Token" value={record.inputTokens} />
          <TokenMetric label="输出 Token" value={record.outputTokens} />
        </div>
      </header>
      <div className="lf-counts">
        {counts && typeof counts === "object"
          ? Object.entries(counts).map(([type, count]) => (
              <span key={type}>
                <i className={`dot ${observationKind(type)}`} />
                {OBSERVATION_LABEL[type] || type} {text(count)}
              </span>
            ))
          : null}
      </div>
      {rows.length === 0 ? <p className="muted">这条 Trace 没有观测。页面不会用回答补造轨迹。</p> : null}
      <div className="lf-workspace">
        <section className="lf-timeline">
          <div className="trace-kicker">时间轴</div>
          {rows.map((row) => (
            <button
              key={row.id}
              className={`lf-row${selected?.id === row.id ? " selected" : ""}${row.status === "ERROR" ? " error" : ""}`}
              onClick={() => setSelectedId(row.id)}
            >
              <span className="lf-name" style={{ paddingLeft: row.depth * 16 }}>
                <i className={`kind-pill ${observationKind(row.type)}`}>{OBSERVATION_LABEL[row.type] || "步骤"}</i>
                {row.name}
              </span>
              <span className="gantt-track">
                <span
                  className={`gantt-bar ${observationKind(row.type)}${row.status === "ERROR" ? " error" : ""}`}
                  style={{ left: `${row.left}%`, width: `${row.width}%` }}
                />
              </span>
              <span className="trace-step-meta">{formatDuration(row.durationMs)}</span>
            </button>
          ))}
        </section>
        <ObservationDetail row={selected} traceInput={record.input} traceOutput={record.output} />
      </div>
    </div>
  );
}

function TokenMetric({ label, value }: { label: string; value: unknown }) {
  return (
    <span className="trace-time">
      {label} {numberOrNull(value) === null ? "未采集" : text(value)}
    </span>
  );
}

function ObservationDetail({
  row,
  traceInput,
  traceOutput,
}: {
  row: ObservationRow | null;
  traceInput: unknown;
  traceOutput: unknown;
}) {
  const [tab, setTab] = useState<"io" | "meta">("io");
  if (!row) {
    return (
      <section className="lf-detail">
        <div className="trace-kicker">轨迹输入输出</div>
        <div className="trace-io">
          <Payload title="输入" value={traceInput} />
          <Payload title="输出" value={traceOutput} />
        </div>
      </section>
    );
  }
  return (
    <section className="lf-detail">
      <div className="lf-detail-head">
        <div>
          <div className="trace-kicker">{OBSERVATION_LABEL[row.type] || row.type}</div>
          <h3>{row.name}</h3>
        </div>
        <span className={row.status === "ERROR" ? "trace-status bad" : "trace-status"}>
          {STATUS_LABEL[row.status] || row.status}
        </span>
      </div>
      <div className="lf-tabs">
        <button className={tab === "io" ? "active" : ""} onClick={() => setTab("io")}>
          输入 / 输出
        </button>
        <button className={tab === "meta" ? "active" : ""} onClick={() => setTab("meta")}>
          元数据
        </button>
      </div>
      {tab === "io" ? (
        <div className="trace-io">
          <Payload title="输入" value={row.input} />
          <Payload title="输出" value={row.output} />
        </div>
      ) : (
        <Payload title="元数据" value={row.metadata} />
      )}
    </section>
  );
}

function Payload({ title, value }: { title: string; value: unknown }) {
  return (
    <div>
      <div className="trace-kicker">{title}</div>
      {value === null || value === undefined ? <p className="muted">未采集</p> : <SafeJson value={value} />}
    </div>
  );
}
