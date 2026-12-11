import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Input, InputNumber, Select, Space } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { SafeJson } from "../components/States";
import { errorPresentation, text } from "../lib/display";
import { useSession } from "../session";

export function ModelsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<unknown>(null);
  const providers = useQuery({
    queryKey: ["providers", projectId],
    queryFn: ({ signal }) => api.listModelProviders(token, projectId, signal),
  });
  const judges = useQuery({
    queryKey: ["judges", projectId],
    queryFn: ({ signal }) => api.listJudgeConfigs(token, projectId, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>模型与 Judge</h1>
          <p>浏览器只保存 SecretRef，例如 env://EVALHUB_JUDGE_API_KEY。不要把真实 API Key 填进页面、环境变量或日志。</p>
        </div>
      </div>
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 12 }}
        message="Embedding 和 Reranker 只展示已登记的 Provider。没有对应配置时，不依赖它们的任务仍可运行。"
      />
      {notice ? <Alert type="success" message={notice} style={{ marginBottom: 12 }} /> : null}
      {error ? <Alert type="error" message={error} style={{ marginBottom: 12 }} /> : null}
      <Form
        layout="vertical"
        style={{ maxWidth: 720 }}
        onFinish={async (values: {
          name: string;
          purpose: string;
          baseUrl: string;
          modelId: string;
          secretRef: string;
          timeoutSeconds: number;
          temperature?: number;
          maxTokens?: number;
        }) => {
          if (!values.secretRef.startsWith("env://") && !values.secretRef.startsWith("secret://")) {
            setError("SecretRef 必须以 env:// 或 secret:// 开头");
            return;
          }
          setError(null);
          try {
            const provider = await api.createModelProvider(token, projectId, {
              name: values.name,
              purpose: values.purpose,
            });
            const version = await api.createModelProviderVersion(token, projectId, text(provider.id), {
              providerName: "openai-compatible",
              baseUrl: values.baseUrl,
              modelId: values.modelId,
              secretRef: values.secretRef,
              timeoutSeconds: values.timeoutSeconds,
              temperature: values.temperature ?? null,
              maxTokens: values.maxTokens ?? null,
              maxConcurrency: 2,
              maxRetries: 1,
              allowedHosts: [],
              capabilities: values.purpose === "EMBEDDING" ? ["EMBEDDING"] : values.purpose === "RERANKER" ? ["RERANK"] : ["CHAT"],
              extraParams: {},
            });
            if (values.purpose === "JUDGE") {
              await api.createJudgeConfig(token, projectId, {
                name: `${values.name}-judge`,
                providerVersionId: text(version.id),
                model: values.modelId,
                promptTemplate: "Score the answer.\nanswer={answer}",
                generationParams: {},
                responseSchema: { type: "object", properties: { score: { type: "number" } }, required: ["score"] },
              });
            }
            setNotice("配置已保存。连接测试不会把密钥回显到页面。");
            setDetail(version);
            await queryClient.invalidateQueries({ queryKey: ["providers", projectId] });
            await queryClient.invalidateQueries({ queryKey: ["judges", projectId] });
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          }
        }}
      >
        <Form.Item name="name" label="名称" rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="purpose" label="用途" initialValue="JUDGE">
          <Select options={["TARGET", "JUDGE", "EMBEDDING", "RERANKER"].map((value) => ({ value, label: value }))} />
        </Form.Item>
        <Form.Item name="baseUrl" label="Base URL" rules={[{ required: true }]}><Input placeholder="https://model.internal/v1" /></Form.Item>
        <Form.Item name="modelId" label="模型 ID" rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="secretRef" label="SecretRef" rules={[{ required: true }]}><Input placeholder="env://EVALHUB_JUDGE_API_KEY" autoComplete="off" /></Form.Item>
        <Form.Item name="timeoutSeconds" label="超时（秒）" initialValue={60}><InputNumber min={1} max={600} /></Form.Item>
        <Form.Item name="temperature" label="temperature"><InputNumber min={0} max={2} step={0.1} /></Form.Item>
        <Form.Item name="maxTokens" label="max tokens"><InputNumber min={1} /></Form.Item>
        <Button type="primary" htmlType="submit">保存配置</Button>
      </Form>
      <h2>已登记 Provider</h2>
      <ul>
        {(providers.data ?? []).map((item) => (
          <li key={text(item.id)}>
            {text(item.name)} · {text(item.purpose)} · {text(item.id)}
            <Button
              size="small"
              style={{ marginLeft: 8 }}
              onClick={async () => {
                const versions = await api.listVersions(token, projectId, "model-providers", text(item.id));
                const versionId = text(versions[0]?.id);
                if (!versionId) {
                  setError("没有可用版本");
                  return;
                }
                try {
                  setDetail(await api.testModelProvider(token, projectId, versionId));
                } catch (caught) {
                  setError(errorPresentation(caught).detail);
                }
              }}
            >
              连接测试
            </Button>
          </li>
        ))}
      </ul>
      <h2>Judge 配置</h2>
      <Space direction="vertical">
        {(judges.data ?? []).map((item) => (
          <span key={text(item.id)}>
            {text(item.name)} · {text(item.model)} · {text(item.id)}
            <Button
              size="small"
              onClick={async () => {
                try {
                  setDetail(await api.testJudge(token, projectId, text(item.id)));
                } catch (caught) {
                  setError(errorPresentation(caught).detail);
                }
              }}
            >
              测试 Judge
            </Button>
          </span>
        ))}
      </Space>
      {detail ? <SafeJson value={detail} /> : null}
    </div>
  );
}
