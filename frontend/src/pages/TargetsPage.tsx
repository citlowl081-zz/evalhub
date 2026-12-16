import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Form, Input, Popconfirm, Select, Table, Tag } from "antd";
import { useState } from "react";
import { api, type JsonRecord } from "../api/client";
import { DeleteButton } from "../components/DeleteButton";
import { QueryState, SafeText } from "../components/States";
import { asRecord, errorPresentation, executionClassLabel, text } from "../lib/display";
import { toast } from "../lib/toast";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";
import { ConnectWizard } from "../targets/ConnectWizard";
import {
  canonicalTargetName,
  connectionSummary,
  targetFace,
  targetTypeLabel,
} from "../targets/connectFlow";

const ADAPTERS = [
  { value: "deterministic-bm25-rag", label: "确定性 BM25 知识库", targetType: "RAG", capabilities: ["RETRIEVAL"] },
  { value: "scripted-agent", label: "确定性脚本 Agent", targetType: "AGENT", capabilities: ["TOOLS", "TRACE"] },
  { value: "advanced-rag", label: "内置知识库示例", targetType: "RAG", capabilities: ["RETRIEVAL"] },
];

export const TARGET_TABLE_COLUMNS = {
  name: 230,
  type: 96,
  method: 104,
  address: 246,
  source: 136,
  recent: 200,
  actions: 268,
} as const;

export const TARGET_TABLE_SCROLL_X = Object.values(TARGET_TABLE_COLUMNS).reduce(
  (sum, width) => sum + width,
  0,
);

type Probe = { tone: "ok" | "bad" | "neutral"; text: string };

export function TargetsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [probes, setProbes] = useState<Record<string, Probe>>({});
  const [builtinOpen, setBuiltinOpen] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [versionEditor, setVersionEditor] = useState<{
    target: JsonRecord;
    version: JsonRecord;
  } | null>(null);
  const targets = useQuery({
    queryKey: ["targets", projectId],
    queryFn: ({ signal }) => api.listTargets(token, projectId, signal),
  });
  const listed = (targets.data ?? []).filter(
    (row) => !platform || projectPlatform(text(row.targetType)) === platform,
  );
  const adapters = ADAPTERS.filter((item) => !platform || item.targetType === platform);
  const faces = useQuery({
    queryKey: ["target-faces", projectId, listed.map((row) => text(row.id)).join("|")],
    enabled: listed.length > 0,
    queryFn: async ({ signal }) => {
      const pairs = await Promise.all(
        listed.map(async (row) => {
          const id = text(row.id);
          const versions = await api.listVersions(token, projectId, "targets", id, signal);
          const versionId = text(versions[0]?.id);
          if (!versionId) {
            return [id, null] as const;
          }
          return [id, await api.getTargetVersion(token, projectId, versionId, signal)] as const;
        }),
      );
      return Object.fromEntries(pairs);
    },
  });

  async function removeTarget(row: JsonRecord) {
    const name =
      text(row.displayName) ||
      canonicalTargetName(row.name, row.targetType) ||
      "这个系统";
    try {
      await api.deleteTarget(token, projectId, text(row.id));
      toast(`已删除 ${name}`);
      await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["target-faces", projectId] });
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    }
  }

  async function testConnection(row: JsonRecord) {
    const targetId = text(row.id);
    const name =
      text(row.displayName) ||
      canonicalTargetName(row.name, row.targetType) ||
      "这个系统";
    setTestingId(targetId);
    try {
      const versions = await api.listVersions(token, projectId, "targets", targetId);
      const versionId = text(versions[0]?.id);
      if (!versionId) {
        setProbes((current) => ({ ...current, [targetId]: { tone: "bad", text: "还没有已发布的版本" } }));
        return;
      }
      const result = await api.testTarget(token, projectId, targetId, versionId);
      const status = text(result.status);
      setProbes((current) => ({
        ...current,
        [targetId]: {
          tone: status === "PASSED" ? "ok" : status === "NOT_APPLICABLE" ? "neutral" : "bad",
          text: connectionSummary(result),
        },
      }));
    } catch (caught) {
      setProbes((current) => ({
        ...current,
        [targetId]: { tone: "bad", text: errorPresentation(caught).detail },
      }));
      toast(`${name}的连接测试没有完成。`, "bad");
    } finally {
      setTestingId(null);
    }
  }

  async function cloneVersion(row: JsonRecord) {
    const detail = faces.data?.[text(row.id)];
    if (!detail) {
      toast("还没有可发布的版本", "bad");
      return;
    }
    const displayName = text(row.displayName) || canonicalTargetName(row.name, row.targetType);
    try {
      const created = await api.createTargetVersion(token, projectId, text(row.id), {
        adapterName: text(detail.adapterName),
        adapterConfig: asRecord(detail.adapterConfig) ?? {},
        capabilities: Array.isArray(detail.capabilities) ? detail.capabilities : [],
        publish: true,
      });
      toast(`${displayName} 已发布 v${text(created.version)}`);
      await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["target-faces", projectId] });
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    }
  }

  function releaseVersion(row: JsonRecord) {
    const detail = faces.data?.[text(row.id)];
    if (!detail) {
      toast("还没有可发布的版本", "bad");
      return;
    }
    const adapter = text(detail.adapterName);
    if (adapter === "electric-kb" || adapter === "customs-gateway") {
      setVersionEditor({ target: row, version: detail });
      return;
    }
    void cloneVersion(row);
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>被测系统</h1>
          <p>
            {platform
              ? `当前项目只显示${platformLabel(platform)}被测系统。`
              : "这里列出当前项目已经接入的系统。"}
            换系统时走右上角的接入，填写地址和账号变量。
          </p>
        </div>
        <div>
          {platform !== "LLM" ? (
            <Button type="primary" onClick={() => setWizardOpen(true)}>
              接入外部系统
            </Button>
          ) : null}
        </div>
      </div>
      <div className="target-board">
        <section className="manage-block">
          <div className="panel-head">
            <div>
              <h2>已接入</h2>
              <p className="muted">连接测试在右侧。结果写在这一行，不展开配置。</p>
            </div>
          </div>
          <QueryState
            isLoading={targets.isLoading}
            error={targets.error}
            empty={listed.length === 0}
            emptyText={platform ? `当前项目还没有${platformLabel(platform)}被测系统` : "还没有被测系统"}
          >
            <Table
              rowKey={(row) => text(row.id)}
              tableLayout="fixed"
              scroll={{ x: TARGET_TABLE_SCROLL_X }}
              dataSource={listed}
              pagination={false}
              columns={[
                {
                  title: "名称",
                  width: TARGET_TABLE_COLUMNS.name,
                  render: (_value: unknown, row: JsonRecord) => {
                    const displayName =
                      text(row.displayName) || canonicalTargetName(row.name, row.targetType);
                    const detail = faces.data?.[text(row.id)];
                    return (
                      <span className="target-name">
                        <SafeText value={displayName} />
                        {detail?.version ? <Tag>v{text(detail.version)}</Tag> : null}
                      </span>
                    );
                  },
                },
                {
                  title: "类型",
                  dataIndex: "targetType",
                  width: TARGET_TABLE_COLUMNS.type,
                  render: (value) => targetTypeLabel(value),
                },
                {
                  title: "接法",
                  width: TARGET_TABLE_COLUMNS.method,
                  render: (_value: unknown, row: JsonRecord) => faceOf(faces.data, row).method,
                },
                {
                  title: "地址",
                  width: TARGET_TABLE_COLUMNS.address,
                  render: (_value: unknown, row: JsonRecord) => (
                    <span className="target-address">{faceOf(faces.data, row).address}</span>
                  ),
                },
                {
                  title: "来源",
                  width: TARGET_TABLE_COLUMNS.source,
                  render: (_value: unknown, row: JsonRecord) => faceOf(faces.data, row).source,
                },
                {
                  title: "最近测试",
                  width: TARGET_TABLE_COLUMNS.recent,
                  render: (_value: unknown, row: JsonRecord) => {
                    const probe = probes[text(row.id)];
                    if (testingId === text(row.id)) {
                      return <span className="target-result">测试中</span>;
                    }
                    if (!probe) {
                      return <span className="target-result">还没测过</span>;
                    }
                    return <span className={`target-result is-${probe.tone}`}>{probe.text}</span>;
                  },
                },
                {
                  title: "操作",
                  width: TARGET_TABLE_COLUMNS.actions,
                  align: "right",
                  render: (_value: unknown, row: JsonRecord) => {
                    const adapter = text(faces.data?.[text(row.id)]?.adapterName);
                    const versionDisabled = !faces.data?.[text(row.id)];
                    return (
                      <span className="table-actions">
                        <Button size="small" loading={testingId === text(row.id)} onClick={() => void testConnection(row)}>
                          连接测试
                        </Button>
                        {adapter === "electric-kb" || adapter === "customs-gateway" ? (
                          <Button
                            size="small"
                            disabled={versionDisabled}
                            onClick={() => releaseVersion(row)}
                          >
                            发布新版本
                          </Button>
                        ) : (
                          <Popconfirm
                            title="用当前配置发布一个新版本？"
                            description="旧版本和已有运行不变。外部系统升级后，用新版本发起回归测评。"
                            onConfirm={() => cloneVersion(row)}
                          >
                            <Button size="small" disabled={versionDisabled}>
                              发布新版本
                            </Button>
                          </Popconfirm>
                        )}
                        <DeleteButton
                          title={`删除 ${text(row.displayName) || text(row.name) || "这个系统"}？`}
                          description="确认后只删除这条接入记录。已经被测评用过的系统会拒绝删除。"
                          onConfirm={() => removeTarget(row)}
                        />
                      </span>
                    );
                  },
                },
              ]}
            />
          </QueryState>
        </section>
        {adapters.length > 0 ? (
          <section>
            <Button type="link" style={{ paddingLeft: 0 }} onClick={() => setBuiltinOpen((open) => !open)}>
              {builtinOpen ? "收起内置示例" : "登记内置示例"}
            </Button>
            <p className="muted">内置示例只登记平台自带的确定性适配器，不连接外部项目。</p>
            {builtinOpen ? (
            <Form
              layout="inline"
              style={{ marginTop: 12 }}
              onFinish={async (values: { name: string; adapterName: string }) => {
                const adapter = adapters.find((item) => item.value === values.adapterName);
                const adapterConfig: JsonRecord = {};
                if (values.adapterName === "advanced-rag") {
                  adapterConfig.retrieval_strategy = "bm25";
                }
                const targetType = adapter?.targetType ?? adapters[0]?.targetType ?? "RAG";
                const displayName = canonicalTargetName(values.name, targetType);
                try {
                  const target = await api.createTarget(token, projectId, {
                    name: displayName,
                    targetType,
                  });
                  await api.createTargetVersion(token, projectId, text(target.id), {
                    adapterName: values.adapterName,
                    adapterConfig,
                    capabilities: adapter?.capabilities ?? [],
                    publish: true,
                  });
                  const source =
                    values.adapterName === "deterministic-bm25-rag" || values.adapterName === "scripted-agent"
                      ? "DETERMINISTIC_TEST_DOUBLE"
                      : "EXTERNAL_UNVALIDATED";
                  toast(`${displayName} 已登记为 ${executionClassLabel(source)}`);
                  setBuiltinOpen(false);
                  await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
                } catch (caught) {
                  toast(errorPresentation(caught).detail, "bad");
                }
              }}
            >
              <Form.Item name="name" rules={[{ required: true }]}>
                <Input placeholder="业务名称，例如 内置检索" />
              </Form.Item>
              <Form.Item name="adapterName" initialValue={adapters[0]?.value}>
                <Select style={{ width: 240 }} options={adapters.map((item) => ({ value: item.value, label: item.label }))} />
              </Form.Item>
              <Button htmlType="submit">登记</Button>
            </Form>
            ) : null}
          </section>
        ) : null}
      </div>
      <ConnectWizard
        open={wizardOpen}
        token={token}
        projectId={projectId}
        platform={platform}
        onClose={() => setWizardOpen(false)}
        onCreated={(message, connected) => {
          toast(message, connected ? undefined : "bad");
          if (connected) {
            setWizardOpen(false);
          }
          void queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
        }}
      />
      <ConnectWizard
        open={Boolean(versionEditor)}
        token={token}
        projectId={projectId}
        platform={platform}
        target={versionEditor?.target}
        version={versionEditor?.version}
        onClose={() => setVersionEditor(null)}
        onCreated={(message, connected) => {
          toast(message, connected ? undefined : "bad");
          if (connected) {
            setVersionEditor(null);
          }
          void queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
          void queryClient.invalidateQueries({ queryKey: ["target-faces", projectId] });
        }}
      />
    </div>
  );
}

function faceOf(faces: Record<string, JsonRecord | null> | undefined, row: JsonRecord) {
  if (!faces) {
    return { method: "读取中", address: "读取中", source: "读取中" };
  }
  return targetFace(faces[text(row.id)] ?? null);
}
