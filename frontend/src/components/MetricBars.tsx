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
    if (!ref.current || signature === "[]") {
      return;
    }
    const chart = echarts.init(ref.current);
    const rows = JSON.parse(signature) as { name: string; value: number }[];
    const capped = rows.every((item) => item.value <= 1);
    chart.setOption({
      grid: { left: 8, right: 16, top: 8, bottom: 8, containLabel: true },
      tooltip: { trigger: "axis" },
      xAxis: { type: "value", min: 0, max: capped ? 1 : undefined },
      yAxis: {
        type: "category",
        data: rows.map((item) => item.name),
        axisLabel: { width: 96, overflow: "truncate" },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 14,
          data: rows.map((item) => item.value),
          itemStyle: { color: "#0f6e6b", borderRadius: [0, 3, 3, 0] },
        },
      ],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [signature]);

  if (plottable.length === 0) {
    return <p>没有可绘制的数值指标。缺失和不适用不会被画成 0。</p>;
  }
  return <div ref={ref} style={{ width: "100%", height: Math.max(96, plottable.length * 36 + 28) }} />;
}
