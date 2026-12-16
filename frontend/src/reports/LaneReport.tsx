import { useQuery } from "@tanstack/react-query";
import { Button } from "antd";
import { useMemo, useState } from "react";
import { api, ApiError, type JsonRecord } from "../api/client";
import { KnowledgeReview, type Review } from "../components/KnowledgeReview";
import { QueryState } from "../components/States";
import { asRecord, formatMetric, numberOrNull, text } from "../lib/display";
import { toast } from "../lib/toast";
import {
  buildMatrix,
  conclusionText,
  formatOverall,
  JUDGE_KEY,
  keyMetrics,
  missingGroups,
  summarize,
  type Matrix,
  type MetricInput,
  type MetricSummary,
} from "./matrix";
import { CaseHeatmap, MeanBars, StatusBars } from "./ReportFigures";
import { shownScore } from "./scoreView";
import type { ReportLane } from "./sections";

export function useRunReport(projectId: string, token: string, runId: string, lane: ReportLane, active = false) {
  return useQuery({
    queryKey: ["report", projectId, runId, lane],
    queryFn: ({ signal }) =>
      lane === "AGENT"
        ? api.agentReport(token, projectId, runId, signal)
        : api.report(token, projectId, runId, signal),
    refetchInterval: active ? 3000 : false,
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
}

export function useRunTrials(projectId: string, token: string, runId: string, active = false) {
  return useQuery({
    queryKey: ["trials", projectId, runId, "picker"],
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, 1, signal, 100),
    refetchInterval: active ? 3000 : false,
  });
}

export function metricInputs(report: JsonRecord | undefined): MetricInput[] {
  const rows = Array.isArray(report?.metricResults) ? report.metricResults : [];
  return rows
    .map((item) => asRecord(item))
    .filter((row): row is JsonRecord => row !== null && text(row.metricKey) !== JUDGE_KEY)
    .map((row) => {
      const status = text(row.status);
      const ratio = asRecord(row.ratio);
      const numerator = numberOrNull(ratio?.numerator);
      const denominator = numberOrNull(ratio?.denominator);
      return {
        caseKey: text(row.caseKey),
        metricKey: text(row.metricKey),
        status,
        value: shownScore({ status, value: numberOrNull(row.value), normalized: numberOrNull(row.normalized) }),
        rawValue: numberOrNull(row.value),
        ratio: numerator !== null && denominator !== null && denominator > 0 ? { numerator, denominator } : null,
        reason: text(row.reason),
      };
    });
}

export function judgeInputs(judges: JsonRecord[]) {
  return judges
    .filter((row) => row.executionResultId && row.batchId)
    .map((row) => ({
      caseKey: text(row.caseKey),
      score: numberOrNull(row.score),
      status: text(row.status),
      reason: text(row.reason) || text(row.error),
    }));
}

const FAILED_TRIALS = new Set(["TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"]);

export function LaneReport({
  projectId,
  token,
  runId,
  lane,
  active,
  judges,
  onOpenCase,
}: {
  projectId: string;
  token: string;
  runId: string;
  lane: ReportLane;
  active: boolean;
  judges: JsonRecord[];
  onOpenCase: (caseKey: string) => void;
}) {
  const report = useRunReport(projectId, token, runId, lane, active);
  const trials = useRunTrials(projectId, token, runId, active);
  const judgeRows = useMemo(() => judgeInputs(judges), [judges]);
  const matrix = useMemo(
    () => buildMatrix(lane, metricInputs(report.data), judgeRows),
    [lane, report.data, judgeRows],
  );
  const summary = useMemo(() => summarize(matrix), [matrix]);
  const cards = keyMetrics(lane, summary);
  const samples = trials.data?.data ?? [];
  const caseCount = trials.data?.pagination.total ?? samples.length;
  const executed = samples.filter((row) => row.executionResultId).length;
  const failed = samples.filter((row) => FAILED_TRIALS.has(text(row.status))).length;
  const conclusion = conclusionText(caseCount, summary);
  const assistant = asRecord(report.data?.assistant);
  const knowledgeReview = asRecord(report.data?.knowledgeReview);
  const review =
    knowledgeReview && Array.isArray(knowledgeReview.rows)
      ? (knowledgeReview as unknown as Review)
      : null;
  const reviewMetrics = asRecord(report.data?.metrics) ?? {};
  const notReady = report.error instanceof ApiError && report.error.status === 404;

  if (notReady) {
    return (
      <section className="trace-waiting">
        <h2>{active ? "这条测评还在跑" : "这条测评没有汇总结果"}</h2>
        <p>{active ? "跑完以后这里会出现图表和分析，页面会自己更新。" : "没有可以展示的指标。可以在「用例」里看每个样本的执行情况。"}</p>
      </section>
    );
  }

  return (
    <QueryState isLoading={report.isLoading} error={report.error}>
      <div className="report-facts">
        <Fact label="用例" value={String(caseCount)} />
        <Fact label="有回答" value={`${executed}/${caseCount}`} />
        <Fact label="执行失败" value={String(failed)} tone={failed > 0 ? "bad" : undefined} />
        <Fact label="评测覆盖" value={formatMetric(report.data?.evaluationCoverage)} />
        <Fact label="打分出错" value={formatMetric(report.data?.judgeErrorRate)} />
        <Fact label="基础设施错误" value={formatMetric(report.data?.infrastructureErrorRate)} />
      </div>

      {review ? (
        <KnowledgeReview metrics={reviewMetrics} review={review} runId={runId} />
      ) : null}

      {cards.length > 0 ? (
        <div className="kpi-grid">
          {cards.map((item) => (
            <div key={item.key} className="kpi-card">
              <span className="kpi-title">{item.title}</span>
              <strong>{formatOverall(item)}</strong>
              <span className="kpi-note">
                {item.basisNote}
                {item.errors > 0 ? ` · 出错 ${item.errors}` : ""}
              </span>
            </div>
          ))}
        </div>
      ) : null}

      {matrix.cells.length === 0 ? (
        <section className="trace-waiting">
          <h2>这次没有算出指标</h2>
          <p>
            {failed > 0
              ? `${failed} 个用例执行失败，没有回答可以评分。到「用例」里能看到每条的执行状态。`
              : "没有可以画的数值。到「用例」里能看到每条的执行状态。"}
          </p>
        </section>
      ) : (
        <ReportCharts matrix={matrix} summary={summary} onOpenCase={onOpenCase} />
      )}

      <section className="report-card">
        <header>
          <h2>综合分析</h2>
        </header>
        <p>{conclusion}</p>
        {judgeRows.some((row) => row.reason) ? (
          <p className="muted">每个用例的打分理由在「用例」里，点开那一行就能看到。</p>
        ) : null}
      </section>
      <AnalysisAssistant
        projectId={projectId}
        token={token}
        runId={runId}
        modelName={text(assistant?.modelName)}
        available={assistant?.available === true}
        hasNumbers={matrix.cells.length > 0}
      />
    </QueryState>
  );
}

function ReportCharts({
  matrix,
  summary,
  onOpenCase,
}: {
  matrix: Matrix;
  summary: MetricSummary[];
  onOpenCase: (caseKey: string) => void;
}) {
  const counted = summary.filter((item) => item.basis === "count" && item.countMean !== null);
  const missing = missingGroups(summary);
  return (
    <>
      <section className="report-card">
        <header>
          <h2>用例 × 指标</h2>
          <p className="muted">颜色是 0 到 1 的得分。点一格打开这个用例的 Trace。</p>
        </header>
        <CaseHeatmap matrix={matrix} summary={summary} onPick={onOpenCase} />
      </section>
      <div className="report-figures">
        <section className="report-card">
          <header>
            <h2>各指标总体</h2>
            <p className="muted">
              调用类指标把所有用例的分子、分母加总再相除；通过类指标是通过的用例占比；评分类指标是有数用例的平均。右侧写明口径。
            </p>
          </header>
          <MeanBars summary={summary} />
        </section>
        <section className="report-card">
          <header>
            <h2>各指标状态</h2>
            <p className="muted">没数是因为缺数据、不适用还是出错。</p>
          </header>
          <StatusBars summary={summary} />
        </section>
      </div>
      {counted.length > 0 || missing.length > 0 ? (
        <section className="report-card report-notes">
          {counted.map((item) => (
            <p key={item.key}>
              <b>{item.title}</b> 是计数，不在总体图里，{item.basisNote}。
            </p>
          ))}
          {missing.map((group) => (
            <p key={group.reason}>
              <b>{group.titles.length} 项没有数值</b>：{group.titles.join("、")}。原因：{group.reason}。
            </p>
          ))}
        </section>
      ) : null}
    </>
  );
}

function Fact({ label, value, tone }: { label: string; value: string; tone?: "bad" }) {
  return (
    <div className={tone === "bad" ? "report-fact bad" : "report-fact"}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function AnalysisAssistant({
  projectId,
  token,
  runId,
  modelName,
  available,
  hasNumbers,
}: {
  projectId: string;
  token: string;
  runId: string;
  modelName: string;
  available: boolean;
  hasNumbers: boolean;
}) {
  const [loading, setLoading] = useState(false);
  const [summary, setSummary] = useState("");
  const [points, setPoints] = useState<string[]>([]);
  const who = modelName || "这一类正在使用的打分模型";

  async function generate() {
    setLoading(true);
    try {
      const result = await api.analyzeRun(token, projectId, runId);
      if (text(result.status) !== "READY" || !text(result.summary)) {
        setSummary("");
        setPoints([]);
        toast(text(result.error) || "分析没有生成", "bad");
        return;
      }
      setSummary(text(result.summary));
      setPoints(Array.isArray(result.points) ? result.points.map((item) => text(item)).filter(Boolean) : []);
    } catch (caught) {
      setSummary("");
      setPoints([]);
      toast(caught instanceof ApiError ? caught.message : "分析没有生成", "bad");
    } finally {
      setLoading(false);
    }
  }

  const note = !available
    ? "这一类还没有正在使用的打分模型，分析助手不能生成说明。"
    : !hasNumbers
      ? "这次没有算出数值，没有可以解释的内容。"
      : `使用「${who}」解释上面的数字。它不打新的分数，也不重新调用被测系统。说明留在当前页面，刷新后需要再生成。`;

  return (
    <section className="report-card">
      <header>
        <h2>分析助手</h2>
        <p className="muted">{note}</p>
      </header>
      <Button type="primary" disabled={!available || !hasNumbers} loading={loading} onClick={() => void generate()}>
        生成分析
      </Button>
      {summary ? (
        <div className="analysis-note">
          <p>{summary}</p>
          {points.length > 0 ? (
            <ul>
              {points.map((point) => (
                <li key={point}>{point}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
