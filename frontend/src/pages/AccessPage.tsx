import { Alert, Button, Form, Input } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { errorPresentation } from "../lib/display";
import { useSession } from "../session";

export function AccessPage() {
  const navigate = useNavigate();
  const { enter } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <main className="gate">
      <section className="gate-card">
        <div className="brand-mark">E</div>
        <h1>EvalHub</h1>
        <p>使用用户名和密码进入。登录后先按分类选择项目，再查看项目里的会话记录。</p>
        {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
        <Form
          layout="vertical"
          onFinish={async (values: { username: string; password: string }) => {
            setBusy(true);
            setError(null);
            try {
              const loggedIn = await api.login(values.username.trim(), values.password);
              enter({ username: loggedIn.username, token: loggedIn.token });
              navigate("/projects");
            } catch (caught) {
              const presentation = errorPresentation(caught);
              setError(presentation.detail || presentation.title);
            } finally {
              setBusy(false);
            }
          }}
        >
          <Form.Item name="username" label="用户名" rules={[{ required: true, message: "请输入用户名" }]}>
            <Input autoComplete="username" size="large" />
          </Form.Item>
          <Form.Item name="password" label="密码" rules={[{ required: true, message: "请输入密码" }]}>
            <Input.Password autoComplete="current-password" size="large" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={busy} block size="large">
            登录
          </Button>
        </Form>
        <p className="gate-hint">本地开发账号 admin，密码 admin。</p>
      </section>
    </main>
  );
}
