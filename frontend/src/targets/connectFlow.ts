import { toSecretRef } from "../models/vendors";

export type SystemKind = "customs" | "electric";

export type ConnectDraft = {
  kind: SystemKind;
  name: string;
  endpoint: string;
  usernameEnv: string;
  passwordEnv: string;
  kbIds: string;
  documentVersion: string;
};

export type TargetRegistration = {
  name: string;
  targetType: string;
  adapterName: string;
  adapterConfig: Record<string, unknown>;
  capabilities: string[];
};

export type PreparedEndpoint = {
  endpoint: string;
  note: string | null;
  privateNetwork: boolean;
};

const LEGACY_TARGET_NAMES: Record<string, string> = {
  "rag-target": "内置示例",
  "agent-target": "内置示例",
  "确定性 bm25 rag": "内置 BM25 示例",
  "advanced-rag-bm25": "内置 BM25 示例",
  "advanced-rag · bm25": "内置 BM25 示例",
  "脚本 agent 确定性 demo": "内置示例",
  "modular rag · 知识库查询": "查询服务",
  "modular rag · mcp skills": "MCP Skills",
  "电气知识库 · 质量管理": "质量管理",
};

export function emptyDraft(kind: SystemKind = "electric"): ConnectDraft {
  return {
    kind,
    name: "",
    endpoint: "",
    usernameEnv: "",
    passwordEnv: "",
    kbIds: "",
    documentVersion: "1",
  };
}

export function draftFromVersion(
  target: Record<string, unknown>,
  version: Record<string, unknown>,
): ConnectDraft {
  const adapter = plain(version.adapterName);
  const config = recordOf(version.adapterConfig) ?? {};
  const kbIds = Array.isArray(config.kb_ids)
    ? config.kb_ids.map((item) => String(item)).filter(Boolean)
    : [];
  return {
    kind: adapter === "customs-gateway" ? "customs" : "electric",
    name: canonicalTargetName(target.name, target.targetType),
    endpoint: plain(config.gateway_url),
    usernameEnv: secretVariable(config.username_secret_ref),
    passwordEnv: secretVariable(config.password_secret_ref),
    kbIds: kbIds.join(", "),
    documentVersion: plain(config.document_version) || "1",
  };
}

export function prepareEndpoint(raw: string): PreparedEndpoint {
  const value = raw.trim();
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return { endpoint: value, note: null, privateNetwork: false };
  }
  const host = url.hostname;
  if (host === "localhost" || host === "127.0.0.1" || host === "[::1]" || host === "::1") {
    url.hostname = "host.docker.internal";
    return {
      endpoint: url.toString(),
      note: "Worker 在 Docker 里访问不到本机 localhost。地址已改为 host.docker.internal。请把该主机名写入 EVALHUB_ALLOWED_TARGET_HOSTS，并设置 EVALHUB_ALLOW_PRIVATE_TARGETS=true 后重建 api 和 worker。",
      privateNetwork: true,
    };
  }
  const privateNetwork = host === "host.docker.internal" || isPrivateHost(host);
  return {
    endpoint: url.toString(),
    note: privateNetwork
      ? "这是内网地址。版本会允许私网，服务器还要设置 EVALHUB_ALLOW_PRIVATE_TARGETS=true，并把主机名写入 EVALHUB_ALLOWED_TARGET_HOSTS。"
      : null,
    privateNetwork,
  };
}

export function formProblems(draft: ConnectDraft): string[] {
  const problems: string[] = [];
  if (!draft.name.trim()) {
    problems.push("请填写名称");
  }
  problems.push(...addressProblems(draft.endpoint));
  const username = requiredSecret(draft.usernameEnv, "请填写账号环境变量名");
  const password = requiredSecret(draft.passwordEnv, "请填写密码环境变量名");
  if (username) {
    problems.push(username);
  }
  if (password) {
    problems.push(password);
  }
  if (draft.kind === "electric") {
    if (!knowledgeBaseIds(draft.kbIds).length) {
      problems.push("请填写知识库 ID");
    }
    if (!draft.documentVersion.trim()) {
      problems.push("请填写文档版本");
    }
  }
  return problems;
}

export function registrationFromDraft(draft: ConnectDraft): TargetRegistration {
  const problems = formProblems(draft);
  if (problems.length > 0) {
    throw new Error(problems[0]);
  }
  const prepared = prepareEndpoint(draft.endpoint);
  const url = new URL(prepared.endpoint);
  const username = toSecretRef(draft.usernameEnv);
  const password = toSecretRef(draft.passwordEnv);
  if ("error" in username) {
    throw new Error(username.error);
  }
  if ("error" in password) {
    throw new Error(password.error);
  }
  const electric = draft.kind === "electric";
  const targetType = electric ? "RAG" : "AGENT";
  return {
    name: canonicalTargetName(draft.name, targetType),
    targetType,
    adapterName: electric ? "electric-kb" : "customs-gateway",
    adapterConfig: {
      gateway_url: url.origin,
      username_secret_ref: username.secretRef,
      password_secret_ref: password.secretRef,
      allowed_hosts: [url.hostname],
      allow_private_networks: prepared.privateNetwork,
      agent_execution_mode: "TEST",
      ...(electric
        ? {
            kb_ids: knowledgeBaseIds(draft.kbIds),
            document_version: draft.documentVersion.trim(),
          }
        : {}),
    },
    capabilities: electric ? ["RETRIEVAL", "TRACE"] : ["TOOLS", "TRACE"],
  };
}

function knowledgeBaseIds(value: string): string[] {
  return [...new Set(value.split(/[\s,，]+/).map((item) => item.trim()).filter(Boolean))];
}

const ADAPTER_METHOD: Record<string, string> = {
  "customs-gateway": "海关账号",
  "electric-kb": "电气知识库",
  "configurable-http": "HTTP 接口",
  "openai-compatible-agent": "OpenAI 兼容",
  "deterministic-bm25-rag": "内置示例",
  "scripted-agent": "内置示例",
  "advanced-rag": "内置示例",
};

const SOURCE_LABEL: Record<string, string> = {
  DETERMINISTIC_TEST_DOUBLE: "测试替身",
  EXTERNAL_UNVALIDATED: "真实模型未验收",
  LIBRARY_ONLY: "Worker 未接入",
};

export function targetTypeLabel(value: unknown): string {
  const key = plain(value);
  if (key === "RAG") {
    return "知识库";
  }
  if (key === "AGENT") {
    return "Agent";
  }
  if (key === "LLM") {
    return "通用 LLM";
  }
  return key || "未记录";
}

export function canonicalTargetName(rawName: unknown, targetType: unknown): string {
  const label = targetTypeLabel(targetType);
  const raw = String(rawName ?? "").trim().replace(/\s+/g, " ");
  const prefix = `${label} · `;
  if (raw.startsWith(prefix)) {
    return raw;
  }
  let business = LEGACY_TARGET_NAMES[raw.toLowerCase()];
  if (business === undefined) {
    const parts = raw.split(/\s*[·|]\s*/).map((part) => part.trim()).filter(Boolean);
    const first = (parts[0] ?? "").toLowerCase();
    business =
      parts.length > 1 && /rag|知识库|agent|智能体|llm|模型/.test(first)
        ? parts.slice(1).join(" · ")
        : raw;
  }
  for (const prefixWord of [label, "知识库", "RAG", "Agent", "智能体", "通用 LLM"]) {
    const folded = business.toLowerCase();
    const token = prefixWord.toLowerCase();
    if (folded === token) {
      business = "";
      break;
    }
    if (folded.startsWith(`${token} · `) || folded.startsWith(`${token} `)) {
      business = business.slice(prefixWord.length).replace(/^\s*(·)?\s*/, "");
      break;
    }
  }
  return `${label} · ${business.trim() || "内置示例"}`;
}

export function targetFace(detail: {
  adapterName?: unknown;
  executionClass?: unknown;
  adapterConfig?: unknown;
} | null): { method: string; address: string; source: string } {
  if (!detail) {
    return { method: "未登记", address: "—", source: "还没有已发布的版本" };
  }
  const adapter = plain(detail.adapterName);
  const config = recordOf(detail.adapterConfig);
  const gateway = plain(config?.gateway_url);
  const endpoint = plain(config?.endpoint);
  let address = "—";
  if (gateway) {
    address = gateway;
  } else if (endpoint) {
    address = endpoint;
  } else if (adapter === "openai-compatible-agent") {
    address = "已绑定的被测模型";
  }
  return {
    method: ADAPTER_METHOD[adapter] ?? (adapter || "未记录"),
    address,
    source: SOURCE_LABEL[plain(detail.executionClass)] ?? "来源未知",
  };
}

function plain(value: unknown): string {
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return "";
}

function recordOf(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

export function connectionSummary(result: {
  status?: unknown;
  httpStatus?: unknown;
  message?: unknown;
  error?: unknown;
}): string {
  const status = String(result.status ?? "");
  const httpStatus =
    result.httpStatus === null || result.httpStatus === undefined || result.httpStatus === ""
      ? ""
      : String(result.httpStatus);
  if (status === "PASSED") {
    const note = textOr(result.message, "");
    if (note) {
      return httpStatus ? `${note}，HTTP ${httpStatus}。` : `${note}。`;
    }
    return httpStatus ? `地址可以连上，HTTP ${httpStatus}。` : "地址可以连上。";
  }
  if (status === "FAILED" && textOr(result.message, "")) {
    return httpStatus ? `${textOr(result.message, "")}，HTTP ${httpStatus}。` : `${textOr(result.message, "")}。`;
  }
  if (status === "NOT_APPLICABLE") {
    return "这个系统没有可测试的 HTTP 地址。";
  }
  if (result.error) {
    return `连不上后台（${String(result.error)}）。`;
  }
  if (httpStatus) {
    return `后台返回 HTTP ${httpStatus}。`;
  }
  return textOr(result.message, "连接失败。");
}

function textOr(value: unknown, fallback: string): string {
  const text = String(value ?? "").trim();
  return text || fallback;
}

function secretVariable(value: unknown): string {
  const reference = plain(value);
  if (reference.startsWith("env://")) {
    return reference.slice("env://".length);
  }
  if (reference.startsWith("secret://")) {
    return reference.slice("secret://".length);
  }
  return reference;
}

function addressProblems(raw: string): string[] {
  const endpoint = raw.trim();
  if (!endpoint) {
    return ["请填写系统地址"];
  }
  let url: URL;
  try {
    url = new URL(endpoint);
  } catch {
    return ["系统地址需要以 http:// 或 https:// 开头"];
  }
  const problems: string[] = [];
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    problems.push("系统地址只接受 http 或 https");
  }
  if (!url.hostname || url.username || url.password) {
    problems.push("系统地址需要主机名，并且不能把账号密码写在地址里");
  }
  return problems;
}

function requiredSecret(value: string, emptyMessage: string): string | null {
  if (!value.trim()) {
    return emptyMessage;
  }
  const result = toSecretRef(value);
  return "error" in result ? result.error : null;
}

function isPrivateHost(host: string): boolean {
  if (host.endsWith(".local")) {
    return true;
  }
  const parts = host.split(".").map((item) => Number(item));
  if (parts.length !== 4 || parts.some((item) => !Number.isInteger(item) || item < 0 || item > 255)) {
    return false;
  }
  const [first, second] = parts;
  return first === 10 || (first === 172 && second >= 16 && second <= 31) || (first === 192 && second === 168);
}
