import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Checkbox, Descriptions, Drawer, Form, Input, InputNumber, Modal, Popconfirm, Select, Table, Tag } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api, type JsonRecord } from "../api/client";
import { SafeJson } from "../components/States";
import { asRecord, errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import {
  SCORING_LANES,
  laneOf,
  latestProviderVersions,
  scoringLanesForPlatform,
  secretEnvLabel,
  type ScoringLane,
} from "../models/scoringLanes";
import {
  VENDOR_PRESETS,
  modelsFor,
  providerVersionRequest,
  toSecretRef,
  vendorById,
  withChatTemplateThinking,
  type VendorId,
} from "../models/vendors";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

type ScoringRow = {
  key: string;
  providerId: string;
  versionId: string;
  name: string;
  modelId: string;
  baseUrl: string;
  secretRef: string;
  version: string;
  active: boolean;
  lane: ScoringLane | null;
  timeoutSeconds: number;
  maxTokens: number | null;
  temperature: number | null;
  maxConcurrency: number;
  capabilities: string[];
  extraParams: Record<string, unknown>;
};

function vendorForUrl(url: string): VendorId {
  return VENDOR_PRESETS.find((item) => item.baseUrl && item.baseUrl === url)?.id ?? "custom";
}

function asNumber(value: unknown): number | null {
  if (value == null || value === "") {
    return null;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function ModelsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const lanes = scoringLanesForPlatform(platform);
  const [form] = Form.useForm();
  const [vendorId, setVendorId] = useState<VendorId>("custom");
  const [lane, setLane] = useState<ScoringLane>(platform ?? "AGENT");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [viewing, setViewing] = useState<ScoringRow | null>(null);
  const [detail, setDetail] = useState<unknown>(null);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testingName, setTestingName] = useState("");
  const vendor = vendorById(vendorId);
  const models = useMemo(() => modelsFor(vendor, "JUDGE"), [vendor]);

  const providers = useQuery({
    queryKey: ["providers", projectId],
    queryFn: ({ signal }) => api.listModelProviders(token, projectId, signal),
  });

  const rows = useMemo(() => {
    const judges = (providers.data ?? []).filter((item) => text(item.purpose) === "JUDGE");
    return latestProviderVersions(judges).map((item) => toRow(item));
  }, [providers.data]);

  useEffect(() => {
    if (platform) {
      setLane(platform);
    }
  }, [platform]);

  useEffect(() => {
    if (!adding) {
      return;
    }
    const nextModel = models[0];
    form.setFieldsValue({
      modelId: form.getFieldValue("modelId") || nextModel?.id || "",
      maxTokens: form.getFieldValue("maxTokens") ?? nextModel?.defaultMaxTokens,
      secretEnv: form.getFieldValue("secretEnv") || vendor.secretEnv,
      baseUrl: vendor.id === "custom" ? form.getFieldValue("baseUrl") : vendor.baseUrl,
    });
  }, [adding, form, models, vendor.baseUrl, vendor.id, vendor.secretEnv]);

  function openCreate(nextLane: ScoringLane) {
    setEditingId(null);
    setLane(nextLane);
    setVendorId("custom");
    form.resetFields();
    form.setFieldsValue({
      timeoutSeconds: 120,
      temperature: 0,
      maxTokens: 2048,
      disableThinking: false,
    });
    setAdding(true);
  }

  function openEdit(row: ScoringRow) {
    const nextVendor = vendorForUrl(row.baseUrl);
    setEditingId(row.providerId);
    setLane(row.lane ?? "AGENT");
    setVendorId(nextVendor);
    form.setFieldsValue({
      name: row.name,
      caseType: row.lane ?? "AGENT",
      modelId: row.modelId,
      baseUrl: row.baseUrl,
      secretEnv: secretEnvLabel(row.secretRef),
      timeoutSeconds: row.timeoutSeconds,
      maxTokens: row.maxTokens,
      temperature: row.temperature,
      disableThinking:
        asRecord(row.extraParams.chat_template_kwargs)?.enable_thinking === false,
    });
    setAdding(true);
  }

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["providers", projectId] });
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>模型配置</h1>
          <p>
            {platform
              ? `当前项目只配置${platformLabel(platform)}打分模型。正在使用的模型带标签，提示词在「提示词管理」里按项目单独管理。`
              : "只配置打分模型，按知识库、通用 LLM 和 Agent 分开。正在使用的模型带标签。提示词在「提示词管理」里按项目单独管理。运行时自动调用正在使用的模型和该项目对应的提示词。"}
          </p>
        </div>
      </div>
      {providers.isError ? <Alert type="error" showIcon message={errorPresentation(providers.error).detail} /> : null}

      <div className="model-tables">
        {lanes.map((item) => {
          const laneRows = rows.filter((row) => row.lane === item.value);
          return (
            <section key={item.value} className="manage-block">
              <div className="panel-head">
                <div>
                  <h2>{item.label}</h2>
                  <p className="muted">{item.summary}</p>
                </div>
                <Button type="link" onClick={() => openCreate(item.value)}>
                  添加
                </Button>
              </div>
              <Table
                size="small"
                pagination={false}
                scroll={{ x: 760 }}
                rowKey="key"
                dataSource={laneRows}
                locale={{ emptyText: `还没有${item.label}` }}
                columns={[
                  {
                    title: "名称",
                    dataIndex: "name",
                    render: (value: string, row: ScoringRow) => (
                      <span>
                        {value} {row.active ? <Tag color="#c47a3a">使用中</Tag> : null}
                      </span>
                    ),
                  },
                  { title: "模型", dataIndex: "modelId" },
                  { title: "版本", dataIndex: "version", width: 80 },
                  {
                    title: "操作",
                    width: 320,
                    render: (_value: unknown, row: ScoringRow) => (
                      <span className="table-actions">
                        <Button size="small" onClick={() => setViewing(row)}>
                          查看
                        </Button>
                        <Button size="small" onClick={() => openEdit(row)}>
                          修改
                        </Button>
                        {row.active ? null : (
                          <Button
                            size="small"
                            onClick={async () => {
                              try {
                                await api.activateModelProvider(token, projectId, row.providerId);
                                toast(`已改用 ${row.name}`);
                                await refresh();
                              } catch (caught) {
                                toast(errorPresentation(caught).detail, "bad");
                              }
                            }}
                          >
                            使用
                          </Button>
                        )}
                        <Button
                          size="small"
                          loading={testingId === row.versionId}
                          onClick={async () => {
                            setTestingId(row.versionId);
                            setTestingName(row.name);
                            try {
                              setDetail(await api.testModelProvider(token, projectId, row.versionId));
                            } catch (caught) {
                              toast(errorPresentation(caught).detail, "bad");
                            } finally {
                              setTestingId(null);
                            }
                          }}
                        >
                          连接测试
                        </Button>
                        <Popconfirm
                          title="删除这个打分模型？"
                          description="已被评测任务引用时不能删除。"
                          onConfirm={async () => {
                            try {
                              await api.deleteModelProvider(token, projectId, row.providerId);
                              toast(`已删除 ${row.name}`);
                              await refresh();
                            } catch (caught) {
                              toast(errorPresentation(caught).detail, "bad");
                            }
                          }}
                        >
                          <Button size="small" danger>
                            删除
                          </Button>
                        </Popconfirm>
                      </span>
                    ),
                  },
                ]}
              />
            </section>
          );
        })}
      </div>

      <Modal
        title={editingId ? "修改打分模型" : `添加${SCORING_LANES.find((item) => item.value === lane)?.label ?? "打分模型"}`}
        open={adding}
        onCancel={() => setAdding(false)}
        footer={null}
        destroyOnClose
        width={720}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={async (values: {
            name: string;
            caseType?: ScoringLane;
            modelId: string;
            baseUrl?: string;
            secretEnv: string;
            timeoutSeconds: number;
            maxTokens?: number | null;
            temperature?: number | null;
            disableThinking?: boolean;
          }) => {
            const secret = toSecretRef(values.secretEnv);
            if ("error" in secret) {
              toast(secret.error, "bad");
              return;
            }
            const baseUrl = (vendor.id === "custom" ? values.baseUrl : vendor.baseUrl)?.trim() ?? "";
            const modelId = values.modelId.trim();
            if (!baseUrl.startsWith("http://") && !baseUrl.startsWith("https://")) {
              toast("接口地址需要以 http:// 或 https:// 开头", "bad");
              return;
            }
            const nextLane = platform ?? values.caseType ?? lane;
            try {
              const current = rows.find((item) => item.providerId === editingId);
              const extraParams = withChatTemplateThinking(
                current?.extraParams ?? {},
                Boolean(values.disableThinking),
              );
              const providerId = editingId
                ? editingId
                : text(
                    (
                      await api.createModelProvider(token, projectId, {
                        name: values.name.trim(),
                        purpose: "JUDGE",
                        caseType: nextLane,
                      })
                    ).id,
                  );
              if (editingId) {
                await api.updateModelProvider(token, projectId, editingId, {
                  name: values.name.trim(),
                  caseType: nextLane,
                });
              }
              const connectionChanged =
                !current ||
                current.baseUrl !== baseUrl ||
                current.modelId !== modelId ||
                secretEnvLabel(current.secretRef) !== values.secretEnv.trim() ||
                current.timeoutSeconds !== values.timeoutSeconds ||
                current.maxTokens !== (values.maxTokens ?? null) ||
                current.temperature !== (values.temperature ?? null) ||
                JSON.stringify(current.extraParams) !== JSON.stringify(extraParams);
              if (!editingId || connectionChanged) {
                await api.createModelProviderVersion(
                  token,
                  projectId,
                  providerId,
                  providerVersionRequest({
                    purpose: "JUDGE",
                    baseUrl,
                    modelId,
                    secretRef: secret.secretRef,
                    timeoutSeconds: values.timeoutSeconds,
                    temperature: values.temperature ?? null,
                    maxTokens: values.maxTokens ?? null,
                    maxConcurrency: current?.maxConcurrency,
                    capabilities: current?.capabilities,
                    extraParams,
                  }),
                );
              }
              toast(editingId ? "已保存修改。密钥本身不会出现在页面上。" : "已保存。这一类里还没有使用中的模型时，会先用这一条。");
              setAdding(false);
              form.resetFields();
              await refresh();
            } catch (caught) {
              toast(errorPresentation(caught).detail, "bad");
            }
          }}
        >
          <div className="model-form-grid">
            <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
              <Input placeholder="例如 Qwen3.6-27B 评分" />
            </Form.Item>
            {editingId && lanes.length > 1 ? (
              <Form.Item name="caseType" label="类别" rules={[{ required: true, message: "请选择类别" }]}>
                <Select
                  disabled={Boolean(platform)}
                  options={lanes.map((item) => ({ value: item.value, label: item.label }))}
                />
              </Form.Item>
            ) : null}
            <Form.Item label="厂商">
              <Select
                value={vendorId}
                options={VENDOR_PRESETS.map((item) => ({ value: item.id, label: item.name }))}
                onChange={(value: VendorId) => setVendorId(value)}
              />
            </Form.Item>
            <Form.Item name="modelId" label="模型" rules={[{ required: true, message: "请填写模型 ID" }]}>
              <Input placeholder={models[0]?.id ?? "Qwen3.6-27B"} list="vendor-models" />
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
                <Input placeholder="http://113.128.201.101:8000/v1" />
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
              extra="这里只保存变量名。服务端不校验密钥时，也可以把占位值放在这个变量里。"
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
            <Form.Item
              name="disableThinking"
              valuePropName="checked"
              extra="Qwen3 等思考模型需要关闭思考模式后再返回评分 JSON。"
            >
              <Checkbox>关闭思考模式</Checkbox>
            </Form.Item>
          </div>
          <Button type="primary" htmlType="submit">
            保存配置
          </Button>
        </Form>
      </Modal>

      <Drawer title={viewing?.name ?? "模型配置"} open={viewing != null} onClose={() => setViewing(null)} width={480}>
        {viewing ? (
          <Descriptions column={1} size="small">
            <Descriptions.Item label="状态">{viewing.active ? "使用中" : "未选用"}</Descriptions.Item>
            <Descriptions.Item label="类别">
              {SCORING_LANES.find((item) => item.value === viewing.lane)?.label ?? "未分类"}
            </Descriptions.Item>
            <Descriptions.Item label="模型">{viewing.modelId}</Descriptions.Item>
            <Descriptions.Item label="接口">{viewing.baseUrl}</Descriptions.Item>
            <Descriptions.Item label="密钥">{secretEnvLabel(viewing.secretRef)}</Descriptions.Item>
            <Descriptions.Item label="版本">v{viewing.version}</Descriptions.Item>
            <Descriptions.Item label="超时">{viewing.timeoutSeconds} 秒</Descriptions.Item>
            <Descriptions.Item label="温度">{viewing.temperature ?? "未设置"}</Descriptions.Item>
            <Descriptions.Item label="最大输出">{viewing.maxTokens ?? "未设置"}</Descriptions.Item>
            <Descriptions.Item label="并发">{viewing.maxConcurrency}</Descriptions.Item>
            <Descriptions.Item label="扩展参数">
              {Object.keys(viewing.extraParams).length
                ? JSON.stringify(viewing.extraParams)
                : "无"}
            </Descriptions.Item>
          </Descriptions>
        ) : null}
      </Drawer>
      <Modal
        title="连接测试结果"
        open={detail !== null}
        footer={null}
        destroyOnClose
        onCancel={() => setDetail(null)}
      >
        <p className="muted">{testingName ? `打分模型：${testingName}` : "打分模型连接测试"}</p>
        <div className="model-test-result">
          <SafeJson value={detail} />
        </div>
      </Modal>
    </div>
  );
}

function toRow(item: JsonRecord): ScoringRow {
  return {
    key: text(item.providerId),
    providerId: text(item.providerId),
    versionId: text(item.id),
    name: text(item.name) || "未命名",
    modelId: text(item.modelId) || "模型 ID 未返回",
    baseUrl: text(item.baseUrl),
    secretRef: text(item.secretRef),
    version: text(item.version) || "1",
    active: item.active === true,
    lane: laneOf(item.caseType),
    timeoutSeconds: asNumber(item.timeoutSeconds) ?? 60,
    maxTokens: asNumber(item.maxTokens),
    temperature: asNumber(item.temperature),
    maxConcurrency: asNumber(item.maxConcurrency) ?? 1,
    capabilities: Array.isArray(item.capabilities)
      ? item.capabilities.map(text).filter(Boolean)
      : ["CHAT", "STRUCTURED_OUTPUT"],
    extraParams: asRecord(item.extraParams) ?? {},
  };
}
