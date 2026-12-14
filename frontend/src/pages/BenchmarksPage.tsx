import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Input, InputNumber, Select, Space } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { SafeJson } from "../components/States";
import { errorPresentation, text } from "../lib/display";
import { useSession } from "../session";

export function BenchmarksPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<unknown>(null);
  const [form] = Form.useForm();
  const [busy,setBusy] = useState("");
  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const benchmarks = useQuery({
    queryKey: ["benchmarks", projectId],
    queryFn: ({ signal }) => api.listBenchmarks(token, projectId, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>Benchmark</h1>
          <p>版本发布后冻结数据集、指标和重复次数。创建前可以先做兼容性检查。</p>
        </div>
      </div>
      {notice ? <Alert type="success" message={notice} style={{ marginBottom: 12 }} /> : null}
      {error ? <Alert type="error" message={error} style={{ marginBottom: 12 }} /> : null}
      <Form
        form={form}
        layout="vertical"
        style={{ maxWidth: 720 }}
        onFinish={async (values: {
          name: string;
          benchmarkType: string;
          datasetId: string;
          datasetVersionId: string;
          evaluatorNames: string[];
          trialsPerCase: number;
          ragMode?: string;
          targetVersionId?: string;
        }) => {
          if (busy) return;
          setBusy("create");
          setError(null);
          try {
            const benchmark = await api.createBenchmark(token, projectId, {
              name: values.name,
              benchmarkType: values.benchmarkType,
            });
            const version = await api.createBenchmarkVersion(token, projectId, text(benchmark.id), {
              datasetVersionId: values.datasetVersionId,
              evaluatorNames: values.evaluatorNames,
              trialsPerCase: values.trialsPerCase,
              thresholdPolicy: {},
              ragMode: values.ragMode || null,
              publish: true,
            });
            setNotice(`已冻结 Benchmark 版本 ${text(version.id)}`);
            setPreview(version);
            await queryClient.invalidateQueries({ queryKey: ["benchmarks", projectId] });
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {setBusy("");}
        }}
      >
        <Form.Item name="name" label="名称" rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="benchmarkType" label="类型" initialValue="RAG">
          <Select options={["RAG", "AGENT", "MIXED"].map((value) => ({ value, label: value }))} />
        </Form.Item>
        <DatasetVersionFields datasets={datasets.data?.data ?? []} token={token} projectId={projectId} />
        <Form.Item name="evaluatorNames" label="指标" rules={[{ required: true }]}>
          <Select
            mode="multiple"
            options={(evaluators.data ?? []).map((item) => ({ value: text(item.name), label: text(item.name) }))}
          />
        </Form.Item>
        <Form.Item name="trialsPerCase" label="每条样本重复次数" initialValue={1}>
          <InputNumber min={1} max={20} />
        </Form.Item>
        <Form.Item name="ragMode" label="RAG 模式">
          <Select
            allowClear
            options={["RETRIEVAL_ONLY", "GENERATION_ONLY", "END_TO_END"].map((value) => ({ value, label: value }))}
          />
        </Form.Item>
        <Form.Item name="targetVersionId" label="兼容性检查使用的 TargetVersion">
          <Input placeholder="可选，填写已发布 TargetVersion ID" />
        </Form.Item>
        <Space>
          <Button disabled={!!busy} loading={busy==="create"} type="primary" htmlType="submit">创建并冻结</Button>
          <Button
            disabled={!!busy} loading={busy==="check"}
            htmlType="button"
            onClick={async () => {
              const values = form.getFieldsValue() as {
                name?: string;
                benchmarkType?: string;
                datasetVersionId?: string;
                evaluatorNames?: string[];
                trialsPerCase?: number;
                ragMode?: string;
                targetVersionId?: string;
              };
              if (!values.targetVersionId || !values.datasetVersionId || !values.evaluatorNames?.length) {
                setError("兼容性检查需要数据集版本、指标和 TargetVersion");
                return;
              }
              setBusy("check");
              setError(null);
              try {
                const benchmark = await api.createBenchmark(token, projectId, {
                  name: `${values.name ?? "benchmark"}-check`,
                  benchmarkType: values.benchmarkType || "MIXED",
                });
                const version = await api.createBenchmarkVersion(token, projectId, text(benchmark.id), {
                  datasetVersionId: values.datasetVersionId,
                  evaluatorNames: values.evaluatorNames,
                  trialsPerCase: values.trialsPerCase || 1,
                  thresholdPolicy: {},
                  ragMode: values.ragMode || null,
                  publish: false,
                });
                const mode = values.ragMode ? "rag" : "agent";
                const result = await api.checkCompatibility(token, projectId, mode, {
                  benchmarkVersionId: text(version.id),
                  targetVersionId: values.targetVersionId,
                  ragMode: values.ragMode || null,
                });
                setPreview(result);
                await queryClient.invalidateQueries({queryKey:["benchmarks",projectId]});
                setNotice("兼容性检查已返回。这次检查会留下一个未发布的 Benchmark 草稿。");
              } catch (caught) {
                setError(errorPresentation(caught).detail);
              } finally {setBusy("");}
            }}
          >
            先检查兼容性
          </Button>
        </Space>
      </Form>
      <h2>已有 Benchmark</h2>
      <ul>
        {(benchmarks.data ?? []).map((item) => (
          <li key={text(item.id)}>{text(item.name)} · {text(item.benchmarkType)} · {text(item.id)}</li>
        ))}
      </ul>
      {preview ? <SafeJson value={preview} /> : null}
    </div>
  );
}

function DatasetVersionFields({
  datasets,
  token,
  projectId,
}: {
  datasets: { id?: unknown; name?: unknown }[];
  token: string;
  projectId: string;
}) {
  const [datasetId, setDatasetId] = useState("");
  const versions = useQuery({
    queryKey: ["dataset-versions", projectId, datasetId],
    enabled: Boolean(datasetId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, "datasets", datasetId, signal),
  });
  return (
    <>
      <Form.Item label="数据集">
        <Select
          value={datasetId || undefined}
          onChange={setDatasetId}
          options={datasets.map((item) => ({ value: text(item.id), label: text(item.name) }))}
        />
      </Form.Item>
      <Form.Item name="datasetVersionId" label="数据集版本" rules={[{ required: true }]}>
        <Select
          options={(versions.data ?? []).map((item) => ({
            value: text(item.id),
            label: `v${text(item.version)} · ${text(item.status)}`,
          }))}
        />
      </Form.Item>
    </>
  );
}
