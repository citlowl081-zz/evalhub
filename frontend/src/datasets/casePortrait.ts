import { asRecord, text } from "../lib/display";

export type CaseField = {
  label: string;
  value: string;
};

export type CasePortrait = {
  caseKey: string;
  caseType: string;
  query: string;
  fields: CaseField[];
  attachment: { filename: string; attached: boolean } | null;
  evaluationFields: string[];
};

export function casePortrait(row: Record<string, unknown>): CasePortrait {
  const input = asRecord(row.targetInput) ?? {};
  const options = asRecord(input.options) ?? {};
  const report = asRecord(options.auditReport);
  const fields = Object.entries(options)
    .filter(([key]) => key !== "auditReport")
    .map(([key, value]) => ({ label: key, value: briefValue(value) }));
  const names = Array.isArray(row.evaluationFieldNames) ? row.evaluationFieldNames : [];
  return {
    caseKey: text(row.caseKey) || "未命名用例",
    caseType: text(row.caseType) || "未声明",
    query: text(input.query),
    fields,
    attachment: report
      ? {
          filename: text(report.filename) || "未命名文件",
          attached: report.attached === true || Boolean(text(report.sha256)),
        }
      : null,
    evaluationFields: names.map((item) => text(item)).filter(Boolean),
  };
}

export function portraitSummary(items: CasePortrait[]): {
  types: string[];
  evaluationFields: string[];
  attachments: number;
} {
  return {
    types: unique(items.map((item) => item.caseType)),
    evaluationFields: unique(items.flatMap((item) => item.evaluationFields)),
    attachments: items.filter((item) => item.attachment?.attached).length,
  };
}

function unique(values: string[]): string[] {
  return [...new Set(values.filter(Boolean))];
}

function briefValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "空";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.map((item) => briefValue(item)).join("、");
  }
  const record = asRecord(value);
  if (!record) {
    return "未展示";
  }
  const visible = Object.entries(record).filter(([key]) => key !== "contentBase64");
  const flat = visible.every(([, item]) => ["string", "number", "boolean"].includes(typeof item));
  if (visible.length > 0 && visible.length <= 4 && flat) {
    return visible.map(([key, item]) => `${key}: ${String(item)}`).join("；");
  }
  return `${visible.length} 个字段`;
}
