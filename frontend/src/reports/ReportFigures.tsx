import * as echarts from "echarts";
import { useEffect, useMemo, useRef } from "react";
import { formatOverall, type Matrix, type MetricSummary } from "./matrix";

const TEXT = "#64748b";
const LINE = "#e2e8f0";
const EMPTY = "#e2e8f0";
const SCALE = ["#b42318", "#e9c46a", "#2f6b4f"];

export const STATUS_WORD: Record<string, string> = {
  PASSED: "通过",
  FAILED: "未通过",
  NOT_APPLICABLE: "不适用",
  DATA_MISSING: "缺少数据",
  JUDGE_ERROR: "打分出错",
  EVALUATOR_ERROR: "评分出错",
};

const STATUS_SERIES: { key: keyof MetricSummary; name: string; color: string }[] = [
  { key: "passed", name: "通过", color: "#2f6b4f" },
  { key: "failed", name: "未通过", color: "#b42318" },
  { key: "errors", name: "出错", color: "#d97706" },
  { key: "missing", name: "缺少数据", color: "#cbd5e1" },
  { key: "notApplicable", name: "不适用", color: "#e2e8f0" },
  { key: "pending", name: "未评分", color: "#94a3b8" },
];

export function CaseHeatmap({
  matrix,
  summary,
  onPick,
}: {
  matrix: Matrix;
  summary: MetricSummary[];
  onPick?: (caseKey: string) => void;
}) {
  const columns = useMemo(() => summary.filter((item) => item.valid > 0), [summary]);
  const option = useMemo<echarts.EChartsOption>(() => {
    const cellCount = columns.length * matrix.cases.length;
    const data = matrix.cases.flatMap((caseKey, row) =>
      columns.map((column, col) => {
        const hit = matrix.cells.find((item) => item.caseKey === caseKey && item.metricKey === column.key);
        return { value: [col, row, hit?.score ?? -1], status: hit?.status ?? "", reason: hit?.reason ?? "" };
      }),
    );
    return {
      tooltip: {
        confine: true,
        formatter: (params) => {
          const item = params as unknown as { data: { value: number[]; status: string; reason: string } };
          const [col, row, score] = item.data.value;
          const head = `${matrix.cases[row]} · ${columns[col]?.title ?? ""}`;
          const body = score >= 0 ? score.toFixed(3) : STATUS_WORD[item.data.status] ?? "没有数值";
          const reason = item.data.reason ? `<br/>${escapeHtml(item.data.reason).slice(0, 120)}` : "";
          return `${escapeHtml(head)}<br/><b>${body}</b>${reason}`;
        },
      },
      grid: { left: 8, right: 8, top: 36, bottom: 8, containLabel: true },
      xAxis: {
        type: "category",
        position: "top",
        data: columns.map((item) => item.title),
        axisLabel: { color: TEXT, fontSize: 11, interval: 0, rotate: columns.length > 6 ? 30 : 0 },
        axisLine: { show: false },
        axisTick: { show: false },
        splitArea: { show: false },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: matrix.cases,
        axisLabel: { color: TEXT, fontSize: 11 },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      visualMap: {
        show: false,
        min: 0,
        max: 1,
        dimension: 2,
        inRange: { color: SCALE },
        outOfRange: { color: EMPTY },
      },
      series: [
        {
          type: "heatmap",
          data,
          itemStyle: { borderColor: "#ffffff", borderWidth: 2, borderRadius: 4 },
          label: {
            show: cellCount <= 160,
            fontSize: 11,
            color: "#fff",
            formatter: (params) => {
              const score = (params.value as number[])[2];
              return score >= 0 ? score.toFixed(2) : "";
            },
          },
          emphasis: { itemStyle: { borderColor: "#2563eb", borderWidth: 1 } },
        },
      ],
    };
  }, [columns, matrix]);
  if (columns.length === 0) {
    return <p className="muted">还没有可以画的得分。缺少数据、不适用和出错不会画成 0。</p>;
  }
  const height = Math.max(160, matrix.cases.length * 34 + (columns.length > 6 ? 96 : 56));
  return (
    <div className="heatmap-frame">
      <Chart
        option={option}
        height={height}
        onClick={(params) => {
          const value = (params.value as number[] | undefined) ?? [];
          const caseKey = matrix.cases[value[1] ?? -1];
          if (caseKey && onPick) onPick(caseKey);
        }}
      />
      <div className="heatmap-legend">
        <span>0</span>
        <span className="heatmap-scale" />
        <span className="heatmap-gap">1</span>
        <span className="heatmap-empty" />
        <span>缺少数据、不适用或出错，不是 0 分</span>
      </div>
    </div>
  );
}

export function MeanBars({ summary }: { summary: MetricSummary[] }) {
  const rows = useMemo(
    () => summary.filter((item) => item.overall !== null).sort((a, b) => (a.overall ?? 0) - (b.overall ?? 0)),
    [summary],
  );
  const option = useMemo<echarts.EChartsOption>(
    () => ({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true },
      grid: { left: 8, right: 150, top: 8, bottom: 8, containLabel: true },
      xAxis: { type: "value", min: 0, max: 1, show: false },
      yAxis: {
        type: "category",
        data: rows.map((item) => item.title),
        axisLabel: { color: TEXT, fontSize: 11 },
        axisLine: { lineStyle: { color: LINE } },
        axisTick: { show: false },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 14,
          showBackground: true,
          backgroundStyle: { color: "#f3efe8", borderRadius: 7 },
          data: rows.map((item) => ({
            value: item.overall,
            itemStyle: { color: barColor(item.overall ?? 0), borderRadius: 7 },
            label: {
              show: true,
              position: "right",
              formatter: `${formatOverall(item)} · ${item.basisNote}`,
              color: TEXT,
              fontSize: 11,
            },
          })),
        },
      ],
    }),
    [rows],
  );
  if (rows.length === 0) {
    return <p className="muted">没有算出总体数值的指标。</p>;
  }
  return <Chart option={option} height={rows.length * 30 + 24} />;
}

export function StatusBars({ summary }: { summary: MetricSummary[] }) {
  const rows = useMemo(() => [...summary].reverse(), [summary]);
  const option = useMemo<echarts.EChartsOption>(
    () => ({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: TEXT, fontSize: 11 } },
      grid: { left: 8, right: 12, top: 28, bottom: 8, containLabel: true },
      xAxis: { type: "value", show: false, max: "dataMax" },
      yAxis: {
        type: "category",
        data: rows.map((item) => item.title),
        axisLabel: { color: TEXT, fontSize: 11 },
        axisLine: { lineStyle: { color: LINE } },
        axisTick: { show: false },
      },
      series: STATUS_SERIES.filter((series) => rows.some((item) => Number(item[series.key]) > 0)).map(
        (series) => ({
          type: "bar",
          name: series.name,
          stack: "all",
          barMaxWidth: 14,
          itemStyle: { color: series.color },
          data: rows.map((item) => Number(item[series.key]) || null),
        }),
      ),
    }),
    [rows],
  );
  if (rows.length === 0) {
    return null;
  }
  return <Chart option={option} height={rows.length * 26 + 44} />;
}

function Chart({
  option,
  height,
  onClick,
}: {
  option: echarts.EChartsOption;
  height: number;
  onClick?: (params: echarts.ECElementEvent) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const clickRef = useRef(onClick);
  clickRef.current = onClick;
  useEffect(() => {
    const node = ref.current;
    if (!node) {
      return;
    }
    const chart = echarts.init(node);
    chartRef.current = chart;
    chart.on("click", (params) => clickRef.current?.(params));
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);
  useEffect(() => {
    chartRef.current?.setOption(option, true);
    chartRef.current?.resize();
  }, [option, height]);
  return <div ref={ref} className="report-chart" style={{ height, cursor: onClick ? "pointer" : undefined }} />;
}

function barColor(value: number): string {
  if (value >= 0.8) return SCALE[2];
  if (value >= 0.5) return "#c9a227";
  return SCALE[0];
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);
}
