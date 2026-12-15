import { toSecretRef } from "../models/vendors";

export type ConnectMethod = "http" | "openai";

export type ConnectStepId = "method" | "endpoint" | "auth" | "mapping" | "confirm";

export type FieldMap = {
  remote: string;
  source: string;
};

export type ConnectDraft = {
  method: ConnectMethod;
  name: string;
  targetType: "AGENT" | "RAG" | "LLM";
  endpoint: string;
  httpMethod: "GET" | "POST" | "PUT" | "PATCH";
  allowPrivateNetworks: boolean;
  secretEnv: string;
  requestMaps: FieldMap[];
  answerPath: string;
  toolCallsPath: string;
  tracePath: string;
  mode: "MOCK" | "TEST" | "SANDBOX";
  providerVersionId: string;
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

const SOURCE_PATH = /^(query|messages|options\.[A-Za-z_][A-Za-z0-9_]*)$/;
const RESPONSE_PATH = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*|\.\d+)*$/;

export const MAPPING_PRESETS: {
  id: string;
  label: string;
  detail: string;
  requestMaps: FieldMap[];
  answerPath: string;
}[] = [
  {
    id: "question",
    label: "一个问题",
    detail: "样本里的问题放进对方的 message，最终回复从 reply 读取。",
    requestMaps: [{ remote: "message", source: "query" }],
    answerPath: "reply",
  },
  {
    id: "fields",
    label: "业务字段",
    detail: "企业名和货物描述来自样本 options。转让定价用例里就是这两个字段。",
    requestMaps: [
      { remote: "companyName", source: "options.companyName" },
      { remote: "productDescription", source: "options.productDescription" },
    ],
    answerPath: "data.reply",
  },
];

export function emptyDraft(): ConnectDraft {
  const preset = MAPPING_PRESETS[0];
  return {
    method: "http",
    name: "",
    targetType: "AGENT",
    endpoint: "",
    httpMethod: "POST",
    allowPrivateNetworks: false,
    secretEnv: "",
    requestMaps: preset.requestMaps.map((item) => ({ ...item })),
    answerPath: preset.answerPath,
    toolCallsPath: "",
    tracePath: "",
    mode: "TEST",
    providerVersionId: "",
  };
}

export function stepsFor(method: ConnectMethod): { id: ConnectStepId; title: string; detail: string }[] {
  if (method === "openai") {
    return [
      { id: "method", title: "选择接法", detail: "对方兼容 OpenAI Chat Completions 时，绑定已经登记的被测模型。" },
      { id: "endpoint", title: "选择被测模型", detail: "模型配置里的被测模型会负责对话。工具只在测试环境执行。" },
      { id: "confirm", title: "登记", detail: "登记后导入数据集，再在创建评测里对齐输入输出。" },
    ];
  }
  return [
    { id: "method", title: "选择接法", detail: "对方一次 POST 就返回 JSON 时，用字段对照接入。" },
    { id: "endpoint", title: "接口地址", detail: "填写返回 JSON 的接口。登录页、先建会话再读流式输出的地址不能直接套。" },
    { id: "auth", title: "鉴权", detail: "需要令牌时只填环境变量名。没有鉴权就留空。" },
    { id: "mapping", title: "字段对照", detail: "左边是对方字段，右边是样本里的路径。标准答案不会发出去。" },
    { id: "confirm", title: "登记", detail: "换下一个项目时仍走这五步，只改地址和字段对照。" },
  ];
}

export function applyPreset(draft: ConnectDraft, presetId: string): ConnectDraft {
  const preset = MAPPING_PRESETS.find((item) => item.id === presetId);
  if (!preset) {
    return draft;
  }
  return {
    ...draft,
    requestMaps: preset.requestMaps.map((item) => ({ ...item })),
    answerPath: preset.answerPath,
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

export function stepProblems(draft: ConnectDraft, step: ConnectStepId): string[] {
  if (step === "method") {
    return [];
  }
  if (draft.method === "openai") {
    if (step === "endpoint" || step === "confirm") {
      return draft.name.trim() && draft.providerVersionId.trim()
        ? []
        : ["请填写名称，并选择一个被测模型"];
    }
    return [];
  }
  if (step === "endpoint" || step === "confirm") {
    const problems = endpointProblems(draft);
    if (step === "endpoint") {
      return problems;
    }
  }
  if (step === "auth" || step === "confirm") {
    const secret = secretProblem(draft.secretEnv);
    if (step === "auth") {
      return secret ? [secret] : [];
    }
  }
  if (step === "mapping" || step === "confirm") {
    const problems = mappingProblems(draft);
    if (step === "mapping") {
      return problems;
    }
  }
  if (step === "confirm") {
    return [...endpointProblems(draft), ...optional(secretProblem(draft.secretEnv)), ...mappingProblems(draft)];
  }
  return [];
}

export function registrationFromDraft(draft: ConnectDraft): TargetRegistration {
  const problems = stepProblems(draft, "confirm");
  if (problems.length > 0) {
    throw new Error(problems[0]);
  }
  if (draft.method === "openai") {
    return {
      name: draft.name.trim(),
      targetType: draft.targetType,
      adapterName: "openai-compatible-agent",
      adapterConfig: {
        target_provider_version_id: draft.providerVersionId.trim(),
        agent_execution_mode: "TEST",
      },
      capabilities: ["TOOLS", "TRACE"],
    };
  }
  const prepared = prepareEndpoint(draft.endpoint);
  const requestMapping: Record<string, string> = {};
  for (const item of draft.requestMaps) {
    const remote = item.remote.trim();
    const source = item.source.trim();
    if (remote && source) {
      requestMapping[remote] = source;
    }
  }
  const responseMapping: Record<string, string> = { answer: draft.answerPath.trim() };
  if (draft.toolCallsPath.trim()) {
    responseMapping.toolCalls = draft.toolCallsPath.trim();
  }
  if (draft.tracePath.trim()) {
    responseMapping.trace = draft.tracePath.trim();
  }
  const secret = draft.secretEnv.trim() ? toSecretRef(draft.secretEnv) : null;
  const adapterConfig: Record<string, unknown> = {
    endpoint: prepared.endpoint,
    method: draft.httpMethod,
    allow_private_networks: draft.allowPrivateNetworks || prepared.privateNetwork,
    agent_execution_mode: draft.mode,
    request_mapping: requestMapping,
    response_mapping: responseMapping,
  };
  if (secret && "secretRef" in secret) {
    adapterConfig.secret_ref = secret.secretRef;
  }
  const capabilities = [
    draft.toolCallsPath.trim() ? "TOOLS" : "",
    draft.tracePath.trim() ? "TRACE" : "",
  ].filter(Boolean);
  return {
    name: draft.name.trim(),
    targetType: draft.targetType,
    adapterName: "configurable-http",
    adapterConfig,
    capabilities,
  };
}

export function serverChecklist(draft: ConnectDraft): string[] {
  if (draft.method === "openai") {
    return [
      "被测模型的主机名要在 EVALHUB_ALLOWED_MODEL_HOSTS 里。",
      "工具调用只在隔离测试环境执行，不会写对方的生产系统。",
      "导入数据集后，创建评测的输入要和该模型能接收的问题或消息一致。",
      "登记成功只表示配置已保存，不是真实模型验收。",
    ];
  }
  const prepared = prepareEndpoint(draft.endpoint);
  let host = "对方主机名";
  try {
    host = new URL(prepared.endpoint).hostname;
  } catch {
    host = "对方主机名";
  }
  const items = [
    `把 ${host} 写入 EVALHUB_ALLOWED_TARGET_HOSTS。版本名单只能收窄，不能自行扩大。`,
    "导入数据集后，到创建评测对齐输入输出。一个问题对应 query，业务字段对应 options 里的字段。",
    "连接测试只对地址发 GET。通过只说明地址能连上，不是这套数据已经跑通。",
  ];
  if (draft.allowPrivateNetworks || prepared.privateNetwork) {
    items.splice(1, 0, "设置 EVALHUB_ALLOW_PRIVATE_TARGETS=true，然后重建 api 和 worker。");
  }
  if (draft.secretEnv.trim()) {
    items.splice(1, 0, "把令牌放进 Worker 的环境变量，不要写进页面。");
  }
  return items;
}

function endpointProblems(draft: ConnectDraft): string[] {
  const problems: string[] = [];
  if (!draft.name.trim()) {
    problems.push("请填写名称");
  }
  const endpoint = draft.endpoint.trim();
  if (!endpoint) {
    problems.push("请填写返回 JSON 的接口地址");
    return problems;
  }
  let url: URL;
  try {
    url = new URL(endpoint);
  } catch {
    problems.push("接口地址需要以 http:// 或 https:// 开头");
    return problems;
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    problems.push("接口地址只接受 http 或 https");
  }
  if (!url.hostname || url.username || url.password) {
    problems.push("接口地址需要主机名，并且不能把账号密码写在地址里");
  }
  if (url.pathname === "/login" || url.pathname.endsWith("/login")) {
    problems.push("这是登录页。请改成一次返回 JSON 的接口，例如对方网络记录里的对话地址");
  }
  return problems;
}

function mappingProblems(draft: ConnectDraft): string[] {
  const problems: string[] = [];
  const seen = new Set<string>();
  const filled = draft.requestMaps.filter((item) => item.remote.trim() || item.source.trim());
  if (filled.length === 0) {
    problems.push("至少对照一个请求字段，样本内容才会发给对方");
  }
  for (const item of filled) {
    const remote = item.remote.trim();
    const source = item.source.trim();
    if (!remote || !source) {
      problems.push("每一行都要同时填写对方字段和样本路径");
      continue;
    }
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(remote)) {
      problems.push(`对方字段 ${remote} 只能是一层名称，例如 message`);
    }
    if (seen.has(remote)) {
      problems.push(`对方字段 ${remote} 重复了`);
    }
    seen.add(remote);
    if (!SOURCE_PATH.test(source)) {
      problems.push(`${source} 不是可发送的样本路径。可用 query、messages 或 options.字段名`);
    }
  }
  const answer = draft.answerPath.trim();
  if (!answer) {
    problems.push("请填写最终回复在对方 JSON 里的路径");
  } else if (!RESPONSE_PATH.test(answer)) {
    problems.push("回复路径形如 reply 或 data.reply");
  }
  for (const [label, path] of [
    ["工具调用", draft.toolCallsPath.trim()],
    ["轨迹", draft.tracePath.trim()],
  ] as const) {
    if (path && !RESPONSE_PATH.test(path)) {
      problems.push(`${label}路径形如 data.toolCalls`);
    }
  }
  return problems;
}

function secretProblem(value: string): string | null {
  if (!value.trim()) {
    return null;
  }
  const result = toSecretRef(value);
  return "error" in result ? result.error : null;
}

function optional(value: string | null): string[] {
  return value ? [value] : [];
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
