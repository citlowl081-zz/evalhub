import { useQuery } from "@tanstack/react-query";
import { Button, Drawer, Segmented, Select, Table, Tag } from "antd";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { text } from "../lib/display";
import { projectPlatform } from "../projects/platform";
import { TRIAL_STATUS } from "../reports/RunPanels";
import { useSession } from "../session";
import { TraceRecordView } from "../traces/TraceRecordView";
import {
  caseFailed,
  formatMs,
  overview,
  readAnalysis,
  slowestStage,
  stageStats,
  visibleCases,
  type CaseFilter,
  type CaseTrace,
  type StageStat,
} from "../traces/traceAnalysis";

const FINISHED = new Set(["COMPLETED", "COMPLETED_WITH_ERRORS", "INCOMPLETE", "FAILED"]);

export function TracePage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const [runId, setRunId] = useState("");
  const [compareId, setCompareId] = useState("");
  const [filter, setFilter] = useState<CaseFilter>("all");
  const [stageKey, setStageKey] = useState("");
  const [opened, setOpened] = useState<CaseTrace | null>(null);

  const board = useQuery({
    queryKey: ["run-board", projectId, "traces", platform],
    queryFn: ({ signal }) =>
      api.runBoard(token, projectId, { page: 1, pageSize: 50, order: "desc", lane: platform ?? undefined }, signal),
  });
  const runs = (board.data?.data ?? []).filter((row) => FINISHED.has(text(row.status)));
  useEffect(() => {
    if (!runId && runs.length > 0) setRunId(text(runs[0].id));
  }, [runId, runs]);
  const runLabel = (id: string) => {
    const row = runs.find((item) => text(item.id) === id);
    return row
      ? text(row.displayName) ||
          text(row.canonicalName) ||
          [text(row.pipelineCode), text(row.name)].filter(Boolean).join(" · ") ||
          id
      : id;
  };

  const analysis = useQuery({
    queryKey: ["trace-analysis", projectId, runId],
    enabled: Boolean(runId),
    queryFn: ({ signal }) => api.traceAnalysis(token, projectId, runId, signal),
  });
  const judges = useQuery({
    queryKey: ["judge-scores", projectId, runId],
    enabled: Boolean(runId),
    queryFn: ({ signal }) => api.listJudgeScores(token, projectId, runId, signal),
  });
  const compared = useQuery({
    queryKey: ["trace-analysis", projectId, compareId],
    enabled: Boolean(compareId),
    queryFn: ({ signal }) => api.traceAnalysis(token, projectId, compareId, signal),
  });

  const { stages, cases } = useMemo(
    () => readAnalysis(analysis.data, judges.data?.data ?? []),
    [analysis.data, judges.data],
  );
  const filtered = useMemo(() => visibleCases(cases, filter, null), [cases, filter]);
  const stats = useMemo(() => stageStats(filtered, stages), [filtered, stages]);
  const baseline = useMemo(() => {
    if (!compareId || !compared.data) return null;
    const other = readAnalysis(compared.data);
    return new Map(stageStats(other.cases, other.stages).map((item) => [item.key, item]));
  }, [compareId, compared.data]);
  const picked = stats.find((item) => item.key === stageKey) ?? null;
  const rows = useMemo(() => visibleCases(filtered, "all", picked), [filtered, picked]);
  const summary = overview(cases, stages);

  return (
    <div className="page trace-analysis">
      <div className="page-heading">
        <div>
          <h1>Trace 整批分析</h1>
          <p>整批用例的阶段耗时和问题，读自已保存的执行，不会重新调用被测系统。点阶段筛选用例，点用例看完整轨迹。</p>
        </div>
        <Button onClick={() => navigate("/trace-records")}>返回记录</Button>
      </div>

      <div className="ta-toolbar">
        <Select
          style={{ width: 280 }}
          placeholder={board.isLoading ? "正在读取测评" : "没有完成的测评"}
          value={runId || undefined}
          onChange={(value) => {
            setRunId(value);
            setStageKey("");
            if (value === compareId) setCompareId("");
          }}
          options={runs.map((row) => ({ value: text(row.id), label: runLabel(text(row.id)) }))}
        />
        <Select
          allowClear
          style={{ width: 280 }}
          placeholder="对比另一次测评"
          value={compareId || undefined}
          onChange={(value) => setCompareId(value ?? "")}
          options={runs
            .filter((row) => text(row.id) !== runId)
            .map((row) => ({ value: text(row.id), label: runLabel(text(row.id)) }))}
        />
        <Segmented
          value={filter}
          onChange={(value) => setFilter(value as CaseFilter)}
          options={[
            { value: "all", label: "全部" },
            { value: "failed", label: "失败" },
            { value: "slow", label: "慢的一成" },
          ]}
        />
      </div>

      <QueryState
        isLoading={board.isLoading || analysis.isLoading || (Boolean(runId) && !analysis.data && !analysis.error)}
        error={board.error ?? analysis.error}
        empty={cases.length === 0}
      >
        <div className="ta-facts">
          <Fact label="用例" value={String(summary.cases)} />
          <Fact label="走完全部阶段" value={stages.length ? `${summary.completedAll}/${summary.executed}` : "未采集"} />
          <Fact label="耗时中位" value={formatMs(summary.p50)} />
          <Fact label="慢的一成" value={formatMs(summary.p90)} />
          <Fact
            label="工具调用"
            value={summary.toolCallsPerCase === null ? "未采集" : `${summary.toolCallsPerCase.toFixed(1)} 次/条`}
          />
          <Fact
            label="失败步骤"
            value={summary.failedSteps === null ? "未采集" : String(summary.failedSteps)}
            bad={(summary.failedSteps ?? 0) > 0}
          />
          <Fact label="Token" value={summary.tokens === null ? "未采集" : String(summary.tokens)} />
        </div>

        <section className="ta-card">
          <header>
            <h2>阶段</h2>
            <span className="muted">
              {filter === "all" ? `${filtered.length} 个用例` : `筛选后 ${filtered.length} 个用例`}
              {baseline ? ` · 对比 ${runLabel(compareId)}` : ""}
            </span>
          </header>
          {stats.length === 0 ? (
            <p className="muted">这次执行没有记录阶段，也没有工具调用。</p>
          ) : (
            <StageTable
              stats={stats}
              executed={filtered.filter((item) => item.executionResultId).length}
              baseline={baseline}
              selected={stageKey}
              onSelect={(key) => setStageKey((current) => (current === key ? "" : key))}
            />
          )}
        </section>

        <section className="ta-card">
          <header>
            <h2>{picked ? `「${picked.label}」需要看的用例` : "需要看的用例"}</h2>
            <span className="muted">
              失败和重复的排在前面，其次是耗时长的。
              {picked ? (
                <Button type="link" size="small" onClick={() => setStageKey("")}>
                  取消阶段筛选
                </Button>
              ) : null}
            </span>
          </header>
          <CaseTable rows={rows} onOpen={setOpened} />
        </section>
      </QueryState>

      <Drawer
        open={opened !== null}
        width="min(1180px, 82vw)"
        title={opened ? `${opened.caseKey} · 完整轨迹` : ""}
        onClose={() => setOpened(null)}
        destroyOnClose
      >
        {opened ? <TraceDrawer projectId={projectId} token={token} traceId={opened.traceId} /> : null}
      </Drawer>
    </div>
  );
}

function StageTable({
  stats,
  executed,
  baseline,
  selected,
  onSelect,
}: {
  stats: StageStat[];
  executed: number;
  baseline: Map<string, StageStat> | null;
  selected: string;
  onSelect: (key: string) => void;
}) {
  const scale = Math.max(1, ...stats.map((item) => item.p90 ?? 0), ...[...(baseline?.values() ?? [])].map((item) => item.p90 ?? 0));
  const slowest = stats.reduce<StageStat | null>((best, item) => ((item.p50 ?? -1) > (best?.p50 ?? -1) ? item : best), null);
  return (
    <div className="ta-stages">
      <div className={baseline ? "ta-stage head compare" : "ta-stage head"}>
        <span>阶段</span>
        <span>走到的用例</span>
        <span>耗时（中位 —— 慢的一成）</span>
        {baseline ? <span>对比那次中位</span> : null}
        <span>失败</span>
        <span>重复</span>
      </div>
      {stats.map((item, index) => {
        const other = baseline?.get(item.key) ?? null;
        const delta = other?.p50 != null && item.p50 !== null ? item.p50 - other.p50 : null;
        return (
          <button
            key={item.key}
            type="button"
            className={`ta-stage${selected === item.key ? " selected" : ""}${baseline ? " compare" : ""}`}
            onClick={() => onSelect(item.key)}
          >
            <span className="ta-stage-name">
              <em>{index + 1}</em>
              {item.label}
              {slowest?.key === item.key && stats.length > 1 ? <Tag color="orange">最慢</Tag> : null}
            </span>
            <span className="ta-reach">
              <span className="ta-track">
                <i style={{ width: `${executed ? (Math.min(item.reached, executed) / executed) * 100 : 0}%` }} />
              </span>
              <b>
                {item.reached}
                {executed ? `/${executed}` : ""}
              </b>
            </span>
            <span className="ta-time">
              <span className="ta-track">
                {item.p50 !== null ? (
                  <>
                    <i
                      className="range"
                      style={{
                        left: `${(item.p50 / scale) * 100}%`,
                        width: `${Math.max(0, ((item.p90 ?? item.p50) - item.p50) / scale) * 100}%`,
                      }}
                    />
                    <i className="dot" style={{ left: `${(item.p50 / scale) * 100}%` }} />
                  </>
                ) : null}
              </span>
              <b>
                {formatMs(item.p50)}
                <small>{item.p90 !== null && item.p90 !== item.p50 ? ` — ${formatMs(item.p90)}` : ""}</small>
              </b>
            </span>
            {baseline ? (
              <span className="ta-delta">
                {other ? formatMs(other.p50) : "没有这一阶段"}
                {delta !== null && Math.abs(delta) >= 500 ? (
                  <em className={delta > 0 ? "worse" : "better"}>
                    本次{delta > 0 ? "慢" : "快"} {formatMs(Math.abs(delta))}
                  </em>
                ) : null}
              </span>
            ) : null}
            <span className={item.failed > 0 ? "ta-count bad" : "ta-count"}>{item.failed}</span>
            <span className={item.repeated > 0 ? "ta-count warn" : "ta-count"}>{item.repeated}</span>
          </button>
        );
      })}
    </div>
  );
}

function CaseTable({ rows, onOpen }: { rows: CaseTrace[]; onOpen: (row: CaseTrace) => void }) {
  return (
    <Table
      size="middle"
      rowKey={(row) => row.trialId}
      dataSource={rows}
      pagination={rows.length > 20 ? { pageSize: 20, showSizeChanger: false } : false}
      onRow={(row) => ({ onClick: () => row.traceId && onOpen(row) })}
      rowClassName={(row) => (row.traceId ? "ta-row" : "ta-row disabled")}
      locale={{ emptyText: "没有符合条件的用例" }}
      columns={[
        {
          title: "用例",
          dataIndex: "caseKey",
          render: (_value, row) => (
            <b>
              {row.caseKey}
              {row.trialIndex > 0 ? <span className="muted"> #{row.trialIndex + 1}</span> : null}
            </b>
          ),
        },
        {
          title: "执行",
          width: 120,
          render: (_value, row) => (
            <Tag color={caseFailed(row) ? "red" : row.trialStatus === "COMPLETED" ? "green" : "orange"}>
              {TRIAL_STATUS[row.trialStatus] ?? row.trialStatus}
            </Tag>
          ),
        },
        { title: "总耗时", width: 110, render: (_value, row) => formatMs(row.durationMs) },
        {
          title: "最慢阶段",
          render: (_value, row) => {
            const stage = slowestStage(row);
            return stage ? (
              <span>
                {stage.label} <span className="muted">{formatMs(stage.durationMs)}</span>
              </span>
            ) : (
              <span className="muted">未采集</span>
            );
          },
        },
        {
          title: "工具调用",
          width: 96,
          render: (_value, row) => (row.toolCalls === null ? <span className="muted">未采集</span> : row.toolCalls),
        },
        {
          title: "问题",
          width: 140,
          render: (_value, row) => {
            const repeated = row.stages.reduce((sum, stage) => sum + stage.repeated, 0);
            if (!row.executionResultId) return <span className="muted">没有执行结果</span>;
            if (!repeated && !row.failedSteps) return <span className="muted">—</span>;
            return (
              <span>
                {row.failedSteps ? <Tag color="red">失败 {row.failedSteps}</Tag> : null}
                {repeated ? <Tag color="orange">重复 {repeated}</Tag> : null}
              </span>
            );
          },
        },
        {
          title: "提示词评分",
          width: 110,
          render: (_value, row) => (row.judge === null ? <span className="muted">未评分</span> : <b>{row.judge.toFixed(2)}</b>),
        },
        {
          title: "",
          width: 96,
          render: (_value, row) => (
            <Button
              type="link"
              disabled={!row.traceId}
              onClick={(event) => {
                event.stopPropagation();
                onOpen(row);
              }}
            >
              看 Trace
            </Button>
          ),
        },
      ]}
    />
  );
}

function TraceDrawer({ projectId, token, traceId }: { projectId: string; token: string; traceId: string }) {
  const record = useQuery({
    queryKey: ["trace-record", projectId, traceId],
    enabled: Boolean(traceId),
    queryFn: ({ signal }) => api.getTraceRecord(token, projectId, traceId, signal),
  });
  return (
    <QueryState isLoading={record.isLoading} error={record.error}>
      {record.data ? <TraceRecordView record={record.data} /> : <p className="muted">这个用例没有保存 Trace。</p>}
    </QueryState>
  );
}

function Fact({ label, value, bad }: { label: string; value: string; bad?: boolean }) {
  return (
    <div className={bad ? "report-fact bad" : "report-fact"}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
