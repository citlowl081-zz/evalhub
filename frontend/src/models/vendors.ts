export type ModelPurpose = "TARGET" | "JUDGE";

export type VendorId = "openai" | "claude" | "glm" | "qwen" | "custom";

export type VendorModel = {
  id: string;
  label: string;
  purposes: ModelPurpose[];
  contextTokens: number;
  defaultMaxTokens: number;
};

export type VendorPreset = {
  id: VendorId;
  name: string;
  company: string;
  baseUrl: string;
  secretEnv: string;
  summary: string;
  models: VendorModel[];
};

export const MODEL_PURPOSES: { value: ModelPurpose; label: string; summary: string }[] = [
  { value: "TARGET", label: "被测模型", summary: "评测时真正回答问题或执行任务的模型。" },
  { value: "JUDGE", label: "评分模型", summary: "按提示词给回答打分，不代替被测模型作答。" },
];

export function providersByPurpose<T extends { purpose?: unknown }>(rows: T[]): Record<ModelPurpose, T[]> {
  const grouped: Record<ModelPurpose, T[]> = { TARGET: [], JUDGE: [] };
  for (const row of rows) {
    const purpose = String(row.purpose ?? "");
    if (purpose === "TARGET" || purpose === "JUDGE") {
      grouped[purpose].push(row);
    }
  }
  return grouped;
}

const CHAT: ModelPurpose[] = ["TARGET", "JUDGE"];

export const VENDOR_PRESETS: VendorPreset[] = [
  {
    id: "openai",
    name: "OpenAI",
    company: "OpenAI",
    baseUrl: "https://api.openai.com/v1",
    secretEnv: "EVALHUB_OPENAI_API_KEY",
    summary: "官方 Chat Completions。",
    models: [
      { id: "gpt-4.1", label: "GPT-4.1", purposes: CHAT, contextTokens: 1_047_576, defaultMaxTokens: 4096 },
      { id: "gpt-4o", label: "GPT-4o", purposes: CHAT, contextTokens: 128_000, defaultMaxTokens: 4096 },
      { id: "gpt-4o-mini", label: "GPT-4o mini", purposes: CHAT, contextTokens: 128_000, defaultMaxTokens: 2048 },
    ],
  },
  {
    id: "claude",
    name: "Claude",
    company: "Anthropic",
    baseUrl: "https://api.anthropic.com/v1",
    secretEnv: "EVALHUB_ANTHROPIC_API_KEY",
    summary: "使用 Anthropic 的 OpenAI 兼容接口，不是原生 Messages API。",
    models: [
      { id: "claude-sonnet-4-5", label: "Claude Sonnet 4.5", purposes: CHAT, contextTokens: 200_000, defaultMaxTokens: 4096 },
      { id: "claude-opus-4-5", label: "Claude Opus 4.5", purposes: CHAT, contextTokens: 200_000, defaultMaxTokens: 4096 },
      { id: "claude-haiku-4-5", label: "Claude Haiku 4.5", purposes: CHAT, contextTokens: 200_000, defaultMaxTokens: 2048 },
    ],
  },
  {
    id: "glm",
    name: "GLM",
    company: "智谱",
    baseUrl: "https://open.bigmodel.cn/api/paas/v4",
    secretEnv: "EVALHUB_GLM_API_KEY",
    summary: "智谱开放平台的 OpenAI 兼容地址。",
    models: [
      { id: "glm-4-plus", label: "GLM-4 Plus", purposes: CHAT, contextTokens: 128_000, defaultMaxTokens: 4096 },
      { id: "glm-4-flash", label: "GLM-4 Flash", purposes: CHAT, contextTokens: 128_000, defaultMaxTokens: 2048 },
    ],
  },
  {
    id: "qwen",
    name: "Qwen",
    company: "通义",
    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    secretEnv: "EVALHUB_QWEN_API_KEY",
    summary: "阿里云百炼的兼容模式。密钥放在 DashScope 环境变量里。",
    models: [
      { id: "qwen-max", label: "Qwen Max", purposes: CHAT, contextTokens: 32_768, defaultMaxTokens: 2048 },
      { id: "qwen-plus", label: "Qwen Plus", purposes: CHAT, contextTokens: 131_072, defaultMaxTokens: 4096 },
      { id: "qwen-turbo", label: "Qwen Turbo", purposes: CHAT, contextTokens: 131_072, defaultMaxTokens: 2048 },
    ],
  },
  {
    id: "custom",
    name: "自定义",
    company: "OpenAI 兼容",
    baseUrl: "",
    secretEnv: "EVALHUB_MODEL_API_KEY",
    summary: "填写兼容 /chat/completions 的 Base URL。",
    models: [],
  },
];

export function vendorById(id: VendorId): VendorPreset {
  return VENDOR_PRESETS.find((item) => item.id === id) ?? VENDOR_PRESETS[0];
}

export function modelsFor(vendor: VendorPreset, purpose: ModelPurpose): VendorModel[] {
  return vendor.models.filter((item) => item.purposes.includes(purpose));
}

export function formatContext(tokens: number): string {
  if (tokens >= 1_000_000) {
    const millions = tokens / 1_000_000;
    return `${Number.isInteger(millions) ? millions : millions.toFixed(1)}M`;
  }
  if (tokens >= 1000) {
    return `${Math.round(tokens / 1000)}K`;
  }
  return String(tokens);
}

export function toSecretRef(input: string): { secretRef: string } | { error: string } {
  const value = input.trim();
  if (!value) {
    return { error: "请填写密钥环境变量名" };
  }
  if (looksLikeRawKey(value)) {
    return { error: "不要把密钥本身写进页面。请填写环境变量名，例如 EVALHUB_OPENAI_API_KEY" };
  }
  if (value.startsWith("env://") || value.startsWith("secret://")) {
    const name = value.slice(value.indexOf("://") + 3);
    if (!name || looksLikeRawKey(name)) {
      return { error: "密钥引用无效。env:// 后面只写环境变量名" };
    }
    return { secretRef: value };
  }
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(value)) {
    return { error: "环境变量名只能包含字母、数字和下划线" };
  }
  return { secretRef: `env://${value}` };
}

export function providerVersionRequest(input: {
  purpose: ModelPurpose;
  baseUrl: string;
  modelId: string;
  secretRef: string;
  timeoutSeconds: number;
  temperature: number | null;
  maxTokens: number | null;
  maxConcurrency?: number;
  capabilities?: string[];
  extraParams?: Record<string, unknown>;
}): Record<string, unknown> {
  return {
    providerName: "openai-compatible",
    baseUrl: input.baseUrl,
    modelId: input.modelId,
    secretRef: input.secretRef,
    timeoutSeconds: input.timeoutSeconds,
    temperature: input.temperature,
    maxTokens: input.maxTokens,
    maxConcurrency: input.maxConcurrency ?? 2,
    maxRetries: 1,
    allowedHosts: [],
    capabilities:
      input.capabilities ??
      (input.purpose === "JUDGE" ? ["CHAT", "STRUCTURED_OUTPUT"] : ["CHAT"]),
    extraParams: input.extraParams ?? {},
  };
}

export function withChatTemplateThinking(
  extraParams: Record<string, unknown>,
  disabled: boolean,
): Record<string, unknown> {
  const next = { ...extraParams };
  const current = next.chat_template_kwargs;
  const kwargs =
    current !== null && typeof current === "object" && !Array.isArray(current)
      ? { ...(current as Record<string, unknown>) }
      : {};
  if (disabled) {
    kwargs.enable_thinking = false;
  } else {
    delete kwargs.enable_thinking;
  }
  if (Object.keys(kwargs).length > 0) {
    next.chat_template_kwargs = kwargs;
  } else {
    delete next.chat_template_kwargs;
  }
  return next;
}

function looksLikeRawKey(value: string): boolean {
  return /^(sk-|sk-ant-|sk-proj-|ak-|bearer\s)/i.test(value) || value.includes(" ");
}
