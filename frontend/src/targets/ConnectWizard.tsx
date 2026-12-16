import { Button, Form, Input, Modal, Select } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api, type JsonRecord } from "../api/client";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import type { ProjectPlatform } from "../projects/platform";
import {
  connectionSummary,
  draftFromVersion,
  emptyDraft,
  formProblems,
  prepareEndpoint,
  registrationFromDraft,
  type ConnectDraft,
} from "./connectFlow";

const SYSTEM_KINDS: { value: ConnectDraft["kind"]; label: string; platform: ProjectPlatform }[] = [
  { value: "electric", label: "电气知识库", platform: "RAG" },
  { value: "customs", label: "海关后台", platform: "AGENT" },
];

export function ConnectWizard({
  open,
  token,
  projectId,
  platform,
  onClose,
  onCreated,
  target,
  version,
}: {
  open: boolean;
  token: string;
  projectId: string;
  platform: ProjectPlatform | null;
  onClose: () => void;
  onCreated: (message: string, connected: boolean) => void;
  target?: JsonRecord | null;
  version?: JsonRecord | null;
}) {
  const allowedKinds = useMemo(
    () => SYSTEM_KINDS.filter((item) => !platform || item.platform === platform),
    [platform],
  );
  const [draft, setDraft] = useState<ConnectDraft>(() =>
    emptyDraft(allowedKinds[0]?.value ?? "electric"),
  );
  const [busy, setBusy] = useState(false);
  const prepared = useMemo(() => prepareEndpoint(draft.endpoint), [draft.endpoint]);
  const publishingVersion = Boolean(target && version);
  useEffect(() => {
    if (!open) {
      return;
    }
    setDraft(
      target && version
        ? draftFromVersion(target, version)
        : emptyDraft(allowedKinds[0]?.value ?? "electric"),
    );
  }, [allowedKinds, open, target, version]);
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
    setDraft(emptyDraft(allowedKinds[0]?.value ?? "electric"));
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
      let targetId = text(target?.id);
      if (!publishingVersion) {
        const created = await api.createTarget(token, projectId, {
          name: registration.name,
          targetType: registration.targetType,
        });
        targetId = String(created.id);
      }
      const createdVersion = await api.createTargetVersion(token, projectId, targetId, {
        adapterName: registration.adapterName,
        adapterConfig: registration.adapterConfig,
        capabilities: registration.capabilities,
        publish: true,
      });
      const probe = await api.testTarget(token, projectId, targetId, String(createdVersion.id));
      const summary = connectionSummary(probe);
      const label = publishingVersion
        ? `${text(target?.displayName) || text(target?.name)} v${text(createdVersion.version)}`
        : registration.name;
      onCreated(`${label}：${summary}`, probe.status === "PASSED");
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
    <Modal
      title={publishingVersion ? "发布新版本" : "接入外部系统"}
      open={open}
      onCancel={close}
      footer={null}
      destroyOnClose
    >
      <p className="muted">
        填写系统根地址，以及账号和密码的环境变量名。页面只保存变量名。连接测试会登录，不发送用例。
      </p>
      <Form layout="vertical">
        <Form.Item label="系统" required>
          <Select
            value={draft.kind}
            disabled={publishingVersion || Boolean(platform)}
            options={allowedKinds.map((item) => ({ value: item.value, label: item.label }))}
            onChange={(kind: ConnectDraft["kind"]) => update({ kind })}
          />
        </Form.Item>
        {publishingVersion ? (
          <p>
            <strong>{text(target?.displayName) || text(target?.name)}</strong>
            <span className="muted"> 将发布 v{Number(version?.version ?? 0) + 1}，旧版本和已有运行不变。</span>
          </p>
        ) : (
          <Form.Item
            label="业务名称"
            required
            extra={`系统会自动加上「${draft.kind === "electric" ? "知识库" : "Agent"} ·」前缀。`}
          >
            <Input
              value={draft.name}
              placeholder={draft.kind === "electric" ? "例如 质量管理" : "例如 海关智能体"}
              onChange={(event) => update({ name: event.target.value })}
            />
          </Form.Item>
        )}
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
          {publishingVersion ? "发布并测试" : "连接"}
        </Button>
      </Form>
    </Modal>
  );
}
