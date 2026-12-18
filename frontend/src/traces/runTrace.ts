import type { JsonRecord } from "../api/client";
import { asRecord, text } from "../lib/display";

export type ChainStep = {
  id: string;
  name: string;
  status: string;
};

export function evaluationTitle(run: JsonRecord | null | undefined): string {
  const name = text(asRecord(run?.spec)?.name).trim();
  return name || "未命名测评";
}

export function chainSteps(record: JsonRecord | null | undefined): ChainStep[] {
  const observations = Array.isArray(record?.observations) ? record.observations : [];
  return observations.flatMap((item) => {
    const row = asRecord(item);
    if (!row || text(row.observationType) !== "CHAIN") {
      return [];
    }
    return [
      {
        id: text(row.id) || text(row.name),
        name: text(row.name) || "未命名阶段",
        status: text(row.status) || "OK",
      },
    ];
  });
}

export function sampleChoice(samples: JsonRecord[], pickedId: string): JsonRecord | null {
  if (samples.length === 0) {
    return null;
  }
  const picked = samples.find((row) => text(row.id) === pickedId);
  if (picked) {
    return picked;
  }
  return samples.find((row) => text(row.executionResultId)) ?? samples[0];
}

export function sampleLabel(row: JsonRecord, samples: JsonRecord[]): string {
  const key = text(row.caseKey) || "未命名样本";
  const same = samples.filter((item) => (text(item.caseKey) || "未命名样本") === key).length;
  if (same < 2) {
    return key;
  }
  const index = Number(text(row.trialIndex));
  const turn = Number.isFinite(index) ? index + 1 : 1;
  return `${key} · 第 ${turn} 次`;
}
