import { describe, expect, it } from "vitest";
import { countBars, overviewPulse, recentScores } from "./boardCharts";

describe("overview charts", () => {
  it("plots only scored runs and keeps older ones on the left", () => {
    const points = recentScores([
      { id: "new", pipelineCode: "PL-0003", name: "海关", averageScore: 0.8 },
      { id: "mid", pipelineCode: "PL-0002", name: "海关", averageScore: null },
      { id: "old", pipelineCode: "PL-0001", name: "海关", averageScore: 0.4 },
    ]);
    expect(points.map((point) => point.code)).toEqual(["PL-0001", "PL-0003"]);
    expect(points[0]?.score).toBe(0.4);
  });

  it("skips empty groups and the all-lane total", () => {
    expect(
      countBars({ ALL: 4, AGENT: 3, RAG: 0 }, { AGENT: "Agent", RAG: "RAG" }, ["ALL"]).map(
        (bar) => bar.label,
      ),
    ).toEqual(["Agent"]);
  });

  it("counts saved runs and keeps a missing score empty", () => {
    const pulse = overviewPulse(
      { COMPLETED: 2, FAILED: 1, RUNNING: 1 },
      [
        { id: "new", pipelineCode: "PL-0003", name: "海关", averageScore: null },
        { id: "old", pipelineCode: "PL-0001", name: "海关", averageScore: 0.4 },
      ],
    );
    expect(pulse).toEqual({ total: 4, completed: 2, attention: 1, latestScore: 0.4 });
    expect(overviewPulse({}, []).latestScore).toBeNull();
  });
});