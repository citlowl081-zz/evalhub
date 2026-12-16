import { SwapOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Empty, Segmented, Select, Table, Tag, Tooltip } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { describeMetric } from "../evaluators/catalog";
import { asRecord, formatMetric, isActiveRun, numberOrNull, text } from "../lib/display";
import { platformCreateLabel, projectPlatform } from "../projects/platform";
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
  RAG: "知识库",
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
  rag_mode: "知识库模式不同",
  workflow_id: "任务流程不同",
};

const CHANGE_LABEL: Record<string, { label: string; color: string }> = {
  IMPROVED: { label: "改善", color: "success" },
  REGRESSED: { label: "回归", color: "error" },
  UNCHANGED: { label: "不变", color: "default" },
  MISSING: { label: "缺数据", color: "warning" },
  NOT_COMPARABLE: { label: "不可比", color: "warning" },
  INCOMPLETE: { label: "不完整", color: "warning" },
};

type MetricDiffRow = {
  metricKey: string;
  title: string;
  left: number | null;
  right: number | null;
  delta: number | null;
  direction: string;
  unit: string;
  change: string;
  category: string;
  critical: boolean;
  countsAvailable: boolean;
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
  direction: string;
  change: string;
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

export function comparisonMetricRows(comparison: unknown): MetricDiffRow[] {
  const rows = Array.isArray(asRecord(comparison)?.metrics)
    ? (asRecord(comparison)?.metrics as unknown[])
    : [];
  return rows
    .map((item) => {
      const row = asRecord(item) ?? {};
      const left = asRecord(row.left) ?? {};
      const right = asRecord(row.right) ?? {};
      const metricKey = text(row.metricKey);
      return {
        metricKey,
        title: text(row.title) || describeMetric(metricKey).title,
        left: numberOrNull(left.value),
        right: numberOrNull(right.value),
        delta: numberOrNull(row.delta),
        direction: text(row.direction) || "HIGHER_IS_BETTER",
        unit: text(row.unit),
        change: text(row.change) || "MISSING",
        category: text(row.category) || "QUALITY",
        critical: row.critical === true,
        countsAvailable: row.countsAvailable === true,
        leftValid: numberOrNull(left.validCount) ?? 0,
        rightValid: numberOrNull(right.validCount) ?? 0,
        leftNotApplicable: numberOrNull(left.notApplicableCount) ?? 0,
        rightNotApplicable: numberOrNull(right.notApplicableCount) ?? 0,
      };
    })
    .sort(
      (left, right) =>
        Number(right.critical) - Number(left.critical) ||
        left.title.localeCompare(right.title, "zh"),
    );
}

function sampleScore(value: unknown): number | null {
  const score = asRecord(value);
  const scoreValue = asRecord(score?.value);
  return numberOrNull(scoreValue?.numeric) ?? numberOrNull(score?.normalized);
}

function sampleChange(
  left: number | null,
  right: number | null,
  direction: string,
): string {
  if (left === null || right === null) {
    return "MISSING";
  }
  const delta = right - left;
  if (Math.abs(delta) < 0.000001) {
    return "UNCHANGED";
  }
  const improved = direction === "LOWER_IS_BETTER" ? delta < 0 : delta > 0;
  return improved ? "IMPROVED" : "REGRESSED";
}

function buildSampleRows(
  rows: JsonRecord[] | undefined,
  metrics: Map<string, MetricDiffRow>,
): SampleDiffRow[] {
  return (rows ?? []).map((row) => {
    const left = asRecord(row.left);
    const right = asRecord(row.right);
    const leftValue = sampleScore(left);
    const rightValue = sampleScore(right);
    const metricKey = text(row.metricKey);
    const direction = metrics.get(metricKey)?.direction ?? "HIGHER_IS_BETTER";
    return {
      metricKey,
      title: describeMetric(metricKey).title,
      left: leftValue,
      right: rightValue,
      delta: leftValue === null || rightValue === null ? null : rightValue - leftValue,
      leftStatus: text(left?.status),
      rightStatus: text(right?.status),
      direction,
      change: sampleChange(leftValue, rightValue, direction),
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

export function runOptionDisplay(row: JsonRecord): { label: string; title: string } {
  const fullName =
    text(row.canonicalName) ||
    text(row.displayName) ||
    [text(row.pipelineCode), text(row.name)].filter(Boolean).join(" · ") ||
    "未命名运行";
  const status = statusLabel(row.status);
  const compact = fullName.length > 28 ? `${fullName.slice(0, 27)}…` : fullName;
  return {
    label: `${compact} · ${status}`,
    title: `${fullName} · ${status}`,
  };
}

export function ExperimentsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const [leftRunId, setLeftRunId] = useState(() => params.get("leftRunId") ?? "");
  const [rightRunId, setRightRunId] = useState(() => params.get("rightRunId") ?? "");
  const [leftBatchId, setLeftBatchId] = useState("");
  const [rightBatchId, setRightBatchId] = useState("");
  const autoPairApplied = useRef(
    Boolean(params.get("leftRunId") && params.get("rightRunId")),
  );
  const autoBatchApplied = useRef(false);

  const runs = useQuery({
    queryKey: ["experiment-runs", projectId, platform],
    queryFn: ({ signal }) =>
      api.runBoard(
        token,
        projectId,
        { page: 1, pageSize: 100, order: "desc", lane: platform ?? undefined },
        signal,
      ),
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
    () => comparisonMetricRows(comparison.data),
    [comparison.data],
  );
  const metricDirections = useMemo(
    () => new Map(metricRows.map((row) => [row.metricKey, row])),
    [metricRows],
  );
  const sampleRows = useMemo(
    () => buildSampleRows(sampleDiff.data, metricDirections),
    [metricDirections, sampleDiff.data],
  );
  const runOptions = runRows.map((row) => ({
    value: text(row.id),
    ...runOptionDisplay(row),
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
    setParams({ leftRunId: value, rightRunId }, { replace: true });
    setLeftBatchId("");
    autoBatchApplied.current = false;
  }

  function changeRightRun(value: string) {
    setRightRunId(value);
    setParams({ leftRunId, rightRunId: value }, { replace: true });
    setRightBatchId("");
    autoBatchApplied.current = false;
  }

  function swapRuns() {
    setLeftRunId(rightRunId);
    setRightRunId(leftRunId);
    setParams({ leftRunId: rightRunId, rightRunId: leftRunId }, { replace: true });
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
              {platform ? platformCreateLabel(platform) : "创建评测"}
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
                      <div className="experiment-diagnosis-action">
                        <Button
                          type="primary"
                          onClick={() =>
                            navigate(
                              `/runs/${rightRunId}?tab=diagnose&baselineRunId=${leftRunId}`,
                            )
                          }
                        >
                          查看 B 的完整诊断
                        </Button>
                      </div>
                    ) : null}
                    {comparable ? (
                      <MetricComparison
                        rows={metricRows}
                        isLoading={false}
                        error={null}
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
  const verdict = asRecord(value.verdict) ?? {};
  const status = text(verdict.status) || (comparable ? "UNCHANGED" : "INCOMPARABLE");
  const alertType =
    status === "REGRESSED"
      ? "error"
      : status === "INCOMPARABLE" || status === "INCOMPLETE" || status === "MIXED"
        ? "warning"
        : "success";
  const checks = (Array.isArray(value.checks) ? value.checks : [])
    .map(asRecord)
    .filter((item): item is JsonRecord => item !== null);
  return (
    <section className="panel experiment-outcome">
      <Alert
        type={alertType}
        showIcon
        message={
          <span className="experiment-verdict-title">
            {text(verdict.label) || (comparable ? "两次运行可比" : "两次运行不可比")}
            <Tag color={comparable ? "blue" : "red"}>
              {comparable ? "固定条件可比" : "固定条件不可比"}
            </Tag>
          </span>
        }
        description={
          text(verdict.summary) ||
          (comparable
            ? "固定条件一致，可以比较下面列出的指标。"
            : "固定条件不一致，不展示分数差值。")
        }
      />
      {Array.isArray(verdict.reasons) && verdict.reasons.length > 0 ? (
        <div className="experiment-verdict-reasons">
          {verdict.reasons.map(text).map((reason) => (
            <Tag key={reason} color="warning">
              {reason}
            </Tag>
          ))}
        </div>
      ) : null}
      {checks.length > 0 ? (
        <div className="experiment-check-grid">
          {checks.map((check) => {
            const key = text(check.key);
            const checkStatus = text(check.status);
            const label = text(check.label) || FACTOR_LABEL[key]?.replace(/不同$/, "") || key;
            const tone =
              checkStatus === "BLOCKED" || checkStatus === "MISSING"
                ? "red"
                : checkStatus === "ALLOWED"
                  ? "blue"
                  : "default";
            const note =
              checkStatus === "MATCH"
                ? `${label}一致`
                : checkStatus === "MISSING"
                  ? `缺少${label}`
                  : `${label}不同`;
            return (
              <Tag key={key} color={tone}>
                {note}
              </Tag>
            );
          })}
        </div>
      ) : null}
    </section>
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
  const [filter, setFilter] = useState<"ALL" | "IMPROVED" | "REGRESSED">("ALL");
  const shown = filter === "ALL" ? rows : rows.filter((row) => row.change === filter);
  const columns: ColumnsType<MetricDiffRow> = [
    {
      title: "指标",
      width: 250,
      render: (_value, row) => (
        <div>
          <strong>
            {row.title}
            {row.critical ? <Tag color="red">关键</Tag> : null}
          </strong>
          <div className="muted">
            {row.metricKey} · {row.direction === "LOWER_IS_BETTER" ? "越低越好" : "越高越好"}
            {row.unit ? ` · ${row.unit}` : ""}
          </div>
        </div>
      ),
    },
    {
      title: "A 基准",
      width: 190,
      render: (_value, row) => (
        <div className="experiment-value">
          <strong>{formatComparisonValue(row.left, row.unit)}</strong>
          {row.countsAvailable ? (
            <span>{`有效 ${row.leftValid} · 不适用 ${row.leftNotApplicable}`}</span>
          ) : null}
        </div>
      ),
    },
    {
      title: "B 对比",
      width: 190,
      render: (_value, row) => (
        <div className="experiment-value">
          <strong>{formatComparisonValue(row.right, row.unit)}</strong>
          {row.countsAvailable ? (
            <span>{`有效 ${row.rightValid} · 不适用 ${row.rightNotApplicable}`}</span>
          ) : null}
        </div>
      ),
    },
    {
      title: "B - A",
      width: 120,
      render: (_value, row) => (
        <span className="experiment-delta">{formatDelta(row.delta)}</span>
      ),
    },
    {
      title: "结论",
      width: 100,
      render: (_value, row) => <ChangeTag value={row.change} />,
    },
  ];
  return (
    <QueryState isLoading={isLoading} error={error}>
      <section className="panel experiment-metrics-panel">
        <div className="panel-head">
          <div>
            <h2>指标对比</h2>
            <p className="muted">方向由指标定义决定；缺失和不适用不会当成 0。</p>
          </div>
          <Segmented
            value={filter}
            onChange={(value) => setFilter(value as "ALL" | "IMPROVED" | "REGRESSED")}
            options={[
              { value: "ALL", label: `全部 ${rows.length}` },
              {
                value: "IMPROVED",
                label: `改善 ${rows.filter((row) => row.change === "IMPROVED").length}`,
              },
              {
                value: "REGRESSED",
                label: `回归 ${rows.filter((row) => row.change === "REGRESSED").length}`,
              },
            ]}
          />
        </div>
        {shown.length === 0 ? (
          <p className="muted">两次运行都没有可比较的数值指标。</p>
        ) : (
          <Table
            className="experiment-metric-table"
            rowKey={(row) => row.metricKey}
            pagination={false}
            scroll={{ x: 900 }}
            dataSource={shown}
            columns={columns}
          />
        )}
      </section>
    </QueryState>
  );
}

function formatComparisonValue(value: number | null, unit: string): string {
  if (value === null) {
    return "无有效数值";
  }
  if (unit === "ms") {
    return `${Math.round(value)} ms`;
  }
  if (unit === "Token" || unit === "次" || unit === "步") {
    return `${Math.round(value)} ${unit}`;
  }
  return formatMetric(value);
}

function ChangeTag({ value }: { value: string }) {
  const item = CHANGE_LABEL[value];
  return <Tag color={item?.color}>{item?.label ?? value}</Tag>;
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
    {
      title: "结论",
      width: 100,
      render: (_value, row) => <ChangeTag value={row.change} />,
    },
  ];
  return rows.length === 0 ? (
    <p className="muted">这两个评分批次没有返回指标。</p>
  ) : (
    <Table
      size="small"
      rowKey={(row) => row.metricKey}
      pagination={false}
      scroll={{ x: 760 }}
      dataSource={rows}
      columns={columns}
    />
  );
}
