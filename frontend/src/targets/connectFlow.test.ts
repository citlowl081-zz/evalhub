import { describe, expect, it } from "vitest";
import {
  canonicalTargetName,
  connectionSummary,
  draftFromVersion,
  emptyDraft,
  formProblems,
  prepareEndpoint,
  registrationFromDraft,
  targetFace,
  targetTypeLabel,
} from "./connectFlow";

describe("connect flow", () => {
  it("describes a registered system without its config", () => {
    expect(targetTypeLabel("RAG")).toBe("知识库");
    expect(targetTypeLabel("LLM")).toBe("通用 LLM");
    expect(
      targetFace({
        adapterName: "customs-gateway",
        executionClass: "EXTERNAL_UNVALIDATED",
        adapterConfig: {
          gateway_url: "http://host.docker.internal:8888",
          password_secret_ref: "env://CUSTOMS_PASSWORD",
        },
      }),
    ).toEqual({
      method: "海关账号",
      address: "http://host.docker.internal:8888",
      source: "真实模型未验收",
    });
    expect(targetFace(null)).toEqual({
      method: "未登记",
      address: "—",
      source: "还没有已发布的版本",
    });
  });

  it("states a connection result without dumping the response", () => {
    expect(connectionSummary({ status: "FAILED", httpStatus: 401, message: "登录被拒绝" })).toBe(
      "登录被拒绝，HTTP 401。",
    );
    expect(connectionSummary({ status: "PASSED", httpStatus: 200, message: "账号已登录" })).toBe(
      "账号已登录，HTTP 200。",
    );
    expect(connectionSummary({ status: "FAILED", error: "ConnectError" })).toBe("连不上后台（ConnectError）。");
    expect(connectionSummary({ status: "NOT_APPLICABLE", message: "adapter does not expose an HTTP endpoint" })).toBe(
      "这个系统没有可测试的 HTTP 地址。",
    );
  });

  it("registers the electric knowledge base separately from the customs gateway", () => {
    const draft = {
      ...emptyDraft(),
      kind: "electric" as const,
      name: "电气系统",
      endpoint: "http://127.0.0.1:9000",
      usernameEnv: "ELECTRIC_KB_USERNAME",
      passwordEnv: "ELECTRIC_KB_PASSWORD",
      kbIds: "kb-1, kb-2",
      documentVersion: "1",
    };
    const registration = registrationFromDraft(draft);
    expect(registration).toMatchObject({
      name: "知识库 · 电气系统",
      targetType: "RAG",
      adapterName: "electric-kb",
      capabilities: ["RETRIEVAL", "TRACE"],
      adapterConfig: {
        gateway_url: "http://host.docker.internal:9000",
        username_secret_ref: "env://ELECTRIC_KB_USERNAME",
        password_secret_ref: "env://ELECTRIC_KB_PASSWORD",
        allowed_hosts: ["host.docker.internal"],
        allow_private_networks: true,
        agent_execution_mode: "TEST",
        kb_ids: ["kb-1", "kb-2"],
        document_version: "1",
      },
    });
    expect(JSON.stringify(registration.adapterConfig)).not.toContain("expected");
    expect(prepareEndpoint(draft.endpoint).note).toContain("EVALHUB_ALLOWED_TARGET_HOSTS");
    expect(formProblems({ ...draft, usernameEnv: "", passwordEnv: "sk-live-secret" }).join(" ")).toContain(
      "请填写账号环境变量名",
    );
    expect(formProblems({ ...draft, passwordEnv: "sk-live-secret" }).join(" ")).toContain("不要把密钥本身写进页面");
    expect(formProblems({ ...draft, kbIds: "" }).join(" ")).toContain("请填写知识库 ID");
  });

  it("uses canonical system names instead of adapter labels", () => {
    expect(canonicalTargetName("质量管理", "RAG")).toBe("知识库 · 质量管理");
    expect(canonicalTargetName("Modular RAG · 知识库查询", "RAG")).toBe("知识库 · 查询服务");
    expect(canonicalTargetName("海关后台", "AGENT")).toBe("Agent · 海关后台");
  });

  it("rebuilds an editable draft for publishing a new version", () => {
    const draft = draftFromVersion(
      { name: "知识库 · 质量管理", targetType: "RAG" },
      {
        adapterName: "electric-kb",
        adapterConfig: {
          gateway_url: "http://host.docker.internal:9000",
          username_secret_ref: "env://ELECTRIC_KB_USERNAME",
          password_secret_ref: "env://ELECTRIC_KB_PASSWORD",
          kb_ids: ["kb-1", "kb-2"],
          document_version: "2026.1",
        },
      },
    );
    expect(draft).toMatchObject({
      kind: "electric",
      name: "知识库 · 质量管理",
      endpoint: "http://host.docker.internal:9000",
      usernameEnv: "ELECTRIC_KB_USERNAME",
      passwordEnv: "ELECTRIC_KB_PASSWORD",
      kbIds: "kb-1, kb-2",
      documentVersion: "2026.1",
    });
  });
});
