import { describe, expect, it } from "vitest";
import {
  formatContext,
  modelsFor,
  providersByPurpose,
  providerVersionRequest,
  toSecretRef,
  vendorById,
  withChatTemplateThinking,
} from "./vendors";

describe("vendor model presets", () => {
  it("points each company at its OpenAI-compatible base URL", () => {
    expect(vendorById("openai").baseUrl).toBe("https://api.openai.com/v1");
    expect(vendorById("claude").baseUrl).toBe("https://api.anthropic.com/v1");
    expect(vendorById("glm").baseUrl).toBe("https://open.bigmodel.cn/api/paas/v4");
    expect(vendorById("qwen").baseUrl).toContain("compatible-mode");
  });

  it("offers the same chat models for the system under test and the judge", () => {
    const openai = vendorById("openai").models.map((item) => item.id);
    expect(modelsFor(vendorById("openai"), "TARGET").map((item) => item.id)).toEqual(openai);
    expect(modelsFor(vendorById("openai"), "JUDGE").map((item) => item.id)).toEqual(openai);
    expect(openai).not.toContain("text-embedding-3-small");
  });

  it("formats context windows without sending them as request fields", () => {
    expect(formatContext(128_000)).toBe("128K");
    expect(formatContext(1_047_576)).toBe("1.0M");
    const body = providerVersionRequest({
      purpose: "JUDGE",
      baseUrl: vendorById("qwen").baseUrl,
      modelId: "qwen-plus",
      secretRef: "env://EVALHUB_QWEN_API_KEY",
      timeoutSeconds: 60,
      temperature: 0,
      maxTokens: 1024,
      maxConcurrency: 32,
      extraParams: { chat_template_kwargs: { enable_thinking: false } },
    });
    expect(body.extraParams).toEqual({
      chat_template_kwargs: { enable_thinking: false },
    });
    expect(body).not.toHaveProperty("contextWindow");
    expect(body.capabilities).toEqual(["CHAT", "STRUCTURED_OUTPUT"]);
    expect(body.maxConcurrency).toBe(32);
  });

  it("keeps every model purpose visible even when some categories are empty", () => {
    const grouped = providersByPurpose([
      { purpose: "TARGET", name: "Qwen" },
      { purpose: "TARGET", name: "备用" },
      { purpose: "UNKNOWN", name: "忽略" },
    ]);
    expect(grouped.TARGET.map((item) => item.name)).toEqual(["Qwen", "备用"]);
    expect(grouped.JUDGE).toEqual([]);
    expect(Object.keys(grouped)).toEqual(["TARGET", "JUDGE"]);
  });

  it("turns an environment variable name into a SecretRef and rejects raw keys", () => {
    expect(toSecretRef(" EVALHUB_OPENAI_API_KEY ")).toEqual({ secretRef: "env://EVALHUB_OPENAI_API_KEY" });
    expect(toSecretRef("secret://project/judge")).toEqual({ secretRef: "secret://project/judge" });
    expect(toSecretRef("sk-live-secret")).toEqual({
      error: expect.stringContaining("不要把密钥本身写进页面"),
    });
    const prefixedKey = toSecretRef("env://sk-ant-secret");
    expect("error" in prefixedKey ? prefixedKey.error : "").toContain("无效");
  });

  it("sets and clears the Qwen thinking flag without dropping other request params", () => {
    expect(
      withChatTemplateThinking(
        { max_response_bytes: 1_000_000, chat_template_kwargs: { preserve_thinking: true } },
        true,
      ),
    ).toEqual({
      max_response_bytes: 1_000_000,
      chat_template_kwargs: { preserve_thinking: true, enable_thinking: false },
    });
    expect(
      withChatTemplateThinking(
        {
          max_response_bytes: 1_000_000,
          chat_template_kwargs: { enable_thinking: false },
        },
        false,
      ),
    ).toEqual({ max_response_bytes: 1_000_000 });
  });
});
