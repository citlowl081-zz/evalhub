import { useQuery } from "@tanstack/react-query";
import { Button, Empty, Segmented, Select, Space, Table, Tag, type SelectProps } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { describeMetric, shownInAgentChoice } from "../evaluators/catalog";
import {
  caseDeltas,
  factorRows,
  FACTOR_STATUS,
  metricDeltas,
  metricListDiff,
  verdictCounts,
  type CaseDelta,
  type CaseVerdict,
  type MetricDelta,
} from "../experiments/compare";
import { asRecord, text } from "../lib/display";
import { platformCreateLabel, projectPlatform } from "../projects/platform";
import { judgeInputs, metricInputs, useRunReport } from "../reports/LaneReport";
import { buildMatrix, groupByKind, summarize, type Cell } from "../reports/matrix";
import { STATUS_WORD } from "../reports/ReportFigures";
import type { ReportLane } from "../reports/sections";
import { useSession } from "../session";

const FINISHED = new Set(["COMPLETED", "COMPLETED_WITH_ERRORS", "INCOMPLETE", "FAILED"]);
const EMPTY_ROWS: JsonRecord[] = [];
const RUN_STATUS: Record<string, string> = {
  QUEUED: "排队中",
  RUNNING: "运行中",
  COMPLETED: "已完成",
  COMPLETED_WITH_ERRORS: "评测不完整",
  INCOMPLETE: "未完成",
  FAILED: "失败",
  CANCELLED: "已取消",
};
const VERDICT: Record<CaseVerdict, { label: string; color: string }> = {
  better: { label: "变好", color: "green" },
  same: { label: "持平", color: "default" },
  worse: { label: "变差", color: "red" },
};

function newestFirst(rows: JsonRecord[]): JsonRecord[] {
  return [...rows].sort((left, right) => {
    const leftTime = Date.parse(text(left.createdAt));
    const rightTime = Date.parse(text(right.createdAt));
    return (Number.isFinite(rightTime) ? rightTime : 0) - (Number.isFinite(leftTime) ? leftTime : 0);
  });
}

function sortedIds(value: unknown): string {
  return Array.isArray(value) ? value.map(text).filter(Boolean).sort().join(",") : "";
}

function runConfigurationKey(run: JsonRecord): string {
  const spec = (run.spec && typeof run.spec === "object" ? run.spec : {}) as JsonRecord;
  const manifest = (spec.manifest && typeof spec.manifest === "object" ? spec.manifest : {}) as JsonRecord;
  return [
    text(run.lane),
    text(spec.datasetVersionId),
    text(spec.benchmarkVersionId),
    sortedIds(spec.evaluatorVersionIds),
    sortedIds(spec.judgeConfigVersionIds),
    text(spec.ragMode),
    text(manifest.execution_conditions_hash),
  ].join("|");
}

export function chooseDefaultRunPair(
  rows: JsonRecord[],
  platform: string | null,
): [string, string] {
  const withId = rows.filter((run) => Boolean(text(run.id)));
  if (withId.length === 0) {
    return ["", ""];
  }
  const finished = withId.filter((run) => FINISHED.has(text(run.status)));
  if (finished.length === 0) {
    return ["", ""];
  }
  const pool = newestFirst(finished);
  const newestLane = text(pool[0]?.lane);
  const laneRows = pool.filter((run) => text(run.lane) === (platform ?? newestLane));
  const source = platform ? laneRows : laneRows.length >= 2 ? laneRows : pool;
  if (source.length === 0) {
    return ["", ""];
  }
  const groups = new Map<string, JsonRecord[]>();
  for (const run of source) {
    const key = runConfigurationKey(run);
    groups.set(key, [...(groups.get(key) ?? []), run]);
  }
  for (const group of groups.values()) {
    if (group.length >= 2) {
      return [text(group[1]?.id), text(group[0]?.id)];
    }
  }
  if (source.length === 1) {
    return [text(source[0]?.id), ""];
  }
  return [text(source[1]?.id), text(source[0]?.id)];
}

export function runOptionDisplay(row: JsonRecord): { label: string; title: string } {
  const fullName =
    text(row.canonicalName) ||
    text(row.displayName) ||
    [text(row.pipelineCode), text(row.name)].filter(Boolean).join(" · ") ||
    "未命名运行";
  const status = RUN_STATUS[text(row.status)] ?? text(row.status) ?? "未知";
  const compact = fullName.length > 28 ? `${fullName.slice(0, 27)}…` : fullName;
  return {
    label: `${compact} · ${status}`,
    title: `${fullName} · ${status}`,
  };
}

export function ExperimentsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const [params, setParams] = useSearchParams();
  const leftId = params.get("left") ?? params.get("leftRunId") ?? "";
  const rightId = params.get("right") ?? params.get("rightRunId") ?? "";
  const choose = (side: "left" | "right", value: string) => {
    const next = new URLSearchParams(params);
    next.delete("leftRunId");
    next.delete("rightRunId");
    if (value) next.set(side, value);
    else next.delete(side);
    setParams(next, { replace: true });
  };

  const board = useQuery({
    queryKey: ["run-board", projectId, "experiments", platform],
    queryFn: ({ signal }) =>
      api.runBoard(token, projectId, { page: 1, pageSize: 100, order: "desc", lane: platform ?? undefined }, signal),
  });
  const runRows = board.data?.data ?? EMPTY_ROWS;
  const runs = useMemo(
    () => runRows.filter((row) => FINISHED.has(text(row.status))),
    [runRows],
  );
  const autoPairApplied = useRef(Boolean(leftId && rightId));
  useEffect(() => {
    if (autoPairApplied.current || !board.isSuccess || runs.length === 0) {
      return;
    }
    const [left, right] = chooseDefaultRunPair(runs, platform);
    if (!left && !right) {
      return;
    }
    const next = new URLSearchParams(params);
    next.delete("leftRunId");
    next.delete("rightRunId");
    if (left) next.set("left", left);
    else next.delete("left");
    if (right) next.set("right", right);
    else next.delete("right");
    setParams(next, { replace: true });
    autoPairApplied.current = true;
  }, [board.isSuccess, params, platform, runs, setParams]);
  const left = runs.find((row) => text(row.id) === leftId);
  const right = runs.find((row) => text(row.id) === rightId);
  const benchmarkOf = (row: JsonRecord | undefined) => text((row?.spec as JsonRecord | undefined)?.benchmarkVersionId);
  const rightOptions = useMemo((): SelectProps["options"] => {
    const others = runs.filter((row) => text(row.id) !== leftId);
    const same = others.filter((row) => left && benchmarkOf(row) === benchmarkOf(left));
    const rest = others.filter((row) => !same.includes(row));
    const toOption = (row: JsonRecord) => ({ value: text(row.id), ...runOptionDisplay(row) });
    return same.length
      ? [
          { label: "同一个评测方案", options: same.map(toOption) },
          { label: "其他测评", options: rest.map(toOption) },
        ]
      : rest.map(toOption);
  }, [runs, leftId, left]);

  const comparison = useQuery({
    queryKey: ["compare-runs", projectId, leftId, rightId],
    enabled: Boolean(left && right),
    queryFn: ({ signal }) => api.compareRuns(token, projectId, leftId, rightId, signal),
  });

  return (
    <div className="page experiments">
      <div className="page-heading">
        <div>
          <h1>实验对比</h1>
          <p>先判断两次测评能不能比。能比时给出指标和用例的变化；不能比时只说明原因，不给提升或下降的结论。</p>
        </div>
      </div>
      <QueryState isLoading={board.isLoading} error={board.error}>
        {runs.length === 0 ? (
          <Empty description="当前项目还没有评测任务">
            <Button type="primary" onClick={() => navigate(platform ? `/runs?create=1&module=${platform}` : "/runs?create=1")}>
              {platformCreateLabel(platform)}
            </Button>
          </Empty>
        ) : (
          <>
            <div className="ex-pick">
              <div>
                <span>基线</span>
                <Select
                  aria-label="基线"
                  style={{ width: 300 }}
                  placeholder="选择基线测评"
                  value={leftId || undefined}
                  onChange={(value) => choose("left", value)}
                  options={runs
                    .filter((row) => text(row.id) !== rightId)
                    .map((row) => ({ value: text(row.id), ...runOptionDisplay(row) }))}
                />
              </div>
              <span className="ex-arrow">→</span>
              <div>
                <span>实验</span>
                <Select
                  aria-label="实验"
                  style={{ width: 300 }}
                  placeholder="选择要对比的测评"
                  value={rightId || undefined}
                  onChange={(value) => choose("right", value)}
                  options={rightOptions}
                />
              </div>
            </div>
            {!left || !right ? (
              <p className="muted">选好基线和实验两次测评后，先显示能不能比。</p>
            ) : (
              <QueryState isLoading={comparison.isLoading} error={comparison.error}>
                {comparison.data ? (
                  <Comparison
                    body={comparison.data}
                    left={left}
                    right={right}
                    projectId={projectId}
                    token={token}
                    onTrace={(runId) => navigate(`/runs/${runId}?tab=trace`)}
                    onDiagnose={(runId, baselineRunId) =>
                      navigate(`/runs/${runId}?tab=diagnose&baselineRunId=${baselineRunId}`)
                    }
                  />
                ) : null}
              </QueryState>
            )}
          </>
        )}
      </QueryState>
    </div>
  );
}

function Comparison({
  body,
  left,
  right,
  projectId,
  token,
  onTrace,
  onDiagnose,
}: {
  body: JsonRecord;
  left: JsonRecord;
  right: JsonRecord;
  projectId: string;
  token: string;
  onTrace: (runId: string) => void;
  onDiagnose: (runId: string, baselineRunId: string) => void;
}) {
  const comparable = body.comparable === true;
  const verdict = asRecord(body.verdict) ?? {};
  const factors = factorRows(body);
  const lane = (text(right.lane) || text(left.lane) || "AGENT") as ReportLane;
  const shown = (name: string) => lane !== "AGENT" || shownInAgentChoice(name);
  const metrics = metricListDiff(
    Array.isArray(body.leftMetrics) ? body.leftMetrics.map(text) : [],
    Array.isArray(body.rightMetrics) ? body.rightMetrics.map(text) : [],
    shown,
  );
  const blockers = factors.filter((row) => FACTOR_STATUS[row.status]?.tone === "bad");
  return (
    <>
      <section className={comparable ? "ex-card ok" : "ex-card bad"}>
        <header>
          <h2>{text(verdict.label) || (comparable ? "可以比" : "不能比")}</h2>
          <span className="muted">
            {text(verdict.summary) ||
              (comparable
                ? "两次测评只在允许的变量上不同，下面的变化可以归到这个变量上。"
                : `${blockers.map((row) => row.label).join("、")}不一致，差异说不清来自哪里。`)}
          </span>
        </header>
        <table className="ex-factors">
          <thead>
            <tr>
              <th>因素</th>
              <th>基线</th>
              <th>实验</th>
              <th>判定</th>
            </tr>
          </thead>
          <tbody>
            {factors.map((row) => {
              const status = FACTOR_STATUS[row.status] ?? { label: row.status, tone: "same" as const };
              const metricNote =
                row.factor === "evaluator_set_hash" && row.status !== "SAME"
                  ? `${metrics.leftCount} 项 → ${metrics.rightCount} 项`
                  : "";
              return (
                <tr key={row.factor} className={status.tone}>
                  <td>{row.label}</td>
                  <td>{metricNote ? `${metrics.leftCount} 项` : row.left}</td>
                  <td>{metricNote ? `${metrics.rightCount} 项` : row.right}</td>
                  <td>
                    <span className={`ex-status ${status.tone}`}>
                      {status.label}
                      {row.status === "SAME" && row.allowed ? "（允许变化）" : ""}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {metrics.onlyLeft.length || metrics.onlyRight.length ? (
          <p className="muted ex-note">
            {metrics.onlyRight.length ? `实验多了：${metrics.onlyRight.join("、")}。` : ""}
            {metrics.onlyLeft.length ? `实验少了：${metrics.onlyLeft.join("、")}。` : ""}
          </p>
        ) : null}
        {!comparable ? (
          <p className="ex-advice">
            要比这两次，需要用同一个 Benchmark 版本、同一组指标和同一套评分模型配置再跑一次，只改要比较的那一项（通常是被测系统版本）。
          </p>
        ) : null}
      </section>
      {comparable ? (
        <Result
          left={left}
          right={right}
          lane={lane}
          projectId={projectId}
          token={token}
          onTrace={onTrace}
          onDiagnose={onDiagnose}
        />
      ) : null}
    </>
  );
}

function Result({
  left,
  right,
  lane,
  projectId,
  token,
  onTrace,
  onDiagnose,
}: {
  left: JsonRecord;
  right: JsonRecord;
  lane: ReportLane;
  projectId: string;
  token: string;
  onTrace: (runId: string) => void;
  onDiagnose: (runId: string, baselineRunId: string) => void;
}) {
  const leftId = text(left.id);
  const rightId = text(right.id);
  const leftReport = useRunReport(projectId, token, leftId, lane);
  const rightReport = useRunReport(projectId, token, rightId, lane);
  const leftJudges = useQuery({
    queryKey: ["judge-scores", projectId, leftId],
    queryFn: ({ signal }) => api.listJudgeScores(token, projectId, leftId, signal),
  });
  const rightJudges = useQuery({
    queryKey: ["judge-scores", projectId, rightId],
    queryFn: ({ signal }) => api.listJudgeScores(token, projectId, rightId, signal),
  });
  const leftMatrix = useMemo(
    () => buildMatrix(lane, metricInputs(leftReport.data), judgeInputs(leftJudges.data?.data ?? [])),
    [lane, leftReport.data, leftJudges.data],
  );
  const rightMatrix = useMemo(
    () => buildMatrix(lane, metricInputs(rightReport.data), judgeInputs(rightJudges.data?.data ?? [])),
    [lane, rightReport.data, rightJudges.data],
  );
  const deltas = useMemo(() => metricDeltas(summarize(leftMatrix), summarize(rightMatrix)), [leftMatrix, rightMatrix]);
  const pairs = useMemo(() => caseDeltas(leftMatrix, rightMatrix), [leftMatrix, rightMatrix]);
  const counts = verdictCounts(pairs.cases);
  const headline = deltas.shared.find((item) => item.key === "rubric_judge") ?? deltas.shared.find((item) => item.delta !== null && !item.count);
  const [filter, setFilter] = useState<"all" | CaseVerdict>("all");
  const rows = filter === "all" ? pairs.cases : pairs.cases.filter((item) => item.verdict === filter);
  const loading = leftReport.isLoading || rightReport.isLoading || leftJudges.isLoading || rightJudges.isLoading;

  return (
    <QueryState isLoading={loading} error={leftReport.error ?? rightReport.error}>
      <section className="ex-card">
        <header>
          <h2>结论</h2>
          <Space>
            <Button size="small" onClick={() => onDiagnose(rightId, leftId)}>
              查看完整诊断
            </Button>
            <Button size="small" onClick={() => onTrace(rightId)}>
              看实验的 Trace
            </Button>
          </Space>
        </header>
        <div className="ex-headline">
          {headline ? (
            <div className="ex-big">
              <span>{headline.title}</span>
              <strong>
                {headline.leftText.split(" · ")[0]} → {headline.rightText.split(" · ")[0]}
              </strong>
              <Delta value={headline.delta} count={headline.count} />
            </div>
          ) : null}
          <div className="ex-verdicts">
            <span className="better">变好 {counts.better}</span>
            <span>持平 {counts.same}</span>
            <span className="worse">变差 {counts.worse}</span>
            <small className="muted">按用例算，共 {pairs.cases.length} 个两边都有的用例</small>
          </div>
        </div>
        {pairs.onlyLeft.length || pairs.onlyRight.length ? (
          <p className="muted ex-note">
            {pairs.onlyLeft.length ? `只在基线里的用例 ${pairs.onlyLeft.length} 个；` : ""}
            {pairs.onlyRight.length ? `只在实验里的用例 ${pairs.onlyRight.length} 个；` : ""}
            这些不参与对比。
          </p>
        ) : null}
      </section>

      <section className="ex-card">
        <header>
          <h2>逐项指标</h2>
          <span className="muted">基线 → 实验。条向右是变好，向左是变差。</span>
        </header>
        {groupByKind(deltas.shared, (item) => item.kind).map((group) => (
          <div key={group.kind} className="ex-group">
            <h3>{group.kind}</h3>
            {group.items.map((item) => (
              <MetricRow key={item.key} item={item} />
            ))}
          </div>
        ))}
        {deltas.onlyLeft.length || deltas.onlyRight.length ? (
          <p className="muted ex-note">
            只有一边有数的指标不比：{[...deltas.onlyLeft, ...deltas.onlyRight].join("、")}。
          </p>
        ) : null}
      </section>

      <section className="ex-card">
        <header>
          <h2>逐个用例</h2>
          <Segmented
            size="small"
            value={filter}
            onChange={(value) => setFilter(value as "all" | CaseVerdict)}
            options={[
              { value: "all", label: `全部 ${pairs.cases.length}` },
              { value: "worse", label: `变差 ${counts.worse}` },
              { value: "better", label: `变好 ${counts.better}` },
            ]}
          />
        </header>
        <Table
          size="middle"
          rowKey={(row) => row.caseKey}
          dataSource={rows}
          pagination={rows.length > 20 ? { pageSize: 20, showSizeChanger: false } : false}
          locale={{ emptyText: "没有符合条件的用例" }}
          expandable={{ expandRowByClick: true, expandedRowRender: (row) => <CaseCompare row={row} /> }}
          columns={[
            { title: "用例", dataIndex: "caseKey", render: (value) => <b>{text(value)}</b> },
            { title: "结果", width: 90, render: (_value, row) => <Tag color={VERDICT[row.verdict].color}>{VERDICT[row.verdict].label}</Tag> },
            { title: "基线评分", width: 100, render: (_value, row) => score(row.leftJudge) },
            { title: "实验评分", width: 100, render: (_value, row) => score(row.rightJudge) },
            { title: "差值", width: 100, render: (_value, row) => <Delta value={row.delta} /> },
            {
              title: "变差的指标",
              render: (_value, row) =>
                row.worse.length ? <span className="ex-worse">{row.worse.join("、")}</span> : <span className="muted">—</span>,
            },
            {
              title: "变好的指标",
              render: (_value, row) =>
                row.better.length ? <span className="ex-better">{row.better.join("、")}</span> : <span className="muted">—</span>,
            },
          ]}
        />
      </section>
    </QueryState>
  );
}

function MetricRow({ item }: { item: MetricDelta }) {
  const width = item.delta === null || item.count ? 0 : Math.min(Math.abs(item.delta), 1) * 50;
  return (
    <div className="ex-metric">
      <span className="ex-metric-name">{item.title}</span>
      <span className="ex-metric-side">{item.leftText}</span>
      <span className="ex-metric-side">{item.rightText}</span>
      <span className="ex-diverge">
        <i className="axis" />
        {width > 0 ? (
          <i
            className={(item.delta ?? 0) > 0 ? "up" : "down"}
            style={(item.delta ?? 0) > 0 ? { left: "50%", width: `${Math.max(width, 1)}%` } : { right: "50%", width: `${Math.max(width, 1)}%` }}
          />
        ) : null}
      </span>
      <Delta value={item.delta} count={item.count} />
    </div>
  );
}

function Delta({ value, count = false }: { value: number | null; count?: boolean }) {
  if (value === null) return <span className="muted">—</span>;
  if (Math.abs(value) < 0.0005) return <span className="muted">持平</span>;
  if (count) return <span className="muted">{value > 0 ? "+" : ""}{value.toFixed(1)}</span>;
  return <b className={value > 0 ? "ex-better" : "ex-worse"}>{value > 0 ? "▲" : "▼"} {Math.abs(value).toFixed(3)}</b>;
}

function score(value: number | null) {
  return value === null ? <span className="muted">未评分</span> : <b>{value.toFixed(2)}</b>;
}

function CaseCompare({ row }: { row: CaseDelta }) {
  const keys = [...new Set([...row.left.keys(), ...row.right.keys()])];
  return (
    <div className="ex-case">
      {keys.map((key) => {
        const before = row.left.get(key);
        const after = row.right.get(key);
        return (
          <div key={key} className="ex-case-row">
            <span>{before?.metricKey === "rubric_judge" ? "提示词评分" : nameOf(before ?? after)}</span>
            <span>{cellText(before)}</span>
            <span>→</span>
            <span>{cellText(after)}</span>
            <small className="muted">{after?.reason || before?.reason || ""}</small>
          </div>
        );
      })}
    </div>
  );
}

function nameOf(cell: Cell | undefined): string {
  return cell ? describeMetric(cell.metricKey).title : "";
}

function cellText(cell: Cell | undefined): string {
  if (!cell) return "没有";
  if (cell.score !== null) return cell.score.toFixed(2);
  if (cell.raw !== null) return String(cell.raw);
  return STATUS_WORD[cell.status] ?? "没有数值";
}
