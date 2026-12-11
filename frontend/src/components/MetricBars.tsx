import * as echarts from "echarts";
import { useEffect, useRef } from "react";

export function MetricBars({
  items,
}: {
  items: { name: string; value: number | null }[];
}) {
  const ref = useRef<HTMLDivElement>(null);
  const plottable = items.filter((item): item is { name: string; value: number } => item.value !== null);
  const signature = JSON.stringify(plottable);

  useEffect(() => {
    if (!ref.current || plottable.length === 0) {
      return;
    }
    const chart = echarts.init(ref.current);
    chart.setOption({
      grid: { left: 148, right: 16, top: 12, bottom: 24 },
      tooltip: { trigger: "axis" },
      xAxis: { type: "value", min: 0 },
      yAxis: { type: "category", data: plottable.map((item) => item.name) },
      series: [
        {
          type: "bar",
          data: plottable.map((item) => item.value),
          itemStyle: { color: "#0f6e6b" },
        },
      ],
    });
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [plottable, signature]);

  if (plottable.length === 0) {
    return <p>没有可绘制的数值指标。缺失和不适用不会被画成 0。</p>;
  }
  return <div ref={ref} style={{ height: Math.max(180, plottable.length * 32) }} />;
}
