import * as echarts from "echarts";
import { useEffect, useRef } from "react";

const TEXT = "#6f675f";
const LINE = "#e6dfd4";
const INK = "#1c1917";
const ACCENT = "#9a3412";

const radarOption: echarts.EChartsOption = {
  color: [ACCENT],
  tooltip: { trigger: "item", confine: true },
  radar: {
    radius: "62%",
    center: ["50%", "56%"],
    indicator: [
      { name: "忠实", max: 100 },
      { name: "相关", max: 100 },
      { name: "工具", max: 100 },
      { name: "终态", max: 100 },
      { name: "轨迹", max: 100 },
    ],
    axisName: { color: TEXT, fontSize: 11 },
    splitLine: { lineStyle: { color: LINE } },
    splitArea: { areaStyle: { color: ["#fffcf7", "#f6f0e6"] } },
    axisLine: { lineStyle: { color: LINE } },
  },
  series: [
    {
      type: "radar",
      symbolSize: 5,
      data: [
        {
          value: [82, 74, 68, 88, 71],
          name: "效果示意",
          areaStyle: { color: "rgba(154, 52, 18, 0.16)" },
          lineStyle: { color: ACCENT, width: 1.5 },
          itemStyle: { color: ACCENT },
        },
      ],
    },
  ],
};

const barOption: echarts.EChartsOption = {
  color: [INK, "#c4a484"],
  tooltip: { trigger: "axis", confine: true },
  legend: { top: 0, right: 0, itemWidth: 10, itemHeight: 8, textStyle: { color: TEXT, fontSize: 11 } },
  grid: { left: 36, right: 8, top: 28, bottom: 22 },
  xAxis: {
    type: "category",
    data: ["忠实", "相关", "工具", "终态"],
    axisLabel: { color: TEXT, fontSize: 11 },
    axisLine: { lineStyle: { color: LINE } },
    axisTick: { show: false },
  },
  yAxis: {
    type: "value",
    max: 100,
    splitNumber: 4,
    axisLabel: { color: TEXT, fontSize: 11 },
    splitLine: { lineStyle: { color: LINE } },
  },
  series: [
    { type: "bar", name: "方案甲", barWidth: 10, data: [78, 70, 64, 86], itemStyle: { borderRadius: [3, 3, 0, 0] } },
    { type: "bar", name: "方案乙", barWidth: 10, data: [71, 76, 80, 74], itemStyle: { borderRadius: [3, 3, 0, 0] } },
  ],
};

const lineOption: echarts.EChartsOption = {
  color: [ACCENT],
  tooltip: { trigger: "axis", confine: true },
  grid: { left: 36, right: 12, top: 16, bottom: 22 },
  xAxis: {
    type: "category",
    data: ["样例1", "样例2", "样例3", "样例4", "样例5"],
    axisLabel: { color: TEXT, fontSize: 11 },
    axisLine: { lineStyle: { color: LINE } },
    axisTick: { show: false },
  },
  yAxis: {
    type: "value",
    min: 40,
    max: 100,
    splitNumber: 3,
    axisLabel: { color: TEXT, fontSize: 11 },
    splitLine: { lineStyle: { color: LINE } },
  },
  series: [
    {
      type: "line",
      name: "效果示意",
      smooth: true,
      symbolSize: 6,
      data: [62, 70, 66, 81, 77],
      areaStyle: { color: "rgba(154, 52, 18, 0.12)" },
      lineStyle: { width: 2 },
    },
  ],
};

function ChartFrame({ caption, option }: { caption: string; option: echarts.EChartsOption }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = ref.current;
    if (!node) {
      return;
    }
    const chart = echarts.init(node);
    chart.setOption(option);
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

export function CapabilityCharts() {
  return (
    <div className="effect-charts">
      <ChartFrame caption="能力覆盖" option={radarOption} />
      <ChartFrame caption="方案对比" option={barOption} />
      <ChartFrame caption="样例走势" option={lineOption} />
    </div>
  );
}
