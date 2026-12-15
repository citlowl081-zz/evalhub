import { Alert, Button, Form, Input, Modal, Select, Space, Steps } from "antd";
import { useMemo, useState } from "react";
import { api, type JsonRecord } from "../api/client";
import { errorPresentation, executionClassLabel, text } from "../lib/display";
import {
  MAPPING_PRESETS,
  applyPreset,
  emptyDraft,
  prepareEndpoint,
  registrationFromDraft,
  serverChecklist,
  stepProblems,
  stepsFor,
  type ConnectDraft,
  type ConnectStepId,
} from "./connectFlow";

type ProviderOption = {
  id: string;
  label: string;
};

export function ConnectWizard({
  open,
  token,
  projectId,
  providers,
  onClose,
  onCreated,
}: {
  open: boolean;
  token: string;
  projectId: string;
  providers: JsonRecord[];
  onClose: () => void;
  onCreated: (message: string) => void;
}) {
  const [draft, setDraft] = useState<ConnectDraft>(emptyDraft);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const steps = stepsFor(draft.method);
  const current = steps[Math.min(index, steps.length - 1)];
  const problems = stepProblems(draft, current.id);
  const prepared = useMemo(() => prepareEndpoint(draft.endpoint), [draft.endpoint]);
  const targetModels: ProviderOption[] = providers
    .filter((item) => text(item.purpose) === "TARGET")
    .map((item) => ({
      id: text(item.id),
      label: `${text(item.name)} · ${text(item.modelId) || "未填模型"}`,
    }));

  function update(patch: Partial<ConnectDraft>) {
    setDraft((currentDraft) => ({ ...currentDraft, ...patch }));
  }

  function close() {
    setDraft(emptyDraft());
    setIndex(0);
    setError(null);
    onClose();
  }

  async function register() {
    setError(null);
    setBusy(true);
    try {
      const registration = registrationFromDraft(draft);
      const target = await api.createTarget(token, projectId, {
        name: registration.name,
        targetType: registration.targetType,
      });
      await api.createTargetVersion(token, projectId, text(target.id), {
        adapterName: registration.adapterName,
        adapterConfig: registration.adapterConfig,
        capabilities: registration.capabilities,
        publish: true,
      });
      onCreated(
        `${registration.name} 已登记为 ${executionClassLabel("EXTERNAL_UNVALIDATED")}。接下来导入数据集，再到创建评测对齐输入输出。`,
      );
      close();
    } catch (caught) {
      setError(errorPresentation(caught).detail);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      className="connect-dialog"
      title="接入外部系统"
      open={open}
      width={760}
      onCancel={close}
      destroyOnClose
      footer={
        <Space>
          <Button onClick={close}>取消</Button>
          {index > 0 ? <Button onClick={() => setIndex((value) => value - 1)}>上一步</Button> : null}
          {index < steps.length - 1 ? (
            <Button type="primary" disabled={problems.length > 0} onClick={() => setIndex((value) => value + 1)}>
              下一步
            </Button>
          ) : (
            <Button type="primary" loading={busy} disabled={problems.length > 0} onClick={() => void register()}>
              登记
            </Button>
          )}
        </Space>
      }
    >
      <Steps
        size="small"
        current={Math.min(index, steps.length - 1)}
        items={steps.map((item) => ({ title: item.title }))}
        style={{ marginBottom: 16 }}
      />
      <p className="muted">{current.detail}</p>
      {problems.map((item) => <Alert key={item} type="warning" showIcon message={item} style={{ marginBottom: 8 }} />)}
      {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 8 }} /> : null}
      <StepBody
        step={current.id}
        draft={draft}
        preparedNote={prepared.note}
        targetModels={targetModels}
        onChange={update}
      />
    </Modal>
  );
}

function StepBody({
  step,
  draft,
  preparedNote,
  targetModels,
  onChange,
}: {
  step: ConnectStepId;
  draft: ConnectDraft;
  preparedNote: string | null;
  targetModels: ProviderOption[];
  onChange: (patch: Partial<ConnectDraft>) => void;
}) {
  if (step === "method") {
    return (
      <div className="connect-choice">
        <button type="button" className={draft.method === "http" ? "is-selected" : ""} onClick={() => onChange({ method: "http" })}>
          <strong>HTTP JSON</strong>
          <span>对方有一个返回 JSON 的接口。换项目时改地址和字段对照。</span>
        </button>
        <button type="button" className={draft.method === "openai" ? "is-selected" : ""} onClick={() => onChange({ method: "openai" })}>
          <strong>OpenAI 兼容模型</strong>
          <span>对方兼容 Chat Completions。先在模型配置里登记被测模型。</span>
        </button>
      </div>
    );
  }
  if (draft.method === "openai" && step === "endpoint") {
    return (
      <Form layout="vertical">
        <Form.Item label="名称" required>
          <Input value={draft.name} placeholder="例如 可比分析智能体" onChange={(event) => onChange({ name: event.target.value })} />
        </Form.Item>
        <Form.Item label="被测模型" required>
          <Select
            value={draft.providerVersionId || undefined}
            placeholder={targetModels.length ? "选择用途为被测的模型" : "还没有被测模型，请先到模型配置添加"}
            options={targetModels.map((item) => ({ value: item.id, label: item.label }))}
            onChange={(value) => onChange({ providerVersionId: value })}
          />
        </Form.Item>
      </Form>
    );
  }
  if (step === "endpoint") {
    return (
      <Form layout="vertical">
        <div className="connect-grid">
          <Form.Item label="名称" required>
            <Input value={draft.name} placeholder="例如 我的智能体" onChange={(event) => onChange({ name: event.target.value })} />
          </Form.Item>
          <Form.Item label="类型">
            <Select
              value={draft.targetType}
              options={["AGENT", "RAG", "LLM"].map((value) => ({ value, label: value }))}
              onChange={(value) => onChange({ targetType: value })}
            />
          </Form.Item>
        </div>
        <Form.Item label="接口地址" required extra="从浏览器网络记录里复制返回 JSON 的地址，不要填登录页。">
          <Input
            value={draft.endpoint}
            placeholder="http://localhost:3000/api/chat"
            onChange={(event) => onChange({ endpoint: event.target.value })}
          />
        </Form.Item>
        {preparedNote ? <Alert type="info" showIcon message={preparedNote} style={{ marginBottom: 12 }} /> : null}
        <div className="connect-grid">
          <Form.Item label="方法">
            <Select
              value={draft.httpMethod}
              options={["POST", "GET", "PUT", "PATCH"].map((value) => ({ value, label: value }))}
              onChange={(value) => onChange({ httpMethod: value })}
            />
          </Form.Item>
          <Form.Item label="运行模式">
            <Select
              value={draft.mode}
              options={["TEST", "MOCK", "SANDBOX"].map((value) => ({ value, label: value }))}
              onChange={(value) => onChange({ mode: value })}
            />
          </Form.Item>
        </div>
      </Form>
    );
  }
  if (step === "auth") {
    return (
      <Form layout="vertical">
        <Form.Item label="密钥环境变量名" extra="留空表示这个接口不需要令牌。页面只保存 env://变量名。">
          <Input
            value={draft.secretEnv}
            placeholder="EVALHUB_AGENT_API_KEY"
            onChange={(event) => onChange({ secretEnv: event.target.value })}
          />
        </Form.Item>
      </Form>
    );
  }
  if (step === "mapping") {
    return (
      <div>
        <Space wrap style={{ marginBottom: 12 }}>
          {MAPPING_PRESETS.map((preset) => (
            <Button key={preset.id} onClick={() => onChange(applyPreset(draft, preset.id))}>
              套用{preset.label}
            </Button>
          ))}
        </Space>
        <p className="muted">{MAPPING_PRESETS.find((item) => item.answerPath === draft.answerPath)?.detail}</p>
        {draft.requestMaps.map((row, rowIndex) => (
          <div className="map-row" key={`${row.remote}-${rowIndex}`}>
            <Input
              value={row.remote}
              placeholder="对方字段"
              aria-label={`对方字段 ${rowIndex + 1}`}
              onChange={(event) => onChange({ requestMaps: replaceRow(draft.requestMaps, rowIndex, { remote: event.target.value }) })}
            />
            <span>←</span>
            <Input
              value={row.source}
              placeholder="query 或 options.companyName"
              aria-label={`样本路径 ${rowIndex + 1}`}
              onChange={(event) => onChange({ requestMaps: replaceRow(draft.requestMaps, rowIndex, { source: event.target.value }) })}
            />
            <Button
              onClick={() => onChange({ requestMaps: draft.requestMaps.filter((_, item) => item !== rowIndex) })}
            >
              删除
            </Button>
          </div>
        ))}
        <Button
          style={{ marginBottom: 12 }}
          onClick={() => onChange({ requestMaps: [...draft.requestMaps, { remote: "", source: "" }] })}
        >
          添加字段
        </Button>
        <Form layout="vertical">
          <Form.Item label="最终回复路径" required extra="对方 JSON 里的路径，例如 reply 或 data.reply。">
            <Input value={draft.answerPath} onChange={(event) => onChange({ answerPath: event.target.value })} />
          </Form.Item>
          <Form.Item label="工具调用路径" extra="没有就留空。留空表示未采集，不会当成调用了 0 次。">
            <Input value={draft.toolCallsPath} placeholder="data.toolCalls" onChange={(event) => onChange({ toolCallsPath: event.target.value })} />
          </Form.Item>
          <Form.Item label="轨迹路径">
            <Input value={draft.tracePath} placeholder="data.trace" onChange={(event) => onChange({ tracePath: event.target.value })} />
          </Form.Item>
        </Form>
      </div>
    );
  }
  const registration = problemsOf(draft);
  return (
    <div>
      {registration ? <pre className="connect-preview">{JSON.stringify(registration.adapterConfig, null, 2)}</pre> : null}
      <ul className="connect-check">
        {serverChecklist(draft).map((item) => <li key={item}>{item}</li>)}
      </ul>
    </div>
  );
}

function replaceRow(rows: ConnectDraft["requestMaps"], index: number, patch: Partial<ConnectDraft["requestMaps"][number]>) {
  return rows.map((row, rowIndex) => (rowIndex === index ? { ...row, ...patch } : row));
}

function problemsOf(draft: ConnectDraft) {
  if (stepProblems(draft, "confirm").length > 0) {
    return null;
  }
  return registrationFromDraft(draft);
}
