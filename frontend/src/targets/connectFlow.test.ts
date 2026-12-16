import { describe, expect, it } from "vitest";
import {
  connectionSummary,
  emptyDraft,
  formProblems,
  prepareEndpoint,
  registrationFromDraft,
  targetFace,
  targetTypeLabel,
} from "./connectFlow";

describe("connect flow", () => {
  it("describes a registered system without its config", () => {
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
      method: "账号登录",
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

  it("registers any account-login system from the same form", () => {
    const draft = {
      ...emptyDraft(),
      name: "电气系统",
      endpoint: "http://127.0.0.1:9000",
      usernameEnv: "POWER_USERNAME",
      passwordEnv: "POWER_PASSWORD",
    };
    const registration = registrationFromDraft(draft);
    expect(registration).toMatchObject({
      name: "电气系统",
      targetType: "AGENT",
      adapterName: "customs-gateway",
      capabilities: ["TOOLS", "TRACE"],
      adapterConfig: {
        gateway_url: "http://host.docker.internal:9000",
        username_secret_ref: "env://POWER_USERNAME",
        password_secret_ref: "env://POWER_PASSWORD",
        allowed_hosts: ["host.docker.internal"],
        allow_private_networks: true,
        agent_execution_mode: "TEST",
      },
    });
    expect(JSON.stringify(registration.adapterConfig)).not.toContain("expected");
    expect(prepareEndpoint(draft.endpoint).note).toContain("EVALHUB_ALLOWED_TARGET_HOSTS");
    expect(formProblems({ ...draft, usernameEnv: "", passwordEnv: "sk-live-secret" }).join(" ")).toContain(
      "请填写账号环境变量名",
    );
    expect(formProblems({ ...draft, passwordEnv: "sk-live-secret" }).join(" ")).toContain("不要把密钥本身写进页面");
  });
});
