import { Button, Form, Input, Modal } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { toSecretRef } from "../models/vendors";
import { prepareEndpoint } from "./connectFlow";

export function CustomsConnect({
  token,
  projectId,
  open,
  onClose,
  onConnected,
  onError,
}: {
  token: string;
  projectId: string;
  open: boolean;
  onClose: () => void;
  onConnected: (message: string) => void;
  onError: (message: string) => void;
}) {
  const [busy, setBusy] = useState(false);

  return (
    <Modal title="连接海关后台" open={open} onCancel={onClose} footer={null} destroyOnClose>
      <p className="muted">
        每条用例会登录、新建一个会话，再读完这次运行日志。发给后台的只有问题文本，参考答案留在数据集里。账号和密码填环境变量名，Worker 里要已经有这两个变量。
      </p>
      <Form
        layout="vertical"
        initialValues={{
          name: "海关智能体",
          gateway: "http://127.0.0.1:8888",
          usernameEnv: "CUSTOMS_USERNAME",
          passwordEnv: "CUSTOMS_PASSWORD",
        }}
        onFinish={async (values: {
          name: string;
          gateway: string;
          usernameEnv: string;
          passwordEnv: string;
        }) => {
          const username = toSecretRef(values.usernameEnv);
          const password = toSecretRef(values.passwordEnv);
          if ("error" in username) {
            onError(username.error);
            return;
          }
          if ("error" in password) {
            onError(password.error);
            return;
          }
          let gateway: string;
          let hostname: string;
          let privateNetwork: boolean;
          try {
            const prepared = prepareEndpoint(values.gateway);
            const url = new URL(prepared.endpoint);
            gateway = url.origin;
            hostname = url.hostname;
            privateNetwork = prepared.privateNetwork;
          } catch {
            onError("后台地址不是有效的 URL");
            return;
          }
          setBusy(true);
          try {
            const target = await api.createTarget(token, projectId, {
              name: values.name.trim(),
              targetType: "AGENT",
            });
            await api.createTargetVersion(token, projectId, String(target.id), {
              adapterName: "customs-gateway",
              adapterConfig: {
                gateway_url: gateway,
                username_secret_ref: username.secretRef,
                password_secret_ref: password.secretRef,
                allowed_hosts: [hostname],
                allow_private_networks: privateNetwork,
                agent_execution_mode: "TEST",
              },
              capabilities: ["TOOLS", "TRACE"],
              publish: true,
            });
            onConnected(`已连接 ${values.name.trim()}。到数据集页可以把整份数据送去跑。`);
            onClose();
          } catch (caught) {
            onError(caught instanceof Error ? caught.message : "连接海关后台失败");
          } finally {
            setBusy(false);
          }
        }}
      >
        <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
          <Input />
        </Form.Item>
        <Form.Item name="gateway" label="后台地址" rules={[{ required: true, message: "请填写后台地址" }]}>
          <Input placeholder="http://127.0.0.1:8888" />
        </Form.Item>
        <Form.Item name="usernameEnv" label="账号环境变量" rules={[{ required: true, message: "请填写环境变量名" }]}>
          <Input />
        </Form.Item>
        <Form.Item name="passwordEnv" label="密码环境变量" rules={[{ required: true, message: "请填写环境变量名" }]}>
          <Input />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>
          连接
        </Button>
      </Form>
    </Modal>
  );
}
