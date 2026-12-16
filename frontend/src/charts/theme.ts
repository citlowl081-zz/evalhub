export const CHART_TEXT = "#64748b";
export const CHART_LINE = "#e8eef6";
export const CHART_FONT = '"Segoe UI", "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", sans-serif';

export const SCORE_SCALE = ["#be123c", "#fb7185", "#fbbf24", "#2dd4bf", "#0f766e"];

export function chartTooltip(extra: Record<string, unknown> = {}) {
  return {
    confine: true,
    backgroundColor: "rgba(15, 23, 42, 0.94)",
    borderWidth: 0,
    padding: [10, 12],
    textStyle: { color: "#f8fafc", fontSize: 12, fontFamily: CHART_FONT },
    extraCssText: "border-radius:12px;box-shadow:0 16px 40px rgba(15,23,42,.22);",
    ...extra,
  };
}

export function scoreColor(value: number): string {
  if (value >= 0.85) return "#0f766e";
  if (value >= 0.65) return "#0d9488";
  if (value >= 0.45) return "#d97706";
  if (value >= 0.25) return "#e11d48";
  return "#be123c";
}

export function fade(hex: string, alpha: number): string {
  const value = hex.replace("#", "");
  const red = Number.parseInt(value.slice(0, 2), 16);
  const green = Number.parseInt(value.slice(2, 4), 16);
  const blue = Number.parseInt(value.slice(4, 6), 16);
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
}

export function horizontalFill(color: string) {
  return {
    type: "linear" as const,
    x: 0,
    y: 0,
    x2: 1,
    y2: 0,
    colorStops: [
      { offset: 0, color: fade(color, 0.28) },
      { offset: 1, color },
    ],
  };
}

export function verticalFill(color: string) {
  return {
    type: "linear" as const,
    x: 0,
    y: 0,
    x2: 0,
    y2: 1,
    colorStops: [
      { offset: 0, color },
      { offset: 1, color: fade(color, 0.62) },
    ],
  };
}
