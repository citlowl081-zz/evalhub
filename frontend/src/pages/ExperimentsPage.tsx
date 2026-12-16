import { SwapOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Empty, Select, Table, Tag, Tooltip } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { describeMetric } from "../evaluators/catalog";
import { asRecord, formatMetric, isActiveRun, numberOrNull, text } from "../lib/display";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

const EMPTY_ROWS: JsonRecord[] = [];

const STATUS_LABEL: Record<string, { label: string; color: string }> = {
  QUEUED: { label: "排队中", color: "default" },
  RUNNING: { label: "运行中", color: "processing" },
  COMPLETED: { label: "已完成", color: "success" },
  COMPLETED_WITH_ERRORS: { label: "评测不完整", color: "warning" },
  INCOMPLETE: { label: "未完成", color: "warning" },
  FAILED: { label: "失败", color: "error" },
  CANCELLED: { label: "已取消", color: "default" },
};

const LANE_LABEL: Record<string, string> = {
  RAG: "RAG",
  AGENT: "Agent",
  LLM: "通用 LLM",
  OTHER: "未分类",
};

const FACTOR_LABEL: Record<string, string> = {
  dataset_version_id: "数据集版本不同",
  benchmark_version_id: "评测方案不同",
  target_version_id: "被测系统版本不同",
  evaluator_set_hash: "指标集合不同",
  judge_set_hash: "评分模型或提示词不同",
  execution_conditions_hash: "执行条件不同",
  rag_mode: "RAG 模式不同",
  workflow_id: "任务流程不同",
};

type MetricDiffRow = {
  metricKey: string;
  title: string;
  left: number | null;
  right: number | null;
  delta: number | null;
  leftValid: number;
  rightValid: number;
  leftNotApplicable: number;
  rightNotApplicable: number;
};

type SampleDiffRow = {
  metricKey: string;
  title: string;
  left: number | null;
  right: number | null;
  delta: number | null;
  leftStatus: string;
  rightStatus: string;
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
  const spec = asRecord(run.spec) ?? {};
  const manifest = asRecord(spec.manifest) ?? {};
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
  runs: JsonRecord[],
  platform: string | null,
): [string, string] {
  const withId = runs.filter((run) => Boolean(text(run.id)));
  if (withId.length === 0) {
    return ["", ""];
  }
  const finished = withId.filter((run) => !isActiveRun(text(run.status)));
  const pool = newestFirst(finished.length >= 2 ? finished : withId);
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

function metricNumber(value: unknown): number | null {
  const row = asRecord(value);
  return numberOrNull(row?.value) ?? numberOrNull(value);
}

export function buildMetricDiffRows(
  leftReport: unknown,
  rightReport: unknown,
): MetricDiffRow[] {
  const leftMetrics = asRecord(asRecord(leftReport)?.metrics) ?? {};
  const rightMetrics = asRecord(asRecord(rightReport)?.metrics) ?? {};
  const keys = Array.from(new Set([...Object.keys(leftMetrics), ...Object.keys(rightMetrics)]));
  return keys
    .map((metricKey) => {
      const left = asRecord(leftMetrics[metricKey]) ?? {};
      const right = asRecord(rightMetrics[metricKey]) ?? {};
      const leftValue = metricNumber(left);
      const rightValue = metricNumber(right);
      return {
        metricKey,
        title: describeMetric(metricKey).title,
        left: leftValue,
        right: rightValue,
        delta: leftValue === null || rightValue === null ? null : rightValue - leftValue,
        leftValid: numberOrNull(left.validCount) ?? 0,
        rightValid: numberOrNull(right.validCount) ?? 0,
        leftNotApplicable: numberOrNull(left.notApplicableCount) ?? 0,
        rightNotApplicable: numberOrNull(right.notApplicableCount) ?? 0,
      };
    })
    .sort((left, right) => left.title.localeCompare(right.title, "zh"));
}

function sampleScore(value: unknown): number | null {
  const score = asRecord(value);
  const scoreValue = asRecord(score?.value);
  return numberOrNull(scoreValue?.numeric) ?? numberOrNull(score?.normalized);
}

function buildSampleRows(rows: JsonRecord[] | undefined): SampleDiffRow[] {
  return (rows ?? []).map((row) => {
    const left = asRecord(row.left);
    const right = asRecord(row.right);
    const leftValue = sampleScore(left);
    const rightValue = sampleScore(right);
    const metricKey = text(row.metricKey);
    return {
      metricKey,
      title: describeMetric(metricKey).title,
      left: leftValue,
      right: rightValue,
      delta: leftValue === null || rightValue === null ? null : rightValue - leftValue,
      leftStatus: text(left?.status),
      rightStatus: text(right?.status),
    };
  });
}

function statusLabel(value: unknown): string {
  const key = text(value);
  return STATUS_LABEL[key]?.label ?? (key || "未知");
}

function laneLabel(value: unknown): string {
  const key = text(value);
  return LANE_LABEL[key] ?? (key || "未分类");
}

function factorLabel(value: string): string {
  return FACTOR_LABEL[value] ?? value;
}

function formatDelta(value: number | null): string {
  if (value === null) {
    return "—";
  }
  if (Math.abs(value) < 0.0005) {
    return "0.000";
  }
  return `${value > 0 ? "+" : ""}${value.toFixed(3)}`;
}

function formatDateTime(value: unknown): string {
  const date = new Date(text(value));
  if (Number.isNaN(date.getTime())) {
    return "未记录";
  }
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function runOptionLabel(row: JsonRecord): string {
  const displayName = text(row.displayName);
  const name = displayName || [text(row.pipelineCode), text(row.name)].filter(Boolean).join(" · ");
  const status = statusLabel(row.status);
  return `${name || "未命名运行"} · ${status}`;
}

function loadRunReport(
  token: string,
  projectId: string,
  run: JsonRecord | undefined,
  signal: AbortSignal,
) {
  const runId = text(run?.id);
  return text(run?.lane) === "AGENT"
    ? api.agentReport(token, projectId, runId, signal)
    : api.report(token, projectId, runId, signal);
}

export function ExperimentsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const [leftRunId, setLeftRunId] = useState("");
  const [rightRunId, setRightRunId] = useState("");
  const [leftBatchId, setLeftBatchId] = useState("");
  const [rightBatchId, setRightBatchId] = useState("");
  const autoPairApplied = useRef(false);
  const autoBatchApplied = useRef(false);

  const runs = useQuery({
    queryKey: ["experiment-runs", projectId],
    queryFn: ({ signal }) =>
      api.runBoard(token, projectId, { page: 1, pageSize: 100, order: "desc" }, signal),
  });
  const runRows = runs.data?.data ?? EMPTY_ROWS;
  const leftRun = runRows.find((row) => text(row.id) === leftRunId);
  const rightRun = runRows.find((row) => text(row.id) === rightRunId);

  useEffect(() => {
    if (autoPairApplied.current || !runs.isSuccess) {
      return;
    }
    const [left, right] = chooseDefaultRunPair(runRows, platform);
    setLeftRunId(left);
    setRightRunId(right);
    autoPairApplied.current = true;
  }, [platform, runRows, runs.isSuccess]);

  const bothSelected = Boolean(leftRunId && rightRunId && leftRunId !== rightRunId);
  const comparison = useQuery({
    queryKey: ["compare-runs", projectId, leftRunId, rightRunId],
    enabled: bothSelected,
    queryFn: ({ signal }) =>
      api.compareRuns(token, projectId, leftRunId, rightRunId, signal),
  });
  const comparable = comparison.data?.comparable === true;
  const canCompareMetrics = Boolean(
    comparable &&
      leftRun &&
      rightRun &&
      !isActiveRun(text(leftRun.status)) &&
      !isActiveRun(text(rightRun.status)),
  );

  const leftReport = useQuery({
    queryKey: ["experiment-report", projectId, leftRunId, text(leftRun?.lane)],
    enabled: canCompareMetrics,
    queryFn: ({ signal }) => loadRunReport(token, projectId, leftRun, signal),
  });
  const rightReport = useQuery({
    queryKey: ["experiment-report", projectId, rightRunId, text(rightRun?.lane)],
    enabled: canCompareMetrics,
    queryFn: ({ signal }) => loadRunReport(token, projectId, rightRun, signal),
  });
  const leftTrials = useQuery({
    queryKey: ["experiment-trials", projectId, leftRunId],
    enabled: canCompareMetrics,
    queryFn: ({ signal }) => api.listTrials(token, projectId, leftRunId, 1, signal, 100),
  });
  const rightTrials = useQuery({
    queryKey: ["experiment-trials", projectId, rightRunId],
    enabled: canCompareMetrics,
    queryFn: ({ signal }) => api.listTrials(token, projectId, rightRunId, 1, signal, 100),
  });
  const sampleDiff = useQuery({
    queryKey: ["sample-diff", projectId, leftBatchId, rightBatchId],
    enabled: canCompareMetrics && Boolean(leftBatchId && rightBatchId),
    queryFn: ({ signal }) => api.sampleDiff(token, projectId, leftBatchId, rightBatchId, signal),
  });

  useEffect(() => {
    if (!canCompareMetrics || autoBatchApplied.current) {
      return;
    }
    const leftSamples = leftTrials.data?.data ?? EMPTY_ROWS;
    const rightSamples = rightTrials.data?.data ?? EMPTY_ROWS;
    const left = leftSamples.find((row) => Boolean(text(row.evaluationBatchId)));
    if (!left) {
      return;
    }
    const right =
      rightSamples.find(
        (row) =>
          text(row.caseKey) === text(left.caseKey) && Boolean(text(row.evaluationBatchId)),
      ) ?? rightSamples.find((row) => Boolean(text(row.evaluationBatchId)));
    if (!right) {
      return;
    }
    setLeftBatchId(text(left.evaluationBatchId));
    setRightBatchId(text(right.evaluationBatchId));
    autoBatchApplied.current = true;
  }, [canCompareMetrics, leftTrials.data, rightTrials.data]);

  const metricRows = useMemo(
    () => buildMetricDiffRows(leftReport.data, rightReport.data),
    [leftReport.data, rightReport.data],
  );
  const sampleRows = useMemo(() => buildSampleRows(sampleDiff.data), [sampleDiff.data]);
  const runOptions = runRows.map((row) => ({
    value: text(row.id),
    label: runOptionLabel(row),
  }));
  const leftOptions = runOptions.filter((item) => item.value !== rightRunId);
  const rightOptions = runOptions.filter((item) => item.value !== leftRunId);
  const leftSampleOptions = (leftTrials.data?.data ?? EMPTY_ROWS)
    .filter((row) => Boolean(text(row.evaluationBatchId)))
    .map((row) => ({
      value: text(row.evaluationBatchId),
      label: `${text(row.caseKey) || "未命名样本"} · 第 ${text(row.trialIndex)} 次`,
    }));
  const rightSampleOptions = (rightTrials.data?.data ?? EMPTY_ROWS)
    .filter((row) => Boolean(text(row.evaluationBatchId)))
    .map((row) => ({
      value: text(row.evaluationBatchId),
      label: `${text(row.caseKey) || "未命名样本"} · 第 ${text(row.trialIndex)} 次`,
    }));

  function changeLeftRun(value: string) {
    setLeftRunId(value);
    setLeftBatchId("");
    autoBatchApplied.current = false;
  }

  function changeRightRun(value: string) {
    setRightRunId(value);
    setRightBatchId("");
    autoBatchApplied.current = false;
  }

  function swapRuns() {
    setLeftRunId(rightRunId);
    setRightRunId(leftRunId);
    setLeftBatchId(rightBatchId);
    setRightBatchId(leftBatchId);
  }

  return (
    <div className="page experiment-page">
      <div className="page-heading">
        <div>
          <h1>实验对比</h1>
          <p>用 A/B 两张卡片确认两次运行的固定条件，再查看可比较的指标差异。不可比时只说明原因，不展示性能提升结论。</p>
        </div>
      </div>
      <QueryState isLoading={runs.isLoading} error={runs.error}>
        {runRows.length === 0 ? (
          <Empty description="当前项目还没有评测任务">
            <Button
              type="primary"
              onClick={() =>
                navigate(platform ? `/runs?create=1&module=${platform}` : "/runs?create=1")
              }
            >
              {platform ? `创建${platformLabel(platform)}测评` : "创建评测"}
            </Button>
          </Empty>
        ) : (
          <div className="experiment-workbench">
            <section className="panel experiment-selector-panel">
              <div className="experiment-pick">
                <label htmlFor="experiment-left-run">A · 基准运行</label>
                <Select
                  id="experiment-left-run"
                  showSearch
                  optionFilterProp="label"
                  placeholder="选择基准运行"
                  value={leftRunId || undefined}
                  options={leftOptions}
                  onChange={changeLeftRun}
                />
              </div>
              <Tooltip title="交换 A/B">
                <Button
                  className="experiment-swap"
                  icon={<SwapOutlined />}
                  aria-label="交换 A/B"
                  disabled={!leftRunId || !rightRunId}
                  onClick={swapRuns}
                />
              </Tooltip>
              <div className="experiment-pick">
                <label htmlFor="experiment-right-run">B · 对比运行</label>
                <Select
                  id="experiment-right-run"
                  showSearch
                  optionFilterProp="label"
                  placeholder="选择对比运行"
                  value={rightRunId || undefined}
                  options={rightOptions}
                  onChange={changeRightRun}
                />
              </div>
            </section>

            <div className="experiment-run-grid">
              <RunSnapshot
                side="A"
                caption="基准运行"
                run={leftRun}
                onOpen={leftRun ? () => navigate(`/runs/${text(leftRun.id)}`) : undefined}
              />
              <RunSnapshot
                side="B"
                caption="对比运行"
                run={rightRun}
                onOpen={rightRun ? () => navigate(`/runs/${text(rightRun.id)}`) : undefined}
              />
            </div>

            {!bothSelected ? (
              <section className="panel experiment-placeholder">
                <h2>再选择一次运行</h2>
                <p>选择同一个项目里的另一次运行后，会先检查数据集、评测方案、指标和评分模型是否一致。</p>
              </section>
            ) : (
              <QueryState isLoading={comparison.isLoading} error={comparison.error}>
                {comparison.data ? (
                  <>
                    <ComparisonBanner value={comparison.data} />
                    {comparable ? (
                      <MetricComparison
                        rows={metricRows}
                        isLoading={leftReport.isLoading || rightReport.isLoading}
                        error={leftReport.error ?? rightReport.error}
                      />
                    ) : (
                      <section className="panel experiment-placeholder">
                        <h2>不可比时只看差异，不比较分数</h2>
                        <p>固定条件不一致，任何“提升”或“下降”都不可信。可以改选同一数据集和评测方案的运行，或打开两侧运行查看各自报告。</p>
                      </section>
                    )}
                  </>
                ) : null}
              </QueryState>
            )}

            {canCompareMetrics ? (
              <section className="panel experiment-sample-panel">
                <div className="panel-head">
                  <div>
                    <h2>逐题对比</h2>
                    <p className="muted">可选：选择两次运行中的同一道题，比较这道题的指标结果。</p>
                  </div>
                </div>
                {leftSampleOptions.length === 0 || rightSampleOptions.length === 0 ? (
                  <p className="muted">这两次运行没有可对比的评分批次。</p>
                ) : (
                  <>
                    <div className="experiment-sample-selectors">
                      <div className="experiment-pick">
                        <label htmlFor="experiment-left-sample">A 运行样本</label>
                        <Select
                          id="experiment-left-sample"
                          showSearch
                          optionFilterProp="label"
                          placeholder="选择 A 样本"
                          value={leftBatchId || undefined}
                          options={leftSampleOptions}
                          onChange={setLeftBatchId}
                        />
                      </div>
                      <div className="experiment-pick">
                        <label htmlFor="experiment-right-sample">B 运行样本</label>
                        <Select
                          id="experiment-right-sample"
                          showSearch
                          optionFilterProp="label"
                          placeholder="选择 B 样本"
                          value={rightBatchId || undefined}
                          options={rightSampleOptions}
                          onChange={setRightBatchId}
                        />
                      </div>
                    </div>
                    {leftBatchId && rightBatchId ? (
                      <QueryState isLoading={sampleDiff.isLoading} error={sampleDiff.error}>
                        <SampleMetricTable rows={sampleRows} />
                      </QueryState>
                    ) : (
                      <p className="muted">选择两侧样本后显示逐题差异。</p>
                    )}
                  </>
                )}
              </section>
            ) : null}
          </div>
        )}
      </QueryState>
    </div>
  );
}

function RunSnapshot({
  side,
  caption,
  run,
  onOpen,
}: {
  side: "A" | "B";
  caption: string;
  run?: JsonRecord;
  onOpen?: () => void;
}) {
  if (!run) {
    return (
      <section className="experiment-run-card empty" aria-label={`${side} ${caption}`}>
        <span className="experiment-side">{side}</span>
        <h2>{caption}</h2>
        <p className="muted">还没有选择运行。</p>
      </section>
    );
  }
  const status = STATUS_LABEL[text(run.status)];
  const total = text(run.totalTrials) || "0";
  const completed = text(run.completedTrials) || "0";
  const failed = text(run.failedTrials) || "0";
  const scored = text(run.scoredCount) || "0";
  return (
    <section className="experiment-run-card" aria-label={`${side} ${caption}`}>
      <header>
        <div>
          <span className="experiment-side">{side} · {caption}</span>
          <h2>{text(run.canonicalName) || text(run.displayName) || text(run.name) || "未命名运行"}</h2>
          <div className="experiment-run-tags">
            <span className="pipeline-code">{text(run.pipelineCode) || "—"}</span>
            <Tag color={status?.color}>{status?.label ?? text(run.status)}</Tag>
            <Tag>{laneLabel(run.lane)}</Tag>
          </div>
        </div>
        {onOpen ? (
          <Button type="link" onClick={onOpen}>
            打开运行
          </Button>
        ) : null}
      </header>
      <dl className="experiment-run-facts">
        <div>
          <dt>数据集</dt>
          <dd>
            {text(run.datasetName)
              ? `${text(run.datasetName)}${run.datasetVersion ? ` · v${text(run.datasetVersion)}` : ""}`
              : "未记录"}
          </dd>
        </div>
        <div>
          <dt>被测系统</dt>
          <dd>{text(run.targetDisplayName) || text(run.targetName) || "未记录"}</dd>
        </div>
        <div>
          <dt>执行进度</dt>
          <dd>{`完成 ${completed}/${total}${Number(failed) > 0 ? ` · 失败 ${failed}` : ""}`}</dd>
        </div>
        <div>
          <dt>打分</dt>
          <dd>{`${scored}/${total} 已打分`}</dd>
        </div>
        <div>
          <dt>创建时间</dt>
          <dd>{formatDateTime(run.createdAt)}</dd>
        </div>
      </dl>
    </section>
  );
}

function ComparisonBanner({ value }: { value: JsonRecord }) {
  const comparable = value.comparable === true;
  const allowed = Array.isArray(value.allowedChanges) ? value.allowedChanges.map(text) : [];
  const undeclared = Array.isArray(value.undeclaredChanges) ? value.undeclaredChanges.map(text) : [];
  const missing = Array.isArray(value.missingFactors) ? value.missingFactors.map(text) : [];
  return (
    <section className="panel experiment-outcome">
      <Alert
        type={comparable ? "success" : "warning"}
        showIcon
        message={comparable ? "两次运行可比" : "两次运行不可比"}
        description={
          comparable
            ? "固定条件一致，可以比较下面列出的指标。"
            : "固定条件不一致，不展示分数差值；“提升”或“下降”在这种情况下没有意义。"
        }
      />
      {allowed.length > 0 ? (
        <ReasonGroup label="实验变量" tone="blue" values={allowed} />
      ) : null}
      {undeclared.length > 0 ? (
        <ReasonGroup label="阻断差异" tone="orange" values={undeclared} />
      ) : null}
      {missing.length > 0 ? (
        <ReasonGroup label="缺少固定条件" tone="red" values={missing} />
      ) : null}
    </section>
  );
}

function ReasonGroup({
  label,
  tone,
  values,
}: {
  label: string;
  tone: "blue" | "orange" | "red";
  values: string[];
}) {
  return (
    <div className="experiment-reason-group">
      <span>{label}</span>
      <div className="experiment-reasons">
        {values.map((value) => (
          <Tag key={value} color={tone}>
            {factorLabel(value)}
          </Tag>
        ))}
      </div>
    </div>
  );
}

function MetricComparison({
  rows,
  isLoading,
  error,
}: {
  rows: MetricDiffRow[];
  isLoading: boolean;
  error: unknown;
}) {
  const columns: ColumnsType<MetricDiffRow> = [
    {
      title: "指标",
      width: 220,
      render: (_value, row) => (
        <div>
          <strong>{row.title}</strong>
          <div className="muted">{row.metricKey}</div>
        </div>
      ),
    },
    {
      title: "A 基准",
      width: 190,
      render: (_value, row) => (
        <div className="experiment-value">
          <strong>{row.left === null ? "无有效数值" : formatMetric(row.left)}</strong>
          <span>{`有效 ${row.leftValid} · 不适用 ${row.leftNotApplicable}`}</span>
        </div>
      ),
    },
    {
      title: "B 对比",
      width: 190,
      render: (_value, row) => (
        <div className="experiment-value">
          <strong>{row.right === null ? "无有效数值" : formatMetric(row.right)}</strong>
          <span>{`有效 ${row.rightValid} · 不适用 ${row.rightNotApplicable}`}</span>
        </div>
      ),
    },
    {
      title: "B - A",
      width: 130,
      render: (_value, row) => (
        <span className="experiment-delta">{formatDelta(row.delta)}</span>
      ),
    },
  ];
  return (
    <QueryState isLoading={isLoading} error={error}>
      <section className="panel experiment-metrics-panel">
        <div className="panel-head">
          <div>
            <h2>指标对比</h2>
            <p className="muted">只比较两次运行都具备的指标；缺失和不适用不会当成 0。</p>
          </div>
          <Tag>{rows.length} 项</Tag>
        </div>
        {rows.length === 0 ? (
          <p className="muted">两次运行都没有可比较的数值指标。</p>
        ) : (
          <Table
            className="experiment-metric-table"
            rowKey={(row) => row.metricKey}
            pagination={false}
            scroll={{ x: 760 }}
            dataSource={rows}
            columns={columns}
          />
        )}
      </section>
    </QueryState>
  );
}

function SampleMetricTable({ rows }: { rows: SampleDiffRow[] }) {
  const columns: ColumnsType<SampleDiffRow> = [
    { title: "指标", dataIndex: "title" },
    {
      title: "A 运行",
      width: 150,
      render: (_value, row) => (
        <span>
          {row.left === null ? "无有效数值" : formatMetric(row.left)}
          {row.leftStatus ? <small className="muted">{row.leftStatus}</small> : null}
        </span>
      ),
    },
    {
      title: "B 运行",
      width: 150,
      render: (_value, row) => (
        <span>
          {row.right === null ? "无有效数值" : formatMetric(row.right)}
          {row.rightStatus ? <small className="muted">{row.rightStatus}</small> : null}
        </span>
      ),
    },
    {
      title: "B - A",
      width: 110,
      render: (_value, row) => (
        <span className="experiment-delta">{formatDelta(row.delta)}</span>
      ),
    },
  ];
  return rows.length === 0 ? (
    <p className="muted">这两个评分批次没有返回指标。</p>
  ) : (
    <Table
      size="small"
      rowKey={(row) => row.metricKey}
      pagination={false}
      scroll={{ x: 620 }}
      dataSource={rows}
      columns={columns}
    />
  );
}
