import { Button, Form, Input, Modal, Select } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { errorPresentation } from "../lib/display";
import { toast } from "../lib/toast";
import {
  connectionSummary,
  emptyDraft,
  formProblems,
  prepareEndpoint,
  registrationFromDraft,
  type ConnectDraft,
} from "./connectFlow";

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
  onCreated: (message: string, connected: boolean) => void;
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
      const version = await api.createTargetVersion(token, projectId, String(target.id), {
        adapterName: registration.adapterName,
        adapterConfig: registration.adapterConfig,
        capabilities: registration.capabilities,
        publish: true,
      });
      const probe = await api.testTarget(token, projectId, String(target.id), String(version.id));
      const summary = connectionSummary(probe);
      onCreated(`${registration.name}：${summary}`, probe.status === "PASSED");
      if (probe.status === "PASSED") {
        close();
      }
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
        <Form.Item label="系统" required>
          <Select
            value={draft.kind}
            options={[
              { value: "electric", label: "电气知识库" },
              { value: "customs", label: "海关后台" },
            ]}
            onChange={(kind: ConnectDraft["kind"]) => update({ kind })}
          />
        </Form.Item>
        <Form.Item label="名称" required>
          <Input
            value={draft.name}
            placeholder={draft.kind === "electric" ? "例如 电气知识库" : "例如 海关后台"}
            onChange={(event) => update({ name: event.target.value })}
          />
        </Form.Item>
        <Form.Item
          label="系统地址"
          required
          extra={
            draft.kind === "electric"
              ? "填接口根地址，本机是 http://127.0.0.1:9000。页面端口 7000 不能用来登录。"
              : "填根地址。本机 localhost 会改成 Worker 能访问的主机名。"
          }
        >
          <Input
            value={draft.endpoint}
            placeholder={draft.kind === "electric" ? "http://127.0.0.1:9000" : "http://127.0.0.1:8888"}
            onChange={(event) => update({ endpoint: event.target.value })}
          />
        </Form.Item>
        {draft.kind === "electric" ? (
          <>
            <Form.Item
              label="知识库 ID"
              required
              extra="多个知识库用逗号分隔。连接测试只验证登录，运行时会把会话绑定到这些知识库。"
            >
              <Input
                value={draft.kbIds}
                placeholder="多个知识库 ID 用逗号分隔"
                onChange={(event) => update({ kbIds: event.target.value })}
              />
            </Form.Item>
            <Form.Item
              label="文档版本"
              required
              extra="知识库返回未携带文档版本时，用这个版本对齐标准证据。"
            >
              <Input
                value={draft.documentVersion}
                placeholder="1"
                onChange={(event) => update({ documentVersion: event.target.value })}
              />
            </Form.Item>
          </>
        ) : null}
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
