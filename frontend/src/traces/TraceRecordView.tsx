import { useEffect, useMemo, useState } from "react";
import type { JsonRecord } from "../api/client";
import { numberOrNull, text } from "../lib/display";
import { PayloadView } from "./PayloadView";
import { RetrievalView } from "./RetrievalView";
import {
  LEVEL_LABEL,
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

export function TraceRecordView({
  record,
  startExpanded = false,
}: {
  record: JsonRecord;
  startExpanded?: boolean;
}) {
  const allRows = useMemo(() => layoutObservations(record.observations), [record.observations]);
  const [hideDebug, setHideDebug] = useState(true);
  const debugCount = allRows.filter((row) => row.level === "DEBUG").length;
  const shown = useMemo(
    () => (hideDebug ? allRows.filter((row) => row.level !== "DEBUG") : allRows),
    [allRows, hideDebug],
  );
  const children = useMemo(() => {
    const map = new Map<string, ObservationRow[]>();
    for (const row of shown) {
      if (row.parentId) {
        map.set(row.parentId, [...(map.get(row.parentId) ?? []), row]);
      }
    }
    return map;
  }, [shown]);
  const stageIds = useMemo(
    () =>
      allRows
        .filter((row) => row.type === "CHAIN" || (row.metadata as { folded?: unknown } | null)?.folded === true)
        .map((row) => row.id),
    [allRows],
  );
  const [collapsed, setCollapsed] = useState<Set<string>>(() => (startExpanded ? new Set() : new Set(stageIds)));
  useEffect(() => {
    setCollapsed(startExpanded ? new Set() : new Set(stageIds));
  }, [stageIds, startExpanded]);
  const rows = useMemo(() => {
    const byId = new Map(shown.map((row) => [row.id, row]));
    const hidden = (row: ObservationRow) => {
      let parent = byId.get(row.parentId);
      while (parent) {
        if (collapsed.has(parent.id)) {
          return true;
        }
        parent = byId.get(parent.parentId);
      }
      return false;
    };
    return shown.filter((row) => !hidden(row));
  }, [shown, collapsed]);
  const toggle = (id: string) =>
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  const [selectedId, setSelectedId] = useState("");
  useEffect(() => {
    setSelectedId(
      (current) =>
        (current && shown.some((row) => row.id === current) ? current : undefined) ??
        (current ? rows.find((row) => row.status === "ERROR")?.id : undefined) ??
        "",
    );
  }, [rows, shown]);
  const select = (id: string) => {
    const byId = new Map(shown.map((row) => [row.id, row]));
    setCollapsed((current) => {
      const next = new Set(current);
      let parent = byId.get(byId.get(id)?.parentId ?? "");
      while (parent) {
        next.delete(parent.id);
        parent = byId.get(parent.parentId);
      }
      return next;
    });
    setSelectedId(id);
  };
  const selected = selectedId ? (shown.find((row) => row.id === selectedId) ?? null) : null;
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
          <span className="trace-time">观测 {text(record.observationCount) || "0"}</span>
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
        <span className="lf-toolbar">
          {stageIds.length > 0 ? (
            <>
              <button className="lf-debug-toggle" onClick={() => setCollapsed(new Set(stageIds))}>
                收到阶段
              </button>
              <button className="lf-debug-toggle" onClick={() => setCollapsed(new Set())}>
                全部展开
              </button>
            </>
          ) : null}
          {debugCount > 0 ? (
            <button className="lf-debug-toggle" onClick={() => setHideDebug((current) => !current)}>
              {hideDebug ? `显示 ${debugCount} 条调试事件` : "隐藏调试事件"}
            </button>
          ) : null}
        </span>
      </div>
      {rows.length === 0 ? <p className="muted">这条 Trace 没有观测。页面不会用回答补造轨迹。</p> : null}
      <div className="lf-workspace">
        <section className="lf-timeline">
          <div className="trace-kicker">时间轴</div>
          <button
            className={`lf-row lf-row-trace${selectedId === "" ? " selected" : ""}`}
            onClick={() => setSelectedId("")}
          >
            <span className="lf-name">
              <span className="lf-caret empty" />
              <i className="kind-pill other">Trace</i>
              <span className="lf-row-name">本次执行</span>
            </span>
            <span className="gantt-track">
              <span className="gantt-bar other" style={{ left: "0%", width: "100%" }} />
            </span>
            <span className="trace-step-meta">{formatDuration(latency)}</span>
          </button>
          {rows.map((row) => {
            const kids = children.get(row.id) ?? [];
            const folded = collapsed.has(row.id);
            const skills = kids.filter((kid) => kid.type === "TOOL").length;
            return (
            <button
              key={row.id}
              className={`lf-row${selected?.id === row.id ? " selected" : ""}${row.status === "ERROR" ? " error" : ""}`}
              onClick={() => setSelectedId(row.id)}
            >
              <span className="lf-name" style={{ paddingLeft: row.depth * 16 }}>
                {kids.length > 0 ? (
                  <span
                    className={`lf-caret${folded ? " folded" : ""}`}
                    role="button"
                    aria-label={folded ? "展开" : "收起"}
                    onClick={(event) => {
                      event.stopPropagation();
                      toggle(row.id);
                    }}
                  >
                    ▾
                  </span>
                ) : (
                  <span className="lf-caret empty" />
                )}
                <i className={`kind-pill ${observationKind(row.type)}`}>{OBSERVATION_LABEL[row.type] || "步骤"}</i>
                <span className="lf-row-name">{row.name}</span>
                {folded && skills > 0 ? <i className="level-tag skill">{skills} 个 Skill</i> : null}
                {folded ? <i className="level-tag">+{kids.length - skills} 条记录</i> : null}
                {LEVEL_LABEL[row.level] ? (
                  <i className={`level-tag ${row.level.toLowerCase()}`}>{LEVEL_LABEL[row.level]}</i>
                ) : null}
              </span>
              <span className="gantt-track">
                {row.type === "EVENT" ? (
                  <span
                    className={`gantt-point${row.status === "ERROR" ? " error" : ""}`}
                    style={{ left: `${row.left}%` }}
                  />
                ) : (
                  <span
                    className={`gantt-bar ${observationKind(row.type)}${row.status === "ERROR" ? " error" : ""}`}
                    style={{ left: `${row.left}%`, width: `${row.width}%` }}
                  />
                )}
              </span>
              <span className="trace-step-meta">{row.type === "EVENT" ? "·" : formatDuration(row.durationMs)}</span>
            </button>
            );
          })}
        </section>
        <ObservationDetail
          row={selected}
          parent={shown.find((row) => row.id === selected?.parentId) ?? null}
          kids={selected ? (children.get(selected.id) ?? []) : []}
          onSelect={select}
          traceInput={record.input}
          traceOutput={record.output}
          traceMessages={record.messages}
          traceRetrieval={record.retrieval}
          traceError={record.error}
          finalState={record.finalState}
        />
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

const MODEL_HINT = { input: "被测系统不对外提供提示词和原始推理", output: "被测系统没有返回这一步的内容" };
const REQUEST_HINT = { input: "这次请求没有记录请求体", output: "这次请求没有记录响应" };
const MISSING_HINT: Record<string, { input: string; output: string }> = {
  LLM: MODEL_HINT,
  GENERATION: MODEL_HINT,
  TOOL: { input: "被测系统没有给出调用参数", output: "被测系统没有回传这次调用的结果" },
  CHAIN: { input: "阶段开始时没有给出计划", output: "阶段结束时没有给出结果" },
  EVENT: { input: "事件只记录发生时的内容", output: "这个事件没有内容" },
  AGENT: { input: "这一步没有单独的输入", output: "这一步没有单独的输出" },
  SPAN: REQUEST_HINT,
  HTTP: REQUEST_HINT,
};

function ObservationDetail({
  row,
  parent,
  kids,
  onSelect,
  traceInput,
  traceOutput,
  traceMessages,
  traceRetrieval,
  traceError,
  finalState,
}: {
  row: ObservationRow | null;
  parent: ObservationRow | null;
  kids: ObservationRow[];
  onSelect: (id: string) => void;
  traceInput: unknown;
  traceOutput: unknown;
  traceMessages: unknown;
  traceRetrieval: unknown;
  traceError: unknown;
  finalState: unknown;
}) {
  const [tab, setTab] = useState<"io" | "meta">("io");
  if (!row) {
    const messages = Array.isArray(traceMessages) ? traceMessages : [];
    return (
      <section className="lf-detail">
        <div className="lf-detail-head">
          <div className="detail-title">
            <i className="kind-pill other">Trace</i>
            <h3>本次执行</h3>
          </div>
        </div>
        <div className="trace-kicker">输入、输出与检索证据</div>
        <div className="detail-stack">
          <PayloadView title="输入" tone="input" value={traceInput} />
          <PayloadView title="输出" tone="output" value={traceOutput} />
          {messages.length > 0 ? <PayloadView title="消息" tone="meta" value={messages} /> : null}
          {traceRetrieval ? <RetrievalView retrieval={traceRetrieval} /> : null}
          {traceError ? <PayloadView title="执行错误" tone="meta" value={traceError} /> : null}
          {finalState ? <PayloadView title="业务终态" tone="meta" value={finalState} /> : null}
        </div>
      </section>
    );
  }
  const hint = MISSING_HINT[row.type] ?? MISSING_HINT.AGENT;
  const skills = kids.filter((kid) => kid.type === "TOOL");
  const records = kids.filter((kid) => kid.type !== "TOOL");
  return (
    <section className="lf-detail">
      <div className="lf-detail-head">
        <div className="detail-title">
          <i className={`kind-pill ${observationKind(row.type)}`}>{OBSERVATION_LABEL[row.type] || "步骤"}</i>
          <h3>{row.name}</h3>
        </div>
        <span className={row.status === "ERROR" ? "trace-status bad" : "trace-status"}>
          {STATUS_LABEL[row.status] || row.status}
        </span>
      </div>
      <div className="detail-facts">
        <span>
          {row.type === "EVENT" ? "时间点" : "用时"}{" "}
          <b>{row.type === "EVENT" ? "瞬时" : formatDuration(row.durationMs)}</b>
        </span>
        {LEVEL_LABEL[row.level] ? (
          <span>
            级别 <b>{LEVEL_LABEL[row.level]}</b>
          </span>
        ) : null}
        <span>
          开始于 <b>{row.offsetMs === null ? "未采集" : `+${formatDuration(row.offsetMs)}`}</b>
        </span>
        {parent ? (
          <span>
            属于{" "}
            <button className="detail-link" onClick={() => onSelect(parent.id)}>
              {parent.name}
            </button>
          </span>
        ) : null}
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
        <div className="detail-stack">
          <PayloadView title="输入" tone="input" value={row.input} emptyHint={hint.input} />
          {skills.length > 0 ? (
            <section className="payload-card skills">
              <header className="payload-head">
                <span className="payload-title">使用的 Skill</span>
                <span className="payload-size">{skills.length} 个</span>
              </header>
              <div className="payload-body skill-chips">
                {skills.map((skill) => (
                  <button key={skill.id} onClick={() => onSelect(skill.id)}>
                    {skill.name}
                  </button>
                ))}
              </div>
            </section>
          ) : null}
          <PayloadView title="输出" tone="output" value={row.output} emptyHint={hint.output} />
          {!row.parentId && finalState ? (
            <PayloadView title="业务终态（完整报告、各阶段结构化结果、企业名单）" tone="meta" value={finalState} />
          ) : null}
          {records.length > 0 ? (
            <details className="process-log">
              <summary>过程记录 {records.length} 条</summary>
              <ol>
                {records.map((record) => (
                  <li key={record.id}>
                    <button onClick={() => onSelect(record.id)}>
                      <span className="process-time">
                        {record.offsetMs === null ? "" : `+${formatDuration(record.offsetMs)}`}
                      </span>
                      <span>{record.name}</span>
                    </button>
                  </li>
                ))}
              </ol>
            </details>
          ) : null}
        </div>
      ) : (
        <PayloadView title="元数据" tone="meta" value={row.metadata} />
      )}
    </section>
  );
}
