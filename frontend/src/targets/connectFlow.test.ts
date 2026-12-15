import { describe, expect, it } from "vitest";
import {
  applyPreset,
  emptyDraft,
  prepareEndpoint,
  registrationFromDraft,
  stepProblems,
  stepsFor,
} from "./connectFlow";

describe("connect flow", () => {
  it("uses the same five steps for any HTTP project", () => {
    expect(stepsFor("http").map((item) => item.title)).toEqual([
      "选择接法",
      "接口地址",
      "鉴权",
      "字段对照",
      "登记",
    ]);
  });

  it("builds a question mapping and rewrites localhost for the worker", () => {
    const draft = {
      ...emptyDraft(),
      name: "海关智能体",
      endpoint: "http://localhost:3000/api/chat",
      secretEnv: "EVALHUB_AGENT_API_KEY",
    };
    const registration = registrationFromDraft(draft);
    expect(registration.adapterName).toBe("configurable-http");
    expect(registration.adapterConfig).toMatchObject({
      endpoint: "http://host.docker.internal:3000/api/chat",
      method: "POST",
      allow_private_networks: true,
      agent_execution_mode: "TEST",
      secret_ref: "env://EVALHUB_AGENT_API_KEY",
      request_mapping: { message: "query" },
      response_mapping: { answer: "reply" },
    });
    expect(registration.capabilities).toEqual([]);
    expect(prepareEndpoint(draft.endpoint).note).toContain("EVALHUB_ALLOWED_TARGET_HOSTS");
  });

  it("rejects a login page and a pasted key", () => {
    const draft = {
      ...emptyDraft(),
      name: "登录页",
      endpoint: "http://localhost:3000/login",
      secretEnv: "sk-live-secret",
    };
    expect(stepProblems(draft, "endpoint").join(" ")).toContain("登录页");
    expect(stepProblems(draft, "auth").join(" ")).toContain("不要把密钥本身写进页面");
  });

  it("applies the business-field preset without sending expected answers", () => {
    const registration = registrationFromDraft({
      ...applyPreset(emptyDraft(), "fields"),
      name: "可比分析",
      endpoint: "https://agent.example.com/v1/run",
    });
    expect(registration.adapterConfig.request_mapping).toEqual({
      companyName: "options.companyName",
      productDescription: "options.productDescription",
    });
    expect(JSON.stringify(registration.adapterConfig)).not.toContain("expected");
  });

  it("binds an OpenAI-compatible model without inventing an HTTP mapping", () => {
    const registration = registrationFromDraft({
      ...emptyDraft(),
      method: "openai",
      name: "兼容模型",
      providerVersionId: "provider-version-1",
    });
    expect(stepsFor("openai")).toHaveLength(3);
    expect(registration.adapterName).toBe("openai-compatible-agent");
    expect(registration.adapterConfig).toEqual({
      target_provider_version_id: "provider-version-1",
      agent_execution_mode: "TEST",
    });
    expect(registration.capabilities).toEqual(["TOOLS", "TRACE"]);
  });

  it("collects tool and trace capabilities only when those paths are filled", () => {
    const registration = registrationFromDraft({
      ...emptyDraft(),
      name: "白盒",
      endpoint: "https://agent.example.com/run",
      toolCallsPath: "data.toolCalls",
      tracePath: "data.trace",
    });
    expect(registration.capabilities).toEqual(["TOOLS", "TRACE"]);
    expect(registration.adapterConfig.response_mapping).toMatchObject({
      answer: "reply",
      toolCalls: "data.toolCalls",
      trace: "data.trace",
    });
  });
});
