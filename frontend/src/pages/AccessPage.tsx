import { Alert, Button, Form, Input, Space, Typography } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { errorPresentation } from "../lib/display";
import { useSession } from "../session";

export function AccessPage() {
  const navigate = useNavigate();
  const { enter } = useSession();
  const [adminToken, setAdminToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function connect(projectId: string, projectName: string, token: string) {
    await api.getProject(token, projectId);
    enter({ projectId, projectName, token });
    navigate("/");
  }

  return (
    <main style={{ maxWidth: 560, margin: "48px auto", padding: 16 }}>
      <Typography.Title level={3}>进入 EvalHub 项目</Typography.Title>
      <Typography.Paragraph type="secondary">
        管理员令牌只留在这次页面操作中，不会写入浏览器持久化存储。项目令牌保存在当前标签页的 sessionStorage，关闭标签后清除。
      </Typography.Paragraph>
      {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
      <Typography.Title level={5}>已有项目</Typography.Title>
      <Form
        layout="vertical"
        onFinish={async (values: { projectId: string; projectName?: string; token: string }) => {
          setBusy(true);
          setError(null);
          try {
            await connect(values.projectId.trim(), values.projectName?.trim() || values.projectId.trim(), values.token.trim());
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Form.Item name="projectId" label="项目 ID" rules={[{ required: true }]}>
          <Input autoComplete="off" />
        </Form.Item>
        <Form.Item name="projectName" label="项目名称（仅用于本页显示）">
          <Input autoComplete="off" />
        </Form.Item>
        <Form.Item name="token" label="项目令牌" rules={[{ required: true }]}>
          <Input.Password autoComplete="off" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>
          进入项目
        </Button>
      </Form>
      <Typography.Title level={5} style={{ marginTop: 28 }}>
        创建项目
      </Typography.Title>
      <Form
        layout="vertical"
        onFinish={async (values: { name: string }) => {
          setBusy(true);
          setError(null);
          try {
            const created = await api.createProject(adminToken, values.name.trim());
            setAdminToken("");
            await connect(created.id, created.name, created.token);
          } catch (caught) {
            setError(errorPresentation(caught).title + "：" + errorPresentation(caught).detail);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Form.Item label="管理员令牌" required>
          <Input.Password
            autoComplete="off"
            value={adminToken}
            onChange={(event) => setAdminToken(event.target.value)}
          />
        </Form.Item>
        <Form.Item name="name" label="项目名称" rules={[{ required: true }]}>
          <Input />
        </Form.Item>
        <Space>
          <Button htmlType="submit" loading={busy} disabled={adminToken.length === 0}>
            创建并进入
          </Button>
        </Space>
      </Form>
    </main>
  );
}
