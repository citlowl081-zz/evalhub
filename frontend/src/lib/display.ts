import { ApiError } from "../api/client";

export function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

export function text(value: unknown): string {
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return "";
}

export function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function formatMetric(value: unknown): string {
  const numeric = numberOrNull(value);
  if (numeric === null) {
    return "不适用";
  }
  return numeric.toFixed(3);
}

export function formatOptional(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "未采集";
  }
  return text(value) || "未采集";
}

export const EXECUTION_CLASS_LABEL: Record<string, string> = {
  DETERMINISTIC_TEST_DOUBLE: "确定性测试替身",
  EXTERNAL_UNVALIDATED: "外部调用，真实模型未验收",
  OFFLINE_REPLAY: "检索快照离线回放，不调用在线问答",
  LIBRARY_ONLY: "库实现，Worker 未接入",
  UNKNOWN: "来源未知",
};

export function executionClassLabel(value: unknown): string {
  const key = text(value);
  return EXECUTION_CLASS_LABEL[key] ?? "来源未知";
}

export function reviewStatusLabel(value: unknown): string {
  const status = text(value);
  if (status === "UNREVIEWED_SYNTHETIC") {
    return "UNREVIEWED_SYNTHETIC · 未审核合成数据";
  }
  if (status === "UNREVIEWED_CANDIDATE") {
    return "UNREVIEWED_CANDIDATE · 未审核候选数据";
  }
  if (!status) {
    return "审核状态未声明";
  }
  return status;
}

export function metricStatusLabel(value: unknown): string {
  const labels: Record<string, string> = {
    PASSED: "通过",
    FAILED: "失败",
    NOT_APPLICABLE: "不适用",
    DATA_MISSING: "数据缺失",
    EVALUATOR_ERROR: "评分器错误",
    JUDGE_ERROR: "Judge 错误",
    INFRASTRUCTURE_ERROR: "基础设施错误",
    CANCELLED: "已取消",
  };
  const key = text(value);
  return labels[key] ?? (key || "未采集");
}

export function collectionLabel(collected: unknown, count: number): string {
  if (collected === null || collected === undefined) {
    return "未采集";
  }
  if (collected === true && count === 0) {
    return "已采集，结果为空";
  }
  if (collected === true) {
    return `已采集 ${count} 条`;
  }
  return "采集标记为否";
}

export function errorPresentation(error: unknown): { title: string; detail: string } {
  if (error instanceof ApiError) {
    const titles: Record<number, string> = {
      401: "未登录或项目令牌无效",
      403: "无权访问该项目",
      404: "资源不存在",
      409: "当前状态不允许这个操作",
      422: "请求没有通过校验",
      429: "请求过于频繁",
      500: "服务内部错误",
    };
    const request = error.requestId ? ` · 请求 ${error.requestId}` : "";
    return {
      title: titles[error.status] ?? `请求失败（${error.status}）`,
      detail: `${error.message}${request}`,
    };
  }
  if (error instanceof DOMException && error.name === "TimeoutError") {
    return { title: "请求超时", detail: "评测服务在限定时间内没有返回。" };
  }
  if (error instanceof DOMException && error.name === "AbortError") {
    return { title: "请求已取消", detail: "项目切换或离开页面后，旧请求已停止。" };
  }
  if (error instanceof TypeError) {
    return { title: "网络异常", detail: "无法连接评测服务。" };
  }
  return {
    title: "请求失败",
    detail: error instanceof Error ? error.message : "未知错误",
  };
}

export function isActiveRun(status: unknown): boolean {
  return status === "QUEUED" || status === "RUNNING";
}

export function idempotencyKey(): string {
  return crypto.randomUUID().replaceAll("-", "");
}
