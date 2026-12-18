import { notification as staticNotification } from "antd";

type ToastApi = Pick<typeof staticNotification, "success" | "error">;

let current: ToastApi = staticNotification;

export function bindToast(instance: ToastApi) {
  current = instance;
}

export function toast(text: string, tone: "ok" | "bad" = "ok") {
  const open = tone === "bad" ? current.error : current.success;
  open({
    message: text,
    placement: "bottomRight",
    duration: 3,
    className: "corner-note",
  });
}
