import { describe, expect, it } from "vitest";
import { casePortrait, portraitSummary } from "./casePortrait";

describe("casePortrait", () => {
  it("shows input fields and expected names without file bytes or gold values", () => {
    const portrait = casePortrait({
      caseKey: "lq-resin",
      caseType: "AGENT",
      evaluationFieldNames: ["finance", "profile"],
      targetInput: {
        query: "向韩国关联方销售树脂",
        options: {
          companyName: "青岛澜桥新材料有限公司",
          businessTypes: ["制造（代工）"],
          auditReport: { filename: "报告.pdf", sha256: "abc", contentBase64: "AAAA", attached: true },
        },
      },
    });

    expect(portrait.query).toBe("向韩国关联方销售树脂");
    expect(portrait.fields.map((field) => field.label)).toEqual(["companyName", "businessTypes"]);
    expect(portrait.attachment).toEqual({ filename: "报告.pdf", attached: true });
    expect(JSON.stringify(portrait)).not.toContain("AAAA");
    expect(JSON.stringify(portrait)).not.toContain("operating_revenue");
    expect(portraitSummary([portrait])).toEqual({
      types: ["AGENT"],
      evaluationFields: ["finance", "profile"],
      attachments: 1,
    });
  });
});
