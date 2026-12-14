import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Input, InputNumber, Modal, Segmented, Select, Table } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { SafeJson } from "../components/States";
import { asRecord, errorPresentation, text } from "../lib/display";
import {
  SCORE_PROMPTS,
  SCORE_RESPONSE_SCHEMA,
  promptProblems,
  scorePromptById,
  scorePromptLabel,
  type ScorePromptId,
} from "../models/scorePrompts";
import {
  MODEL_PURPOSES,
  VENDOR_PRESETS,
  formatContext,
  modelsFor,
  providersByPurpose,
  providerVersionRequest,
  toSecretRef,
  vendorById,
  type ModelPurpose,
  type VendorId,
} from "../models/vendors";
import { useSession } from "../session";

export function ModelsPage() {
  const [saving, setSaving] = useState(false);
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [form] = Form.useForm();
  const [vendorId, setVendorId] = useState<VendorId>("openai");
  const [purpose, setPurpose] = useState<ModelPurpose>("JUDGE");
  const [promptId, setPromptId] = useState<ScorePromptId>("rubric");
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<unknown>(null);
  const [testingId, setTestingId] = useState<string | null>(null);
  const vendor = vendorById(vendorId);
  const models = useMemo(() => modelsFor(vendor, purpose), [vendor, purpose]);
  const selectedModelId = Form.useWatch("modelId", form) as string | undefined;
  const selectedModel = models.find((item) => item.id === selectedModelId);

  const providers = useQuery({
    queryKey: ["providers", projectId],
    queryFn: ({ signal }) => api.listModelProviders(token, projectId, signal),
  });
  const judges = useQuery({
    queryKey: ["judges", projectId],
    queryFn: ({ signal }) => api.listJudgeConfigs(token, projectId, signal),
  });

  useEffect(() => {
    if (!adding) {
      return;
    }
    const nextModel = models[0];
    form.setFieldsValue({
      modelId: nextModel?.id ?? "",
      maxTokens: nextModel?.defaultMaxTokens,
      secretEnv: vendor.secretEnv,
      baseUrl: vendor.baseUrl,
    });
  }, [adding, form, models, vendor.baseUrl, vendor.secretEnv]);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>模型配置</h1>
          <p>只配置被测模型和评分模型。没有配过的栏目也会留在这里。</p>
        </div>
        <Button
          type="primary"
          onClick={() => {
            setVendorId("openai");
            setPurpose("JUDGE");
            setPromptId("rubric");
            setError(null);
            form.setFieldValue("promptTemplate", scorePromptById("rubric").template);
            setAdding(true);
          }}
        >
          添加模型
        </Button>
      </div>
      {notice ? <Alert type="success" showIcon message={notice} style={{ marginBottom: 12 }} /> : null}
      {error && !adding ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}

      <Modal
        className="model-dialog"
        title="添加模型"
        open={adding}
        width={920}
        footer={null}
        destroyOnClose
        onCancel={() => {
          setAdding(false);
          setError(null);
        }}
      >
        <div className="vendor-grid">
          {VENDOR_PRESETS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={item.id === vendorId ? "vendor-card active" : "vendor-card"}
              onClick={() => setVendorId(item.id)}
            >
              <span>{item.company}</span>
              <strong>{item.name}</strong>
              <small>{item.summary}</small>
            </button>
          ))}
        </div>
        {error ? <Alert type="error" showIcon message={error} style={{ margin: "12px 0" }} /> : null}
        <Form
          form={form}
          layout="vertical"
          initialValues={{
            timeoutSeconds: 60,
            temperature: 0,
            secretEnv: vendor.secretEnv,
            baseUrl: vendor.baseUrl,
            promptTemplate: scorePromptById("rubric").template,
          }}
          onFinish={async (values: {
            name: string;
            modelId: string;
            baseUrl?: string;
            secretEnv: string;
            timeoutSeconds: number;
            temperature?: number | null;
            maxTokens?: number | null;
            promptTemplate?: string;
          }) => {
            const secret = toSecretRef(values.secretEnv);
            if ("error" in secret) {
              setError(secret.error);
              return;
            }
            const baseUrl = (vendor.id === "custom" ? values.baseUrl : vendor.baseUrl)?.trim() ?? "";
            const modelId = values.modelId.trim();
            if (!baseUrl.startsWith("http://") && !baseUrl.startsWith("https://")) {
              setError("接口地址需要以 http:// 或 https:// 开头");
              return;
            }
            if (!modelId) {
              setError("请填写模型 ID");
              return;
            }
            const promptTemplate = values.promptTemplate?.trim() ?? "";
            if (purpose === "JUDGE") {
              const promptError = promptProblems(promptTemplate);
              if (promptError) {
                setError(promptError);
                return;
              }
            }
            if (saving) return;
            setSaving(true);
            setError(null);
            try {
              const provider = await api.createModelProvider(token, projectId, {
                name: values.name.trim(),
                purpose,
              });
              const version = await api.createModelProviderVersion(
                token,
                projectId,
                text(provider.id),
                providerVersionRequest({
                  purpose,
                  baseUrl,
                  modelId,
                  secretRef: secret.secretRef,
                  timeoutSeconds: values.timeoutSeconds,
                  temperature: values.temperature ?? null,
                  maxTokens: values.maxTokens ?? null,
                }),
              );
              if (purpose === "JUDGE") {
                const generationParams: Record<string, number> = {};
                if (values.temperature != null) {
                  generationParams.temperature = values.temperature;
                }
                if (values.maxTokens != null) {
                  generationParams.max_tokens = values.maxTokens;
                }
                await api.createJudgeConfig(token, projectId, {
                  name: `${values.name.trim()}-judge`,
                  providerVersionId: text(version.id),
                  model: modelId,
                  promptTemplate,
                  generationParams,
                  responseSchema: SCORE_RESPONSE_SCHEMA,
                });
              }
              setNotice(
                purpose === "JUDGE"
                  ? "已保存。评分提示词和接口一起记下了，密钥本身不会出现在页面上。"
                  : "已保存。页面只记录密钥位置，不会回显密钥。",
              );
              setDetail(null);
              setAdding(false);
              form.resetFields();
              await queryClient.invalidateQueries({ queryKey: ["providers", projectId] });
              await queryClient.invalidateQueries({ queryKey: ["judges", projectId] });
            } catch (caught) {
              setError(errorPresentation(caught).detail);
            } finally { setSaving(false); }
          }}
        >
          <div className="model-form-grid">
            <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
              <Input placeholder="例如 评审用 Qwen Plus" />
            </Form.Item>
            <Form.Item label="用途">
              <Segmented
                block
                value={purpose}
                options={MODEL_PURPOSES.map((item) => ({ label: item.label, value: item.value }))}
                onChange={(value) => {
                  const next = value as ModelPurpose;
                  setPurpose(next);
                  if (next === "JUDGE" && !form.getFieldValue("promptTemplate")) {
                    setPromptId("rubric");
                    form.setFieldValue("promptTemplate", scorePromptById("rubric").template);
                  }
                }}
              />
            </Form.Item>
            {purpose === "JUDGE" ? (
              <>
                <Form.Item className="model-form-span" label="评分标准">
                  <Select
                    value={promptId}
                    options={SCORE_PROMPTS.map((item) => ({
                      value: item.id,
                      label: `${item.name} · ${item.summary}`,
                    }))}
                    onChange={(value: ScorePromptId) => {
                      setPromptId(value);
                      const preset = scorePromptById(value);
                      if (preset.template) {
                        form.setFieldValue("promptTemplate", preset.template);
                      }
                    }}
                  />
                </Form.Item>
                <Form.Item
                  className="model-form-span"
                  name="promptTemplate"
                  label="评分提示词"
                  extra="评分时只会替换 {input}、{expected}、{output}。模型需要返回 score（0 到 1）和 reason。材料不够时不要编成 0 分。"
                  rules={[{ required: true, message: "请填写评分提示词" }]}
                >
                  <Input.TextArea rows={8} />
                </Form.Item>
              </>
            ) : null}
            <Form.Item
              name="modelId"
              label="模型"
              rules={[{ required: true, message: "请填写模型 ID" }]}
              extra={
                selectedModel
                  ? `目录上下文 ${formatContext(selectedModel.contextTokens)}。这是参考值，请求里发出的是最大输出。`
                  : "目录里没有这项用途的预设模型，直接填写厂商模型 ID。"
              }
            >
              <Input placeholder={models[0]?.id ?? "模型 ID"} list="vendor-models" />
            </Form.Item>
            <datalist id="vendor-models">
              {models.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </datalist>
            {vendor.id === "custom" ? (
              <Form.Item name="baseUrl" label="接口地址" rules={[{ required: true, message: "请填写接口地址" }]}>
                <Input placeholder="https://model.internal/v1" />
              </Form.Item>
            ) : (
              <Form.Item label="接口地址">
                <div className="endpoint-line">{vendor.baseUrl}</div>
              </Form.Item>
            )}
            <Form.Item
              name="secretEnv"
              label="密钥环境变量"
              rules={[{ required: true, message: "请填写环境变量名" }]}
              extra="把密钥写在 API 和 Worker 的环境变量里。这里只保存变量名，例如 EVALHUB_OPENAI_API_KEY。"
            >
              <Input autoComplete="off" placeholder={vendor.secretEnv} />
            </Form.Item>
            <Form.Item name="maxTokens" label="最大输出 tokens">
              <InputNumber min={1} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="temperature" label="温度">
              <InputNumber min={0} max={2} step={0.1} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="timeoutSeconds" label="超时（秒）">
              <InputNumber min={1} max={600} style={{ width: "100%" }} />
            </Form.Item>
          </div>
          <Button type="primary" htmlType="submit" loading={saving} disabled={saving}>
            保存配置
          </Button>
        </Form>
      </Modal>

      {providers.isError ? <Alert type="error" showIcon message={errorPresentation(providers.error).detail} /> : null}
      <div className="model-tables">
        {MODEL_PURPOSES.map((lane) => {
          const rows = providersByPurpose(providers.data ?? [])[lane.value];
          const linkedJudgeIds = new Set(rows.map((item) => text(item.id)));
          const orphanJudges =
            lane.value === "JUDGE"
              ? (judges.data ?? []).filter((item) => !linkedJudgeIds.has(text(item.providerVersionId)))
              : [];
          const tableRows = [
            ...rows.map((item) => {
              const versionId = text(item.id);
              const linked = (judges.data ?? []).filter((judge) => text(judge.providerVersionId) === versionId);
              return {
                key: versionId,
                name: text(item.name) || "未命名",
                modelId: text(item.modelId) || "模型 ID 未返回",
                version: `v${text(item.version) || "1"}`,
                prompt: linked.map((judge) => scorePromptLabel(text(judge.promptTemplate))).filter(Boolean).join("、"),
                providerVersionId: versionId,
                judgeIds: linked.map((judge) => text(judge.id)).filter(Boolean),
              };
            }),
            ...orphanJudges.map((item) => ({
              key: text(item.id),
              name: text(item.name) || "未命名",
              modelId: text(item.model) || "模型未返回",
              version: `v${text(item.version) || "1"}`,
              prompt: scorePromptLabel(text(item.promptTemplate)),
              providerVersionId: "",
              judgeIds: [text(item.id)].filter(Boolean),
            })),
          ];
          return (
            <section key={lane.value} className="manage-block">
              <div className="panel-head">
                <div>
                  <h2>{lane.label}</h2>
                  <p className="muted">{lane.summary}</p>
                </div>
                <Button
                  type="link"
                  onClick={() => {
                    setVendorId("openai");
                    setPurpose(lane.value);
                    setPromptId("rubric");
                    setError(null);
                    if (lane.value === "JUDGE") {
                      form.setFieldValue("promptTemplate", scorePromptById("rubric").template);
                    }
                    setAdding(true);
                  }}
                >
                  添加
                </Button>
              </div>
              <Table
                size="small"
                pagination={false}
                rowKey="key"
                dataSource={tableRows}
                locale={{ emptyText: `还没有${lane.label}` }}
                columns={[
                  { title: "名称", dataIndex: "name" },
                  { title: "模型", dataIndex: "modelId" },
                  { title: "版本", dataIndex: "version", width: 80 },
                  ...(lane.value === "JUDGE" ? [{ title: "评分标准", dataIndex: "prompt" }] : []),
                  {
                    title: "操作",
                    width: 180,
                    render: (_value: unknown, row: (typeof tableRows)[number]) => (
                      <span className="table-actions">
                        {row.providerVersionId ? (
                          <Button
                            size="small"
                            loading={testingId === row.providerVersionId}
                            disabled={!!testingId}
                            onClick={async () => {
                              setTestingId(row.providerVersionId);
                              setError(null);
                              try {
                                setDetail(await api.testModelProvider(token, projectId, row.providerVersionId));
                              } catch (caught) {
                                setError(errorPresentation(caught).detail);
                              } finally {
                                setTestingId(null);
                              }
                            }}
                          >
                            连接测试
                          </Button>
                        ) : null}
                        {row.judgeIds.map((judgeId) => (
                          <Button
                            key={judgeId}
                            disabled={!!testingId}
                            loading={testingId === judgeId}
                            size="small"
                            onClick={async () => {
                              setTestingId(judgeId);
                              setError(null);
                              try {
                                setDetail(await api.testJudge(token, projectId, judgeId));
                              } catch (caught) {
                                setError(errorPresentation(caught).detail);
                              } finally { setTestingId(null); }
                            }}
                          >
                            测试评分
                          </Button>
                        ))}
                      </span>
                    ),
                  },
                ]}
              />
            </section>
          );
        })}
      </div>
      {detail ? (
        <div className="model-test-result">
          <Alert type={asRecord(detail)?.status === "PASSED" ? "success" : "warning"} message={`连接测试：${text(asRecord(detail)?.status)} ${text(asRecord(detail)?.message)}`} />
          <details><summary>测试详情</summary><SafeJson value={detail} /></details>
        </div>
      ) : null}
    </div>
  );
}
