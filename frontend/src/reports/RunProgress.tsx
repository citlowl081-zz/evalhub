import type { JsonRecord } from "../api/client";
import { numberOrNull, text } from "../lib/display";
import { sampleLabel } from "../traces/runTrace";

const TRIAL_STATUS: Record<string, string> = {
  PENDING: "等待",
  RUNNING: "运行中",
  EXECUTED: "已执行",
  EVALUATING: "评分中",
  COMPLETED: "完成",
  COMPLETED_WITH_ERRORS: "有指标出错",
  INCOMPLETE: "评测不完整",
  TARGET_FAILED: "被测系统失败",
  PLATFORM_FAILED: "平台失败",
  CANCELLED: "已取消",
  TIMED_OUT: "超时",
};

const TILES = [
  { key: "completed", label: "完成", tone: "good" },
  { key: "running", label: "运行中", tone: "run" },
  { key: "pending", label: "等待", tone: "" },
  { key: "failed", label: "失败", tone: "bad" },
  { key: "incomplete", label: "不完整", tone: "warn" },
] as const;

export function RunProgress({
  progress,
  samples,
  selectedId,
  onPick,
  detail,
}: {
  progress?: JsonRecord;
  samples: JsonRecord[];
  selectedId?: string;
  onPick?: (trialId: string) => void;
  detail?: string;
}) {
  const total = count(progress, "totalTrials", samples.length);
  const completed = count(progress, "completed", tally(samples, ["COMPLETED", "EXECUTED"]));
  const running = count(progress, "running", tally(samples, ["RUNNING", "EVALUATING"]));
  const pending = count(progress, "pending", tally(samples, ["PENDING"]));
  const failed = count(progress, "failed", tally(samples, ["TARGET_FAILED", "PLATFORM_FAILED", "TIMED_OUT"]));
  const incomplete = count(progress, "incomplete", tally(samples, ["INCOMPLETE", "COMPLETED_WITH_ERRORS"]));
  const finished = completed + failed + incomplete;
  const ratio = total > 0 ? Math.min(100, Math.round((finished / total) * 100)) : 0;
  const numbers: Record<string, number> = { completed, running, pending, failed, incomplete };
  const lead =
    running > 0
      ? `正在跑 ${running} 个样本，其余还在排队。`
      : pending > 0
        ? `${pending} 个样本还在排队，Worker 领到以后会变成运行中。`
        : "样本都已结束，分数和全链路会跟着出现。";

  return (
    <section className="run-progress">
      <header>
        <h2>样本进度</h2>
        <p>{detail ?? `${lead}跑完的样本点开就能看全链路，页面会自己更新。`}</p>
      </header>
      <div className="run-progress-tiles">
        {TILES.map((tile) => (
          <div key={tile.key} className={tile.tone ? `run-progress-tile ${tile.tone}` : "run-progress-tile"}>
            <span>{tile.label}</span>
            <strong>{numbers[tile.key]}</strong>
          </div>
        ))}
      </div>
      <div className="run-progress-meter">
        <div className="run-progress-bar" aria-valuenow={ratio} aria-valuemin={0} aria-valuemax={100}>
          <span style={{ width: `${ratio}%` }} />
        </div>
        <small>{`${finished} / ${total} 已结束`}</small>
      </div>
      <div className="run-progress-list">
        {samples.map((row, index) => {
          const id = text(row.id);
          const status = text(row.status);
          const ready = Boolean(row.executionResultId);
          return (
            <button
              key={id || index}
              type="button"
              className={[
                "run-progress-row",
                tone(status),
                id && id === selectedId ? "is-current" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              onClick={() => onPick?.(id)}
            >
              <em>{index + 1}</em>
              <span>{sampleLabel(row, samples)}</span>
              <b>{ready ? "可看链路" : TRIAL_STATUS[status] ?? (status || "等待")}</b>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function count(progress: JsonRecord | undefined, key: string, fallback: number): number {
  const value = numberOrNull(progress?.[key]);
  return value === null ? fallback : value;
}

function tally(samples: JsonRecord[], statuses: string[]): number {
  return samples.filter((row) => statuses.includes(text(row.status))).length;
}

function tone(status: string): string {
  if (status === "RUNNING" || status === "EVALUATING") return "is-running";
  if (status === "COMPLETED" || status === "EXECUTED") return "is-done";
  if (status === "TARGET_FAILED" || status === "PLATFORM_FAILED" || status === "TIMED_OUT") return "is-bad";
  if (status === "INCOMPLETE" || status === "COMPLETED_WITH_ERRORS") return "is-warn";
  return "is-waiting";
}
