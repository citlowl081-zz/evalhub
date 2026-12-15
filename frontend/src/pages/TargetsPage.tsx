import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Input, Select, Space, Table } from "antd";
import { useState } from "react";
import { api, type JsonRecord } from "../api/client";
import { QueryState, SafeJson, SafeText } from "../components/States";
import { errorPresentation, executionClassLabel, text } from "../lib/display";
import { useSession } from "../session";
import { ConnectWizard } from "../targets/ConnectWizard";
import { CustomsConnect } from "../targets/CustomsConnect";
import { stepsFor } from "../targets/connectFlow";

const ADAPTERS = [
  { value: "deterministic-bm25-rag", label: "确定性 BM25 RAG", capabilities: ["RETRIEVAL"] },
  { value: "scripted-agent", label: "确定性脚本 Agent", capabilities: ["TOOLS", "TRACE"] },
  { value: "advanced-rag", label: "Advanced RAG Demo", capabilities: ["RETRIEVAL"] },
];

export function TargetsPage() {
  const [busy,setBusy] = useState("");
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [selected, setSelected] = useState<JsonRecord | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [customsOpen, setCustomsOpen] = useState(false);
  const providers = useQuery({
    queryKey: ["model-providers", projectId],
    queryFn: ({ signal }) => api.listModelProviders(token, projectId, signal),
  });
  const targets = useQuery({
    queryKey: ["targets", projectId],
    queryFn: ({ signal }) => api.listTargets(token, projectId, signal),
  });
  const versions = useQuery({
    queryKey: ["target-versions", projectId, text(selected?.id)],
    enabled: Boolean(selected?.id),
    queryFn: ({ signal }) => api.listVersions(token, projectId, "targets", text(selected?.id), signal),
  });
  const detailId = text(versions.data?.[0]?.id);
  const detail = useQuery({
    queryKey: ["target-version", projectId, detailId],
    enabled: Boolean(detailId),
    queryFn: ({ signal }) => api.getTargetVersion(token, projectId, detailId, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>被测系统</h1>
          <p>外部项目按同一条流程接入。换项目时只改接口地址和字段对照。页面不提供任意代码执行。</p>
        </div>
        <div>
          <Button onClick={() => setCustomsOpen(true)}>连接海关后台</Button>
          <Button type="primary" style={{ marginLeft: 8 }} onClick={() => setWizardOpen(true)}>接入外部系统</Button>
        </div>
      </div>
      <ol className="connect-steps">
        {stepsFor("http").map((item) => (
          <li key={item.id}>
            <strong>{item.title}</strong>
            <span>{item.detail}</span>
          </li>
        ))}
      </ol>
      <p className="muted">内置示例只登记平台自带的确定性适配器，不连接外部项目。</p>
      {notice ? <Alert type="success" showIcon message={notice} style={{ marginBottom: 12 }} /> : null}
      {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
      <Form
        layout="inline"
        style={{ marginBottom: 16 }}
        onFinish={async (values: { name: string; targetType: string; adapterName: string }) => {
          setError(null);
          const adapter = ADAPTERS.find((item) => item.value === values.adapterName);
          const adapterConfig: JsonRecord = {};
          if (values.adapterName === "advanced-rag") {
            adapterConfig.retrieval_strategy = "bm25";
          }
          if (busy) return;
          setBusy("create");
          try {
            const target = await api.createTarget(token, projectId, {
              name: values.name,
              targetType: values.targetType,
            });
            await api.createTargetVersion(token, projectId, text(target.id), {
              adapterName: values.adapterName,
              adapterConfig,
              capabilities: adapter?.capabilities ?? [],
              publish: true,
            });
            setNotice(`${values.name} 已登记为 ${executionClassLabel(values.adapterName === "deterministic-bm25-rag" || values.adapterName === "scripted-agent" ? "DETERMINISTIC_TEST_DOUBLE" : "EXTERNAL_UNVALIDATED")}`);
            await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {setBusy("");}
        }}
      >
        <Form.Item name="name" rules={[{ required: true }]}><Input placeholder="名称" /></Form.Item>
        <Form.Item name="targetType" initialValue="RAG">
          <Select style={{ width: 120 }} options={["RAG", "AGENT", "LLM"].map((value) => ({ value, label: value }))} />
        </Form.Item>
        <Form.Item name="adapterName" initialValue="deterministic-bm25-rag">
          <Select style={{ width: 240 }} options={ADAPTERS.map((item) => ({ value: item.value, label: item.label }))} />
        </Form.Item>
        <Button htmlType="submit">登记内置示例</Button>
      </Form>
      <QueryState isLoading={targets.isLoading} error={targets.error} empty={(targets.data?.length ?? 0) === 0}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={targets.data ?? []}
          pagination={false}
          onRow={(row) => ({ onClick: () => setSelected(row) })}
          columns={[
            { title: "名称", dataIndex: "name", render: (value) => <SafeText value={value} /> },
            { title: "类型", dataIndex: "targetType" },
          ]}
        />
      </QueryState>
      {detail.data ? (
        <Space direction="vertical" style={{ marginTop: 16, width: "100%" }}>
          <Alert
            type={detail.data.executionClass === "DETERMINISTIC_TEST_DOUBLE" ? "warning" : "info"}
            showIcon
            message={executionClassLabel(detail.data.executionClass)}
            description={detail.data.workerExecutable ? "Worker 可以执行该 Adapter。" : "Worker 当前不能执行该 Adapter。"}
          />
          <SafeJson value={detail.data} />
          <Button
            loading={busy==="test"} disabled={!!busy}
            onClick={async () => {
              setBusy("test");
              setError(null);
              try {
                const result = await api.testTarget(token, projectId, text(detail.data?.targetId), text(detail.data?.id));
                setNotice(`连接测试：${text(result.status)} ${text(result.message)}`);
              } catch (caught) {
                setError(errorPresentation(caught).detail);
              } finally {setBusy("");}
            }}
          >
            连接测试
          </Button>
        </Space>
      ) : null}
      <CustomsConnect
        token={token}
        projectId={projectId}
        open={customsOpen}
        onClose={() => setCustomsOpen(false)}
        onConnected={(message) => {
          setNotice(message);
          void queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
        }}
        onError={setError}
      />
      <ConnectWizard
        open={wizardOpen}
        token={token}
        projectId={projectId}
        providers={providers.data ?? []}
        onClose={() => setWizardOpen(false)}
        onCreated={(message) => {
          setNotice(message);
          setWizardOpen(false);
          void queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
        }}
      />
    </div>
  );
}
