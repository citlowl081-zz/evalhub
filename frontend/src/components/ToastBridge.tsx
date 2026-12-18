import { App } from "antd";
import { useEffect } from "react";
import { bindToast } from "../lib/toast";

export function ToastBridge() {
  const { notification } = App.useApp();
  useEffect(() => {
    bindToast(notification);
  }, [notification]);
  return null;
}
