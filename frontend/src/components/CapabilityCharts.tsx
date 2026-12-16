import * as echarts from "echarts";
import { useEffect, useMemo, useRef } from "react";
import type { JsonRecord } from "../api/client";
import { countBars, recentScores, type CountBar, type ScorePoint } from "../overview/boardCharts";

const TEXT = "#64748b";
const LINE = "#e2e8f0";
const INK = "#334155";
const ACCENT = "#2563eb";

const STATUS_COLOR: Record<string, string> = {
  QUEUED: "#94a3b8",
  RUNNING: "#2563eb",
  COMPLETED: "#16a34a",
  COMPLETED_WITH_ERRORS: "#d97706",
  INCOMPLETE: "#d97706",
  FAILED: "#dc2626",
  CANCELLED: "#cbd5e1",
};

const STATUS_LABEL: Record<string, string> = {
  QUEUED: "排队中",
  RUNNING: "运行中",
  COMPLETED: "已完成",
  COMPLETED_WITH_ERRORS: "评测不完整",
  INCOMPLETE: "未完成",
  FAILED: "失败",
  CANCELLED: "已取消",
};

const LANE_LABEL: Record<string, string> = {
  AGENT: "Agent",
  RAG: "RAG",
  LLM: "通用 LLM",
  OTHER: "未分类",
};

export function CapabilityCharts({
  rows,
  statusCounts,
  laneCounts,
  onOpen,
  hideLanes = false,
}: {
  rows: JsonRecord[];
  statusCounts: Record<string, number> | undefined;
  laneCounts: Record<string, number> | undefined;
  onOpen: (runId: string) => void;
  hideLanes?: boolean;
}) {
  const scores = useMemo(() => recentScores(rows), [rows]);
  const statuses = useMemo(() => countBars(statusCounts, STATUS_LABEL, [], STATUS_COLOR), [statusCounts]);
  const lanes = useMemo(() => countBars(laneCounts, LANE_LABEL, ["ALL"]), [laneCounts]);
  const scoreOption = useMemo(() => scoreChart(scores), [scores]);
  const statusOption = useMemo(() => barChart(statuses, "次数"), [statuses]);
  const laneOption = useMemo(() => barChart(lanes, "次数"), [lanes]);

  return (
    <div className={hideLanes ? "effect-charts duo" : "effect-charts"}>
      {scores.length === 0 ? (
        <EmptyChart caption="最近分数" detail="还没有提示词分数。没有分数的测评不画进图里，也不当成 0。" />
      ) : (
        <ChartFrame caption="最近分数" option={scoreOption} onOpen={onOpen} ids={scores.map((point) => point.id)} />
      )}
      {statuses.length === 0 ? (
        <EmptyChart caption="状态" detail="还没有测评。" />
      ) : (
        <ChartFrame caption="状态" option={statusOption} />
      )}
      {hideLanes ? null : lanes.length === 0 ? (
        <EmptyChart caption="类别" detail="还没有测评。" />
      ) : (
        <ChartFrame caption="类别" option={laneOption} />
      )}
    </div>
  );
}

function EmptyChart({ caption, detail }: { caption: string; detail: string }) {
  return (
    <figure>
      <figcaption>{caption}</figcaption>
      <p className="muted">{detail}</p>
    </figure>
  );
}

function ChartFrame({
  caption,
  option,
  onOpen,
  ids = [],
}: {
  caption: string;
  option: echarts.EChartsOption;
  onOpen?: (runId: string) => void;
  ids?: string[];
}) {
  const ref = useRef<HTMLDivElement>(null);
  const openRef = useRef(onOpen);
  const idsRef = useRef(ids);
  openRef.current = onOpen;
  idsRef.current = ids;

  useEffect(() => {
    const node = ref.current;
    if (!node) {
      return;
    }
    const chart = echarts.init(node);
    chart.setOption(option);
    chart.on("click", (event) => {
      const id = idsRef.current[event.dataIndex ?? -1];
      if (id) {
        openRef.current?.(id);
      }
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [option]);

  return (
    <figure>
      <figcaption>{caption}</figcaption>
      <div ref={ref} className="effect-plot" />
    </figure>
  );
}

function scoreChart(points: ScorePoint[]): echarts.EChartsOption {
  return {
    color: [ACCENT],
    tooltip: {
      trigger: "axis",
      confine: true,
      formatter: (params) => {
        const row = Array.isArray(params) ? params[0] : params;
        const point = points[row?.dataIndex ?? -1];
        if (!point) {
          return "";
        }
        return `${point.code} ${point.name}<br/>${point.score.toFixed(3)}`;
      },
    },
    grid: { left: 36, right: 12, top: 16, bottom: 22 },
    xAxis: {
      type: "category",
      data: points.map((point) => point.code),
      axisLabel: { color: TEXT, fontSize: 11 },
      axisLine: { lineStyle: { color: LINE } },
      axisTick: { show: false },
    },
    yAxis: {
      type: "value",
      min: 0,
      max: 1,
      splitNumber: 4,
      axisLabel: { color: TEXT, fontSize: 11 },
      splitLine: { lineStyle: { color: LINE } },
    },
    series: [
      {
        type: "line",
        name: "提示词均分",
        smooth: true,
        symbolSize: 7,
        data: points.map((point) => point.score),
        areaStyle: {
          color: {
            type: "linear",
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: "rgba(37, 99, 235, 0.22)" },
              { offset: 1, color: "rgba(37, 99, 235, 0.02)" },
            ],
          },
        },
        lineStyle: { width: 2.5, color: ACCENT },
        itemStyle: { color: ACCENT, borderColor: "#fff", borderWidth: 2 },
      },
    ],
  };
}

function barChart(bars: CountBar[], seriesName: string): echarts.EChartsOption {
  return {
    color: [INK],
    tooltip: { trigger: "axis", confine: true },
    grid: { left: 36, right: 8, top: 16, bottom: 22 },
    xAxis: {
      type: "category",
      data: bars.map((bar) => bar.label),
      axisLabel: { color: TEXT, fontSize: 11 },
      axisLine: { lineStyle: { color: LINE } },
      axisTick: { show: false },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      axisLabel: { color: TEXT, fontSize: 11 },
      splitLine: { lineStyle: { color: LINE } },
    },
    series: [
      {
        type: "bar",
        name: seriesName,
        barMaxWidth: 28,
        data: bars.map((bar) => ({
          value: bar.count,
          itemStyle: { color: bar.color ?? INK, borderRadius: [6, 6, 0, 0] },
        })),
      },
    ],
  };
}
