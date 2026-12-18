import { validationDetails } from "../flows/runModules";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;

  constructor(message: string, status: number, code: string, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export type Page<T> = {
  data: T[];
  pagination: {
    page: number;
    pageSize: number;
    hasMore: boolean;
    total: number;
  };
};

export type JsonRecord = Record<string, unknown>;

type Query = Record<string, string | number | boolean | undefined>;

type RequestOptions = {
  token?: string;
  adminToken?: string;
  signal?: AbortSignal;
  idempotencyKey?: string;
  timeoutMs?: number;
  body?: unknown;
  form?: FormData;
  query?: Query;
};

let unauthorizedHandler: () => void = () => undefined;

export function setUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler;
}

export function apiUrl(path: string, query?: Query): string {
  const base = import.meta.env.VITE_API_BASE_URL ?? "";
  const url = new URL(path, "http://evalhub.local");
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined) {
      url.searchParams.set(key, String(value));
    }
  }
  return `${base}${url.pathname}${url.search}`;
}

export function errorFromResponse(response: Response, payload: unknown): ApiError {
  const body = record(payload);
  const error = record(body?.error);
  const code = typeof error?.code === "string" ? error.code : `HTTP_${response.status}`;
  const baseMessage = typeof error?.message === "string" ? error.message : response.statusText || "request failed";
  const details = validationDetails(error?.details);
  const message = details ? `${baseMessage}：${details}` : baseMessage;
  const requestId = typeof error?.requestId === "string" ? error.requestId : undefined;
  return new ApiError(message, response.status, code, requestId);
}

function record(value: unknown): JsonRecord | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonRecord)
    : null;
}

function withTimeout(signal: AbortSignal | undefined, timeoutMs: number): AbortSignal {
  const timeout = AbortSignal.timeout(timeoutMs);
  if (!signal) {
    return timeout;
  }
  return AbortSignal.any([signal, timeout]);
}

export async function apiRequest<T>(
  method: string,
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers = new Headers();
  if (options.token) {
    headers.set("Authorization", `Bearer ${options.token}`);
  }
  if (options.adminToken) {
    headers.set("X-Admin-Token", options.adminToken);
  }
  if (options.idempotencyKey) {
    headers.set("Idempotency-Key", options.idempotencyKey);
  }
  let body: BodyInit | undefined;
  if (options.form) {
    body = options.form;
  } else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }
  let response: Response;
  try {
    response = await fetch(apiUrl(path, options.query), {
      method,
      headers,
      body,
      signal: withTimeout(options.signal, options.timeoutMs ?? 30000),
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof DOMException && (error.name === "AbortError" || error.name === "TimeoutError")) {
      throw error;
    }
    throw new TypeError("network request failed");
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const apiError = errorFromResponse(response, payload);
    if (apiError.status === 401) {
      unauthorizedHandler();
    }
    throw apiError;
  }
  return payload as T;
}

const projectPath = (projectId: string, suffix = "") => `/api/v1/projects/${projectId}${suffix}`;

export const api = {
  login: (username: string, password: string) =>
    apiRequest<{ token: string; username: string }>("POST", "/api/v1/login", {
      body: { username, password },
    }),
  listWorkspaceProjects: (token: string, signal?: AbortSignal) =>
    apiRequest<{ data: JsonRecord[] }>("GET", "/api/v1/workspace/projects", { token, signal }),
  createWorkspaceProject: (token: string, body: { name: string; category: string }) =>
    apiRequest<{ id: string; name: string; category: string }>("POST", "/api/v1/workspace/projects", {
      token,
      body,
    }),
  createProject: (adminToken: string, name: string) =>
    apiRequest<{ id: string; name: string; token: string }>("POST", "/api/v1/projects", {
      adminToken,
      body: { name },
    }),
  getProject: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId), { token, signal }),
  listDatasets: (token: string, projectId: string, page = 1, signal?: AbortSignal) =>
    apiRequest<Page<JsonRecord>>("GET", projectPath(projectId, "/datasets"), {
      token,
      signal,
      query: { page, pageSize: 100 },
    }),
  createDataset: (token: string, projectId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/datasets"), { token, body }),
  updateDataset: (token: string, projectId: string, datasetId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("PATCH", projectPath(projectId, `/datasets/${datasetId}`), { token, body }),
  deleteDataset: (token: string, projectId: string, datasetId: string) =>
    apiRequest<null>("DELETE", projectPath(projectId, `/datasets/${datasetId}`), { token }),
  datasetStructure: (token: string, projectId: string, versionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/dataset-versions/${versionId}/structure`), {
      token,
      signal,
    }),
  updateCase: (token: string, projectId: string, versionId: string, caseId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>(
      "PATCH",
      projectPath(projectId, `/dataset-versions/${versionId}/cases/${caseId}`),
      { token, body },
    ),
  deleteCase: (token: string, projectId: string, versionId: string, caseId: string) =>
    apiRequest<null>(
      "DELETE",
      projectPath(projectId, `/dataset-versions/${versionId}/cases/${caseId}`),
      { token },
    ),
  importDataset: (token: string, projectId: string, datasetId: string, form: FormData) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/datasets/${datasetId}/versions/import`), {
      token,
      form,
      timeoutMs: 60000,
    }),
  listVersions: (token: string, projectId: string, kind: string, id: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, `/${kind}/${id}/versions`), { token, signal }),
  publishDataset: (token: string, projectId: string, datasetId: string, versionId: string) =>
    apiRequest<JsonRecord>(
      "POST",
      projectPath(projectId, `/datasets/${datasetId}/versions/${versionId}/publish`),
      { token },
    ),
  unfreezeDataset: (token: string, projectId: string, datasetId: string, versionId: string) =>
    apiRequest<JsonRecord>(
      "POST",
      projectPath(projectId, `/datasets/${datasetId}/versions/${versionId}/unfreeze`),
      { token },
    ),
  addDatasetCase: (token: string, projectId: string, datasetId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/datasets/${datasetId}/cases`), { token, body }),
  getDatasetVersion: (token: string, projectId: string, versionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/dataset-versions/${versionId}`), {
      token,
      signal,
    }),
  listCases: (
    token: string,
    projectId: string,
    versionId: string,
    page: number,
    signal?: AbortSignal,
  ) =>
    apiRequest<Page<JsonRecord>>(
      "GET",
      projectPath(projectId, `/dataset-versions/${versionId}/cases`),
      { token, signal, query: { page, pageSize: 20 } },
    ),
  evaluationView: (token: string, projectId: string, versionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>(
      "GET",
      projectPath(projectId, `/dataset-versions/${versionId}/evaluation-view`),
      { token, signal },
    ),
  listTargets: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/targets"), { token, signal }),
  deleteTarget: (token: string, projectId: string, targetId: string) =>
    apiRequest<null>("DELETE", projectPath(projectId, `/targets/${targetId}`), { token }),
  createTarget: (token: string, projectId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/targets"), { token, body }),
  createTargetVersion: (token: string, projectId: string, targetId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/targets/${targetId}/versions`), {
      token,
      body,
    }),
  getTargetVersion: (token: string, projectId: string, versionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/target-versions/${versionId}`), {
      token,
      signal,
    }),
  electricKnowledge: (token:string,projectId:string,body:JsonRecord) =>
    apiRequest<JsonRecord>('POST',projectPath(projectId,'/electric-knowledge'),{token,body}),
  previewKnowledge: (token:string,projectId:string,version:string,query:string) =>
    apiRequest<JsonRecord>('POST',projectPath(projectId,`/target-versions/${version}/retrieval-preview`),{token,body:{query}}),
  testTarget: (token: string, projectId: string, targetId: string, versionId: string) =>
    apiRequest<JsonRecord>(
      "POST",
      projectPath(projectId, `/targets/${targetId}/versions/${versionId}/connection-tests`),
      { token },
    ),
  listBenchmarks: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/benchmarks"), { token, signal }),
  createBenchmark: (token: string, projectId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/benchmarks"), { token, body }),
  createBenchmarkVersion: (token: string, projectId: string, benchmarkId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/benchmarks/${benchmarkId}/versions`), {
      token,
      body,
    }),
  getBenchmarkVersion: (token: string, projectId: string, versionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/benchmark-versions/${versionId}`), {
      token,
      signal,
    }),
  listEvaluators: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/evaluators"), { token, signal }),
  listModelProviders: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/model-providers"), { token, signal }),
  createModelProvider: (token: string, projectId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/model-providers"), { token, body }),
  createModelProviderVersion: (token: string, projectId: string, providerId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/model-providers/${providerId}/versions`), {
      token,
      body,
    }),
  updateModelProvider: (token: string, projectId: string, providerId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("PATCH", projectPath(projectId, `/model-providers/${providerId}`), { token, body }),
  activateModelProvider: (token: string, projectId: string, providerId: string) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/model-providers/${providerId}/activation`), { token }),
  deleteModelProvider: (token: string, projectId: string, providerId: string) =>
    apiRequest<null>("DELETE", projectPath(projectId, `/model-providers/${providerId}`), { token }),
  listEvaluationStandards: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/evaluation-standards"), { token, signal }),
  createEvaluationStandard: (token: string, projectId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/evaluation-standards"), { token, body }),
  updateEvaluationStandard: (token: string, projectId: string, standardId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("PATCH", projectPath(projectId, `/evaluation-standards/${standardId}`), {
      token,
      body,
    }),
  deleteEvaluationStandard: (token: string, projectId: string, standardId: string) =>
    apiRequest<null>("DELETE", projectPath(projectId, `/evaluation-standards/${standardId}`), { token }),
  getModelProviderVersion: (token: string, projectId: string, versionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/model-provider-versions/${versionId}`), {
      token,
      signal,
    }),
  testModelProvider: (token: string, projectId: string, versionId: string) =>
    apiRequest<JsonRecord>(
      "POST",
      projectPath(projectId, `/model-providers/versions/${versionId}/connection-tests`),
      { token, timeoutMs: 60000 },
    ),
  listJudgeConfigs: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/judge-configs"), { token, signal }),
  createJudgeConfig: (token: string, projectId: string, body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/judge-configs"), { token, body }),
  testJudge: (token: string, projectId: string, configId: string) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/judge-configs/${configId}/connection-tests`), {
      token,
      timeoutMs: 60000,
    }),
  checkCompatibility: (token: string, projectId: string, mode: "rag" | "agent", body: JsonRecord) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/${mode}/compatibility-checks`), {
      token,
      body,
    }),
  bootstrap: (token: string, projectId: string, kind: "rag" | "rag_demo" | "agent" | "agent_demo") =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/workspace/bootstrap"), {
      token,
      body: { kind },
      timeoutMs: 60000,
    }),
  createRun: (token: string, projectId: string, body: JsonRecord, idempotencyKey: string) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, "/runs"), {
      token,
      body,
      idempotencyKey,
    }),
  listTaskFlows: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<{ data: JsonRecord[] }>("GET", projectPath(projectId, "/task-flows"), { token, signal }),
  listRuns: (
    token: string,
    projectId: string,
    query: Query,
    signal?: AbortSignal,
  ) =>
    apiRequest<Page<JsonRecord>>("GET", projectPath(projectId, "/runs"), { token, signal, query }),
  runBoard: (token: string, projectId: string, query: Query, signal?: AbortSignal) =>
    apiRequest<Page<JsonRecord> & { laneCounts: Record<string, number>; statusCounts: Record<string, number> }>(
      "GET",
      projectPath(projectId, "/runs/board"),
      { token, signal, query },
    ),
  getRun: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}`), { token, signal }),
  progress: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}/progress`), { token, signal }),
  cancelRun: (token: string, projectId: string, runId: string) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/runs/${runId}/cancel`), { token }),
  deleteRun: (token: string, projectId: string, runId: string) =>
    apiRequest<null>("DELETE", projectPath(projectId, `/runs/${runId}`), { token }),
  listTrials: (
    token: string,
    projectId: string,
    runId: string,
    page: number,
    signal?: AbortSignal,
    pageSize = 20,
  ) =>
    apiRequest<Page<JsonRecord>>("GET", projectPath(projectId, `/runs/${runId}/trials`), {
      token,
      signal,
      query: { page, pageSize },
    }),
  getExecution: (token: string, projectId: string, executionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/execution-results/${executionId}`), {
      token,
      signal,
    }),
  listTraceRecords: (
    token: string,
    projectId: string,
    query: Query,
    signal?: AbortSignal,
  ) =>
    apiRequest<Page<JsonRecord>>("GET", projectPath(projectId, "/traces"), { token, signal, query }),
  getTraceRecord: (token: string, projectId: string, traceId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/traces/${traceId}`), { token, signal }),
  agentTrace: (
    token: string,
    projectId: string,
    runId: string,
    executionId: string,
    signal?: AbortSignal,
  ) =>
    apiRequest<JsonRecord>(
      "GET",
      projectPath(projectId, `/runs/${runId}/execution-results/${executionId}/agent-trace`),
      { token, signal },
    ),
  listBatches: (token: string, projectId: string, executionId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, `/execution-results/${executionId}/batches`), {
      token,
      signal,
    }),
  getBatch: (token: string, projectId: string, batchId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/evaluation-batches/${batchId}`), {
      token,
      signal,
    }),
  rescore: (
    token: string,
    projectId: string,
    runId: string,
    body: JsonRecord,
    idempotencyKey: string,
  ) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/runs/${runId}/rescore`), {
      token,
      body,
      idempotencyKey,
    }),
  judgeScoreRun: (token: string, projectId: string, runId: string, body: JsonRecord, idempotencyKey: string) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/runs/${runId}/judge-scores`), {
      token,
      body,
      idempotencyKey,
    }),
  listJudgeScores: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<{ data: JsonRecord[] }>("GET", projectPath(projectId, `/runs/${runId}/judge-scores`), {
      token,
      signal,
    }),
  report: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}/report`), { token, signal }),
  benchmarkOverview: (token: string, projectId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/benchmarks/overview"), { token, signal }),
  traceAnalysis: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}/trace-analysis`), { token, signal }),
  agentReport: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}/agent-report`), { token, signal }),
  runDiagnosis: (
    token: string,
    projectId: string,
    runId: string,
    baselineRunId?: string,
    signal?: AbortSignal,
  ) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}/diagnosis`), {
      token,
      signal,
      query: baselineRunId ? { baselineRunId } : undefined,
    }),
  analyzeRun: (token: string, projectId: string, runId: string) =>
    apiRequest<JsonRecord>("POST", projectPath(projectId, `/runs/${runId}/analysis`), {
      token,
      body: {},
      timeoutMs: 120000,
    }),
  stability: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, `/runs/${runId}/agent-stability`), {
      token,
      signal,
    }),
  failures: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, `/runs/${runId}/agent-failures`), {
      token,
      signal,
    }),
  attributions: (token: string, projectId: string, runId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, `/runs/${runId}/attributions`), {
      token,
      signal,
    }),
  compareRuns: (token: string, projectId: string, leftRunId: string, rightRunId: string, signal?: AbortSignal) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, "/experiments/compare-runs"), {
      token,
      signal,
      query: { leftRunId, rightRunId },
    }),
  compareBatches: (
    token: string,
    projectId: string,
    leftBatchId: string,
    rightBatchId: string,
    signal?: AbortSignal,
  ) =>
    apiRequest<JsonRecord>("GET", projectPath(projectId, "/experiments/compare-batches"), {
      token,
      signal,
      query: { leftBatchId, rightBatchId },
    }),
  sampleDiff: (
    token: string,
    projectId: string,
    leftBatchId: string,
    rightBatchId: string,
    signal?: AbortSignal,
  ) =>
    apiRequest<JsonRecord[]>("GET", projectPath(projectId, "/experiments/sample-diff"), {
      token,
      signal,
      query: { leftBatchId, rightBatchId },
    }),
};
