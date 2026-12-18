import { notification } from "antd";
import { describe, expect, it, vi } from "vitest";
import { toast } from "./toast";

vi.mock("antd", () => ({
  notification: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

describe("toast", () => {
  it("shows a short card at the bottom right", () => {
    toast("已删除 脚本 Agent 确定性 Demo");
    expect(notification.success).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "已删除 脚本 Agent 确定性 Demo",
        placement: "bottomRight",
        duration: 3,
      }),
    );
  });

  it("uses the error card for a failed action", () => {
    toast("删除没有完成。", "bad");
    expect(notification.error).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "删除没有完成。",
        placement: "bottomRight",
        duration: 3,
      }),
    );
  });
});
