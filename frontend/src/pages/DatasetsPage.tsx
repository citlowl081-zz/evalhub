import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Drawer, Form, Input, Modal, Popconfirm, Select, Table } from "antd";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState, SafeJson } from "../components/States";
import {
  DATASET_LANES,
  categoryOf,
  datasetTaskLane,
  normalizedSourceKind,
  sourceKindOptions,
  type DatasetListItem,
} from "../datasets/catalog";
import { DatasetSetupModal } from "../datasets/DatasetSetupModal";
import { asRecord, errorPresentation, reviewStatusLabel, text } from "../lib/display";
import { toast } from "../lib/toast";
import { projectViews } from "../projects/groupProjects";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

type StructureCase = {
  id: string;
  caseKey: string;
  caseType: string;
  path: string;
  query: string;
  fields: { name: string; value: string; editable: boolean }[];
  attachment: { filename: string; attached: boolean } | null;
  evaluationFieldNames: string[];
};

export function DatasetsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const currentProjectName =
    projectViews([
      {
        id: "current",
        name: session?.projectName || "当前项目",
        category: session?.category || "未分类",
      },
    ])[0]?.displayName || "当前项目";
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [importingId, setImportingId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingCase, setEditingCase] = useState<StructureCase | null>(null);
  const navigate = useNavigate();
  const startRun = (row: DatasetListItem) => navigate(`/runs?create=1&datasetId=${encodeURIComponent(row.id)}`);
  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const versions = useQuery({
    queryKey: ["dataset-versions", projectId, datasetId],
    enabled: Boolean(datasetId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, "datasets", datasetId ?? "", signal),
  });
  const evaluationView = useQuery({
    queryKey: ["evaluation-view", projectId, versionId],
    enabled: Boolean(versionId),
    queryFn: ({ signal }) => api.evaluationView(token, projectId, versionId ?? "", signal),
  });

  const items = useMemo<DatasetListItem[]>(
    () =>
      (datasets.data?.data ?? []).map((row) => ({
        id: text(row.id),
        name: text(row.name),
        kind: text(row.kind),
        description: text(row.description),
        caseCount: Number(row.caseCount ?? 0) || 0,
        dataType: text(row.dataType),
        caseType: text(row.caseType),
        caseTypes: Array.isArray(row.caseTypes) ? row.caseTypes.map(text).filter(Boolean) : undefined,
      })),
    [datasets.data],
  );
  const listed = items.filter((item) => item.id);
  const scoped = listed
    .map((item) => ({ item, lane: datasetTaskLane(item) }))
    .filter(({ lane }) => !platform || lane === platform || lane === null);
  const lanes = DATASET_LANES.map((lane) => ({
    ...lane,
    rows: scoped
      .filter(({ lane: itemLane }) => (itemLane ?? platform) === lane.kind)
      .map(({ item }) => item),
  })).filter((lane) => lane.rows.length > 0);
  const uncategorized = platform ? [] : scoped.filter(({ lane }) => !lane).map(({ item }) => item);
  const selected = items.find((item) => item.id === datasetId) ?? null;
  const importing = items.find((item) => item.id === importingId) ?? null;

  useEffect(() => {
    const latest = versions.data?.[0];
    if (datasetId && !versionId && latest) {
      setVersionId(text(latest.id));
    }
  }, [datasetId, versionId, versions.data]);

  const totalCases = scoped.reduce((sum, { item }) => sum + item.caseCount, 0);
  const editing = items.find((item) => item.id === editingId) ?? null;

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["datasets", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["dataset-versions", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["evaluation-view", projectId] });
  }

  async function removeDataset(row: DatasetListItem) {
    try {
      await api.deleteDataset(token, projectId, row.id);
      if (datasetId === row.id) {
        setDatasetId(null);
        setVersionId(null);
      }
      toast(`已删除 ${row.name || "数据集"}`);
      await refresh();
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    }
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>数据集</h1>
          <p>
            <strong>{`当前项目「${currentProjectName}」`}</strong>
            {platform ? `（${platformLabel(platform)}）` : ""}：
            列表按每个数据集最新版本的实际 caseType 分组，来源类型单独标注，共 {totalCases} 条。
            点一行，从右侧弹出参考答案和预期终态；这些内容不会发给被测系统。
          </p>
        </div>
        <Button
          type="primary"
          onClick={() => {
            setImportingId(null);
            setCreating(true);
          }}
        >
          新建数据集
        </Button>
      </div>
      <div className="dataset-board">
        <div className="dataset-tables">
          <QueryState
            isLoading={datasets.isLoading}
            error={datasets.error}
            empty={scoped.length === 0}
            emptyText={platform ? `当前项目还没有${platformLabel(platform)}数据集` : "还没有数据集"}
          >
            {lanes.map((lane) => (
              <section key={lane.kind} className="manage-block">
                <div className="panel-head">
                  <div>
                    <h2>{lane.label}</h2>
                    <p className="muted">{lane.summary}</p>
                  </div>
                </div>
                <DatasetTable
                  rows={lane.rows}
                  emptyText={`还没有${lane.label}数据集`}
                  selectedId={datasetId}
                  onSelect={(row) => {
                    setDatasetId(row.id);
                    setVersionId(null);
                  }}
                  onImport={setImportingId}
                  onEdit={setEditingId}
                  onRun={startRun}
                  onDelete={removeDataset}
                />
              </section>
            ))}
            {uncategorized.length > 0 ? (
              <section className="manage-block">
                <div className="panel-head">
                  <div>
                    <h2>未分类</h2>
                    <p className="muted">这些数据集的最新版本还没有可用的 caseType，或混用了多个任务类型。</p>
                  </div>
                </div>
                <DatasetTable
                  rows={uncategorized}
                  emptyText="没有未分类数据集"
                  selectedId={datasetId}
                  onSelect={(row) => {
                    setDatasetId(row.id);
                    setVersionId(null);
                  }}
                  onImport={setImportingId}
                  onEdit={setEditingId}
                  onRun={startRun}
                  onDelete={removeDataset}
                />
              </section>
            ) : null}
          </QueryState>
        </div>
      </div>
      <Drawer
        title={selected ? `${selected.name} · 参考答案与预期终态` : "参考答案与预期终态"}
        open={Boolean(selected)}
        width={720}
        onClose={() => {
          setDatasetId(null);
          setVersionId(null);
        }}
      >
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message="这些字段只供评测查看，不会随 Target 请求发给被测系统。"
        />
        <QueryState isLoading={versions.isLoading || evaluationView.isLoading} error={evaluationView.error} empty={!versionId}>
          <div className="reference-preview">
            {(Array.isArray(evaluationView.data?.cases) ? evaluationView.data.cases : []).map((item) => {
              const row = asRecord(item);
              return (
                <section key={text(row?.caseKey) || text(row?.id)} className="reference-case">
                  <h3>{text(row?.caseKey) || "未命名用例"}</h3>
                  <p>{reviewStatusLabel(asRecord(row?.metadata)?.reviewStatus)}</p>
                  <SafeJson value={row?.evaluationContext} />
                </section>
              );
            })}
          </div>
        </QueryState>
      </Drawer>
      <DatasetSetupModal
        open={creating || Boolean(importing)}
        mode={importing ? "import" : "create"}
        item={importing}
        token={token}
        projectId={projectId}
        onClose={() => {
          setCreating(false);
          setImportingId(null);
        }}
        lane={platform ?? undefined}
        onDone={(notice, nextDatasetId, nextVersionId) => {
          toast(notice);
          setCreating(false);
          setImportingId(null);
          setDatasetId(nextDatasetId);
          setVersionId(nextVersionId);
          void refresh();
        }}
      />
      <Modal
        title={editing ? `修改 ${editing.name || "数据集"}` : "修改数据集"}
        open={Boolean(editing)}
        footer={null}
        destroyOnClose
        onCancel={() => setEditingId(null)}
      >
        {editing ? (
          <Form
            layout="vertical"
            initialValues={{
              name: editing.name,
              sourceKind: normalizedSourceKind(editing.kind),
              description: editing.description,
            }}
            onFinish={async (values: { name: string; sourceKind: string; description?: string }) => {
              const sourceKind = normalizedSourceKind(values.sourceKind);
              try {
                await api.updateDataset(token, projectId, editing.id, {
                  name: values.name.trim(),
                  kind: sourceKind,
                  description: values.description?.trim() || "",
                });
                toast(`已修改 ${values.name.trim()}`);
                setEditingId(null);
                await refresh();
              } catch (caught) {
                toast(errorPresentation(caught).detail, "bad");
              }
            }}
          >
            <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
              <Input />
            </Form.Item>
            <Form.Item
              name="sourceKind"
              label="来源类型"
              rules={[{ required: true, message: "请选择来源类型" }]}
              extra="任务类型由最新版本里的 caseType 决定，不在这里修改。"
            >
              <Select options={sourceKindOptions(editing.kind)} />
            </Form.Item>
            <Form.Item name="description" label="说明">
              <Input />
            </Form.Item>
            <Button type="primary" htmlType="submit">
              保存
            </Button>
          </Form>
        ) : null}
      </Modal>
      <Drawer
        title={editingCase ? `修改 ${editingCase.caseKey || "用例"}` : "修改用例"}
        open={Boolean(editingCase)}
        width={480}
        destroyOnClose
        onClose={() => setEditingCase(null)}
      >
        {editingCase && versionId ? (
          <Form
            layout="vertical"
            initialValues={{
              query: editingCase.query,
              ...Object.fromEntries(editingCase.fields.filter((field) => field.editable).map((field) => [field.name, field.value])),
            }}
            onFinish={async (values: Record<string, string>) => {
              const fields = Object.fromEntries(
                editingCase.fields.filter((field) => field.editable).map((field) => [field.name, values[field.name] ?? ""]),
              );
              try {
                await api.updateCase(token, projectId, versionId, editingCase.id, {
                  query: values.query ?? "",
                  fields,
                });
                toast(`已修改 ${editingCase.caseKey || "用例"}`);
                setEditingCase(null);
                await refresh();
              } catch (caught) {
                toast(errorPresentation(caught).detail, "bad");
              }
            }}
          >
            <Form.Item name="query" label="查询文本" rules={[{ required: true, message: "请填写查询文本" }]}>
              <Input.TextArea rows={4} />
            </Form.Item>
            {editingCase.fields.filter((field) => field.editable).map((field) => (
              <Form.Item key={field.name} name={field.name} label={field.name}>
                <Input />
              </Form.Item>
            ))}
            <p className="muted">附件和评测字段保持原样，不会在这里改写。</p>
            <Button type="primary" htmlType="submit">
              保存用例
            </Button>
          </Form>
        ) : null}
      </Drawer>
    </div>
  );
}

function DatasetTable({
  rows,
  emptyText,
  selectedId,
  onSelect,
  onImport,
  onEdit,
  onRun,
  onDelete,
}: {
  rows: DatasetListItem[];
  emptyText: string;
  selectedId: string | null;
  onSelect: (row: DatasetListItem) => void;
  onImport: (id: string) => void;
  onEdit: (id: string) => void;
  onRun: (row: DatasetListItem) => void;
  onDelete: (row: DatasetListItem) => Promise<void>;
}) {
  return (
    <div className="dataset-table">
      <Table
        rowKey="id"
        size="small"
        tableLayout="fixed"
        pagination={false}
        scroll={{ x: 1080 }}
        dataSource={rows}
        locale={{ emptyText }}
        rowClassName={(row) => (row.id === selectedId ? "dataset-row-selected" : "")}
        onRow={(row) => ({
          onClick: () => onSelect(row),
        })}
        columns={[
          { title: "名称", dataIndex: "name", width: 260, render: (value: string) => value || "未命名数据集" },
          { title: "来源", width: 100, render: (_value, row) => categoryOf(row.kind).label },
          { title: "说明", dataIndex: "description", width: 220, ellipsis: true, render: (value: string) => value || "没有说明" },
          { title: "数据类型", dataIndex: "dataType", width: 140, render: (value: string) => value || "未记录" },
          { title: "数据量", dataIndex: "caseCount", width: 80, render: (value: number) => `${value || 0} 条` },
          {
            title: "操作",
            width: 280,
            render: (_value, row) => (
              <span className="table-actions" onClick={(event) => event.stopPropagation()}>
                <Button size="small" type="primary" onClick={() => onRun(row)}>
                  去测评
                </Button>
                <Button size="small" onClick={() => onImport(row.id)}>
                  导入
                </Button>
                <Button size="small" onClick={() => onEdit(row.id)}>
                  修改
                </Button>
                <Popconfirm
                  title="删除这个数据集？"
                  description="草稿和未引用的版本会一起删除。已被评测方案引用时会拒绝。"
                  onConfirm={() => onDelete(row)}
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
    </div>
  );
}
