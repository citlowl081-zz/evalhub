import { Button, Form, Input, Modal } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { errorPresentation } from "../lib/display";
import { toast } from "../lib/toast";
import { emptyDraft, formProblems, prepareEndpoint, registrationFromDraft, type ConnectDraft } from "./connectFlow";

export function ConnectWizard({
  open,
  token,
  projectId,
  onClose,
  onCreated,
}: {
  open: boolean;
  token: string;
  projectId: string;
  onClose: () => void;
  onCreated: (message: string) => void;
}) {
  const [draft, setDraft] = useState<ConnectDraft>(emptyDraft());
  const [busy, setBusy] = useState(false);
  const prepared = useMemo(() => prepareEndpoint(draft.endpoint), [draft.endpoint]);
  useEffect(() => {
    if (!open || !prepared.note) {
      return;
    }
    toast(prepared.note);
  }, [open, prepared.note]);

  function update(patch: Partial<ConnectDraft>) {
    setDraft((current) => ({ ...current, ...patch }));
  }

  function close() {
    setDraft(emptyDraft());
    onClose();
  }

  async function connect() {
    const problems = formProblems(draft);
    if (problems.length > 0) {
      toast(problems.join("；"), "bad");
      return;
    }
    setBusy(true);
    try {
      const registration = registrationFromDraft(draft);
      const target = await api.createTarget(token, projectId, {
        name: registration.name,
        targetType: registration.targetType,
      });
      await api.createTargetVersion(token, projectId, String(target.id), {
        adapterName: registration.adapterName,
        adapterConfig: registration.adapterConfig,
        capabilities: registration.capabilities,
        publish: true,
      });
      onCreated(`已连接 ${registration.name}。`);
      close();
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="接入外部系统" open={open} onCancel={close} footer={null} destroyOnClose>
      <p className="muted">
        填写系统根地址，以及账号和密码的环境变量名。页面只保存变量名。连接测试会登录，不发送用例。
      </p>
      <Form layout="vertical">
        <Form.Item label="名称" required>
          <Input value={draft.name} placeholder="例如 电气系统" onChange={(event) => update({ name: event.target.value })} />
        </Form.Item>
        <Form.Item label="系统地址" required extra="填根地址。本机 localhost 会改成 Worker 能访问的主机名。">
          <Input
            value={draft.endpoint}
            placeholder="http://127.0.0.1:8888"
            onChange={(event) => update({ endpoint: event.target.value })}
          />
        </Form.Item>
        <Form.Item label="账号环境变量" required extra="页面只保存 env://变量名。">
          <Input
            value={draft.usernameEnv}
            placeholder="账号所在的环境变量名"
            onChange={(event) => update({ usernameEnv: event.target.value })}
          />
        </Form.Item>
        <Form.Item label="密码环境变量" required extra="Worker 里要已经有这个变量。">
          <Input
            value={draft.passwordEnv}
            placeholder="密码所在的环境变量名"
            onChange={(event) => update({ passwordEnv: event.target.value })}
          />
        </Form.Item>
        <Button type="primary" loading={busy} onClick={() => void connect()}>
          连接
        </Button>
      </Form>
    </Modal>
  );
}
