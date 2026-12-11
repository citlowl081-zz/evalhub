import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Drawer, Form, Input, Select, Space, Table, Upload } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { QueryState, SafeJson, SafeText } from "../components/States";
import { asRecord, errorPresentation, reviewStatusLabel, text } from "../lib/display";
import { useSession } from "../session";

export function DatasetsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [showReference, setShowReference] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const versions = useQuery({
    queryKey: ["dataset-versions", projectId, datasetId],
    enabled: Boolean(datasetId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, "datasets", datasetId ?? "", signal),
  });
  const cases = useQuery({
    queryKey: ["cases", projectId, versionId, page],
    enabled: Boolean(versionId),
    queryFn: ({ signal }) => api.listCases(token, projectId, versionId ?? "", page, signal),
  });
  const evaluationView = useQuery({
    queryKey: ["evaluation-view", projectId, versionId],
    enabled: Boolean(versionId && showReference),
    queryFn: ({ signal }) => api.evaluationView(token, projectId, versionId ?? "", signal),
  });

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["datasets", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["dataset-versions", projectId] });
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>数据集</h1>
          <p>已发布版本不能在原版本上修改。普通预览不返回黄金答案；参考答案只在评测查看侧打开。</p>
        </div>
      </div>
      {message ? <Alert type="success" showIcon message={message} style={{ marginBottom: 12 }} /> : null}
      {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
      <Space align="start" size={24} style={{ marginBottom: 16 }}>
        <Form
          layout="vertical"
          onFinish={async (values: { name: string; kind: string; description?: string }) => {
            setError(null);
            try {
              await api.createDataset(token, projectId, values);
              setMessage(`已创建数据集 ${values.name}`);
              await refresh();
            } catch (caught) {
              setError(errorPresentation(caught).detail);
            }
          }}
        >
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="kind" label="类型" initialValue="CANDIDATE">
            <Select options={["CANDIDATE", "CUSTOM", "GOLDEN"].map((value) => ({ value, label: value }))} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input />
          </Form.Item>
          <Button htmlType="submit" type="primary">创建数据集</Button>
        </Form>
        <Form
          layout="vertical"
          onFinish={async (values: { datasetId: string; caseType: string; publish: boolean; file: { originFileObj: File }[] }) => {
            const file = values.file?.[0]?.originFileObj;
            if (!file) {
              return;
            }
            if (file.size > 10 * 1024 * 1024) {
              setError("文件超过 10MB");
              return;
            }
            const form = new FormData();
            form.set("file", file);
            form.set("caseType", values.caseType);
            form.set("publish", String(values.publish));
            setError(null);
            try {
              const imported = await api.importDataset(token, projectId, values.datasetId, form);
              setMessage(`已导入版本 ${text(imported.id)}`);
              setDatasetId(values.datasetId);
              setVersionId(text(imported.id));
              await refresh();
            } catch (caught) {
              setError(errorPresentation(caught).detail);
            }
          }}
        >
          <Form.Item name="datasetId" label="导入到" rules={[{ required: true }]}>
            <Select
              options={(datasets.data?.data ?? []).map((item) => ({
                value: text(item.id),
                label: text(item.name),
              }))}
            />
          </Form.Item>
          <Form.Item name="caseType" label="样本类型" initialValue="RAG">
            <Select options={["RAG", "AGENT", "LLM"].map((value) => ({ value, label: value }))} />
          </Form.Item>
          <Form.Item name="publish" label="导入后" initialValue={false}>
            <Select options={[{ value: false, label: "保存为草稿" }, { value: true, label: "发布并冻结" }]} />
          </Form.Item>
          <Form.Item name="file" label="JSON / JSONL / CSV" valuePropName="fileList" getValueFromEvent={(event) => event?.fileList ?? []} rules={[{ required: true }]}>
            <Upload beforeUpload={() => false} maxCount={1} accept=".json,.jsonl,.csv">
              <Button>选择文件</Button>
            </Upload>
          </Form.Item>
          <Button htmlType="submit">导入新版本</Button>
        </Form>
      </Space>
      <QueryState isLoading={datasets.isLoading} error={datasets.error} empty={(datasets.data?.data.length ?? 0) === 0}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={datasets.data?.data ?? []}
          pagination={false}
          onRow={(row) => ({ onClick: () => { setDatasetId(text(row.id)); setVersionId(null); } })}
          columns={[
            { title: "名称", dataIndex: "name", render: (value) => <SafeText value={value} /> },
            { title: "类型", dataIndex: "kind", render: (value) => text(value) },
            { title: "说明", dataIndex: "description", render: (value) => <SafeText value={value} /> },
          ]}
        />
      </QueryState>
      {datasetId ? (
        <Table
          style={{ marginTop: 16 }}
          rowKey={(row) => text(row.id)}
          loading={versions.isLoading}
          dataSource={versions.data ?? []}
          pagination={false}
          onRow={(row) => ({ onClick: () => { setVersionId(text(row.id)); setPage(1); } })}
          columns={[
            { title: "版本", dataIndex: "version" },
            { title: "状态", dataIndex: "status", render: (value) => text(value) },
            { title: "创建时间", dataIndex: "createdAt", render: (value) => text(value) },
            {
              title: "操作",
              render: (_value, row) =>
                text(row.status) === "PUBLISHED" ? (
                  "已冻结"
                ) : (
                  <Button
                    size="small"
                    onClick={async (event) => {
                      event.stopPropagation();
                      try {
                        await api.publishDataset(token, projectId, datasetId, text(row.id));
                        setMessage("版本已发布，不能再原地修改");
                        await queryClient.invalidateQueries({ queryKey: ["dataset-versions", projectId, datasetId] });
                      } catch (caught) {
                        setError(errorPresentation(caught).detail);
                      }
                    }}
                  >
                    发布
                  </Button>
                ),
            },
          ]}
        />
      ) : null}
      {versionId ? (
        <>
          <Space style={{ margin: "12px 0" }}>
            <Button onClick={() => setShowReference(true)}>打开评测查看侧</Button>
          </Space>
          <QueryState isLoading={cases.isLoading} error={cases.error}>
            <Table
              rowKey={(row) => text(row.id)}
              dataSource={cases.data?.data ?? []}
              pagination={{
                current: page,
                pageSize: 20,
                total: cases.data?.pagination.total,
                onChange: setPage,
                showSizeChanger: false,
              }}
              columns={[
                { title: "Case", dataIndex: "caseKey" },
                { title: "类型", dataIndex: "caseType" },
                {
                  title: "审核",
                  render: (_value, row) => reviewStatusLabel(asRecord(row.metadata)?.reviewStatus),
                },
                { title: "标签", render: (_value, row) => <SafeText value={JSON.stringify(asRecord(row.metadata)?.tags ?? [])} /> },
                { title: "输入", render: (_value, row) => <SafeText value={text(asRecord(row.targetInput)?.query)} /> },
              ]}
            />
          </QueryState>
        </>
      ) : null}
      <Drawer title="评测查看侧 · 参考答案与预期终态" open={showReference} width={640} onClose={() => setShowReference(false)}>
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message="这些字段只供评测查看，不会随 Target 请求发给被测系统。"
        />
        <QueryState isLoading={evaluationView.isLoading} error={evaluationView.error}>
          {(Array.isArray(evaluationView.data?.cases) ? evaluationView.data.cases : []).map((item) => {
            const row = asRecord(item);
            return (
              <section key={text(row?.caseKey)} style={{ marginBottom: 16 }}>
                <strong>{text(row?.caseKey)}</strong>
                <p>{reviewStatusLabel(asRecord(row?.metadata)?.reviewStatus)}</p>
                <SafeJson value={row?.evaluationContext} />
              </section>
            );
          })}
        </QueryState>
      </Drawer>
    </div>
  );
}
