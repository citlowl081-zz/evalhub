import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Drawer, Form, Input, Modal, Popconfirm, Select, Table } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { QueryState, SafeJson } from "../components/States";
import { DatasetCard } from "../datasets/DatasetCard";
import { DATASET_LANES, categoryOf, datasetLane, type DatasetListItem } from "../datasets/catalog";
import { asRecord, errorPresentation, reviewStatusLabel, text } from "../lib/display";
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

type StructureFolder = {
  name: string;
  path: string;
  cases: StructureCase[];
};

export function DatasetsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [showReference, setShowReference] = useState(false);
  const [creating, setCreating] = useState(false);
  const [importingId, setImportingId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingCase, setEditingCase] = useState<StructureCase | null>(null);
  const [previewCaseId, setPreviewCaseId] = useState<string | null>(null);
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
  const structure = useQuery({
    queryKey: ["dataset-structure", projectId, versionId],
    enabled: Boolean(versionId),
    queryFn: ({ signal }) => api.datasetStructure(token, projectId, versionId ?? "", signal),
  });
  const evaluationView = useQuery({
    queryKey: ["evaluation-view", projectId, versionId],
    enabled: Boolean(versionId && showReference),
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
      })),
    [datasets.data],
  );
  const listed = items.filter((item) => item.id);
  const lanes = DATASET_LANES.map((lane) => ({
    ...lane,
    rows: listed.filter((item) => datasetLane(item.kind) === lane.kind),
  }));
  const uncategorized = listed.filter((item) => !datasetLane(item.kind));
  const selected = items.find((item) => item.id === datasetId) ?? null;
  const importing = items.find((item) => item.id === importingId) ?? null;

  useEffect(() => {
    const latest = versions.data?.[0];
    if (datasetId && !versionId && latest) {
      setVersionId(text(latest.id));
    }
  }, [datasetId, versionId, versions.data]);

  const folders = structureFolders(structure.data);
  const flatCases = folders.flatMap((folder) => folder.cases);
  const previewCase = flatCases.find((item) => item.id === previewCaseId) ?? flatCases[0] ?? null;
  const totalCases = items.reduce((sum, item) => sum + item.caseCount, 0);
  const selectedVersion = (versions.data ?? []).find((row) => text(row.id) === versionId);
  const draft = text(selectedVersion?.status) === "DRAFT";
  const editing = items.find((item) => item.id === editingId) ?? null;

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["datasets", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["dataset-versions", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["dataset-structure", projectId] });
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>数据集</h1>
          <p>
            {session?.projectName || "当前项目"}的数据按 RAG、Agent、通用 LLM 分表，共 {totalCases} 条。点一行，在右侧预览。普通预览不返回参考答案。
          </p>
        </div>
        <Button type="primary" onClick={() => setCreating((open) => !open)}>
          新建数据集
        </Button>
      </div>
      {message ? <Alert type="success" showIcon message={message} style={{ marginBottom: 12 }} /> : null}
      {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
      {creating ? (
        <Form
          className="dataset-create"
          layout="inline"
          onFinish={async (values: { name: string; category: string; description?: string }) => {
            const category = datasetLane(values.category);
            if (!category) {
              setError("请选择 RAG、Agent 或通用 LLM");
              return;
            }
            setError(null);
            try {
              await api.createDataset(token, projectId, {
                name: values.name.trim(),
                kind: category,
                description: values.description?.trim() || null,
              });
              setMessage(`已创建 ${values.name.trim()}`);
              setCreating(false);
              await refresh();
            } catch (caught) {
              setError(errorPresentation(caught).detail);
            }
          }}
        >
          <Form.Item name="name" rules={[{ required: true, message: "请填写名称" }]}>
            <Input placeholder="数据集名称" />
          </Form.Item>
          <Form.Item name="category" initialValue="LLM" rules={[{ required: true, message: "请选择类别" }]}>
            <Select
              placeholder="类别"
              options={DATASET_LANES.map((item) => ({ value: item.kind, label: item.label }))}
              style={{ width: 140 }}
            />
          </Form.Item>
          <Form.Item name="description">
            <Input placeholder="说明" />
          </Form.Item>
          <Button type="primary" htmlType="submit">
            创建
          </Button>
        </Form>
      ) : null}
      <div className="dataset-board">
        <div className="dataset-tables">
          <QueryState isLoading={datasets.isLoading} error={datasets.error} empty={false}>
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
                    setPreviewCaseId(null);
                  }}
                  onImport={setImportingId}
                  onEdit={setEditingId}
                  onDelete={async (row) => {
                    setError(null);
                    try {
                      await api.deleteDataset(token, projectId, row.id);
                      if (datasetId === row.id) {
                        setDatasetId(null);
                        setVersionId(null);
                      }
                      setMessage(`已删除 ${row.name || "数据集"}`);
                      await refresh();
                    } catch (caught) {
                      setError(errorPresentation(caught).detail);
                    }
                  }}
                />
              </section>
            ))}
            {uncategorized.length > 0 ? (
              <section className="manage-block">
                <div className="panel-head">
                  <div>
                    <h2>未分类</h2>
                    <p className="muted">这些数据集还不是 RAG、Agent 或通用 LLM。修改时可以归进一类。</p>
                  </div>
                </div>
                <DatasetTable
                  rows={uncategorized}
                  emptyText="没有未分类数据集"
                  selectedId={datasetId}
                  onSelect={(row) => {
                    setDatasetId(row.id);
                    setVersionId(null);
                    setPreviewCaseId(null);
                  }}
                  onImport={setImportingId}
                  onEdit={setEditingId}
                  onDelete={async (row) => {
                    setError(null);
                    try {
                      await api.deleteDataset(token, projectId, row.id);
                      if (datasetId === row.id) {
                        setDatasetId(null);
                        setVersionId(null);
                      }
                      setMessage(`已删除 ${row.name || "数据集"}`);
                      await refresh();
                    } catch (caught) {
                      setError(errorPresentation(caught).detail);
                    }
                  }}
                />
              </section>
            ) : null}
          </QueryState>
        </div>
        <aside className="dataset-side panel">
          {selected ? (
        <div className="dataset-workspace">
        <section className="panel dataset-manage">
          <div className="panel-head">
            <h2>管理数据</h2>
            <span className="muted">
              {selected.name} · 这一版 {text(structure.data?.caseCount) || flatCases.length} 条 · 项目合计 {totalCases} 条
            </span>
          </div>
          <p className="muted">
            目录和用例在这里增删改。点一条后，内容出现在右侧预览。评测数值仍只在评测查看侧。
          </p>
          <div className="version-row">
            {(versions.data ?? []).map((row) => {
              const id = text(row.id);
              const status = text(row.status);
              return (
                <button
                  key={id}
                  type="button"
                  className={id === versionId ? "version-chip selected" : "version-chip"}
                  onClick={() => setVersionId(id)}
                >
                  <strong>v{text(row.version)}</strong>
                  <span>{status === "PUBLISHED" ? "已冻结" : status === "DRAFT" ? "草稿" : status || "未声明"}</span>
                  <span>{text(row.caseCount) || 0} 条</span>
                  {status === "PUBLISHED" ? (
                    <span
                      className="version-publish"
                      onClick={(event) => {
                        event.stopPropagation();
                        void api
                          .unfreezeDataset(token, projectId, selected.id, id)
                          .then(async () => {
                            setMessage("已解冻，可以添加和修改数据");
                            await refresh();
                          })
                          .catch((caught: unknown) => setError(errorPresentation(caught).detail));
                      }}
                    >
                      解冻
                    </span>
                  ) : (
                    <span
                      className="version-publish"
                      onClick={(event) => {
                        event.stopPropagation();
                        void api
                          .publishDataset(token, projectId, selected.id, id)
                          .then(async () => {
                            setMessage("版本已发布。需要再改时可以解冻");
                            await refresh();
                          })
                          .catch((caught: unknown) => setError(errorPresentation(caught).detail));
                      }}
                    >
                      发布
                    </span>
                  )}
                </button>
              );
            })}
            {!versions.isLoading && (versions.data ?? []).length === 0 ? <span className="muted">还没有版本。在表里点「导入」。</span> : null}
          </div>
          {draft || !versionId ? (
            <Form
              className="dataset-add"
              layout="inline"
              onFinish={async (values: { caseKey: string; caseType: string; query: string }) => {
                setError(null);
                try {
                  const created = await api.addDatasetCase(token, projectId, selected.id, {
                    caseKey: values.caseKey.trim(),
                    caseType: values.caseType,
                    query: values.query.trim(),
                    fields: {},
                  });
                  const nextVersionId = text(created.versionId);
                  if (nextVersionId) {
                    setVersionId(nextVersionId);
                  }
                  setPreviewCaseId(text(created.id) || null);
                  setMessage(`已添加 ${values.caseKey.trim()}，当前 ${text(created.caseCount) || "新增"} 条`);
                  await refresh();
                } catch (caught) {
                  setError(errorPresentation(caught).detail);
                }
              }}
            >
              <Form.Item name="caseKey" rules={[{ required: true, message: "请填写编号" }]}>
                <Input placeholder="数据编号" />
              </Form.Item>
              <Form.Item name="caseType" initialValue="LLM">
                <Select
                  style={{ width: 120 }}
                  options={[
                    { value: "RAG", label: "RAG" },
                    { value: "AGENT", label: "Agent" },
                    { value: "LLM", label: "通用 LLM" },
                  ]}
                />
              </Form.Item>
              <Form.Item name="query" rules={[{ required: true, message: "请填写内容" }]}>
                <Input placeholder="这条数据的问题或输入" />
              </Form.Item>
              <Button type="primary" htmlType="submit">
                添加一条
              </Button>
            </Form>
          ) : (
            <p className="muted">这一版已冻结。点版本上的「解冻」后才能添加、修改或删除。</p>
          )}
          {versionId ? (
            <QueryState isLoading={structure.isLoading} error={structure.error} empty={folders.length === 0}>
              <div className="dataset-tree">
                {folders.map((folder) => (
                  <section key={folder.path} className="dataset-folder">
                    <h3>{folder.name}</h3>
                    {folder.cases.map((item) => (
                      <div
                        key={item.id || item.caseKey}
                        className={item.id === previewCase?.id ? "dataset-row selected" : "dataset-row"}
                        onClick={() => setPreviewCaseId(item.id)}
                      >
                        <strong>{item.caseKey || "未命名用例"}</strong>
                        <span>{item.caseType || "未声明"}</span>
                        <span className="muted">{item.path}</span>
                        {draft ? (
                          <span className="table-actions" onClick={(event) => event.stopPropagation()}>
                            <Button size="small" onClick={() => setEditingCase(item)}>
                              修改
                            </Button>
                            <Popconfirm
                              title="删除这条用例？"
                              onConfirm={async () => {
                                if (!versionId || !item.id) {
                                  return;
                                }
                                setError(null);
                                try {
                                  await api.deleteCase(token, projectId, versionId, item.id);
                                  if (previewCaseId === item.id) {
                                    setPreviewCaseId(null);
                                  }
                                  setMessage(`已删除 ${item.caseKey || "用例"}`);
                                  await refresh();
                                } catch (caught) {
                                  setError(errorPresentation(caught).detail);
                                }
                              }}
                            >
                              <Button size="small" danger>
                                删除
                              </Button>
                            </Popconfirm>
                          </span>
                        ) : null}
                      </div>
                    ))}
                  </section>
                ))}
              </div>
            </QueryState>
          ) : (
            <p className="muted">还没有数据。可以在上面添加第一条，或从表里导入。</p>
          )}
        </section>
        <aside className="panel dataset-preview">
          <div className="panel-head">
            <h2>预览</h2>
            <Button size="small" disabled={!versionId} onClick={() => setShowReference(true)}>
              评测查看侧
            </Button>
          </div>
          {previewCase ? (
            <article className="case-sheet">
              <header>
                <strong>{previewCase.caseKey || "未命名用例"}</strong>
                <span>{previewCase.caseType || "未声明"}</span>
              </header>
              {previewCase.query ? <p>{previewCase.query}</p> : <p className="muted">没有查询文本</p>}
              {previewCase.fields.length > 0 ? (
                <dl>
                  {previewCase.fields.map((field) => (
                    <div key={field.name}>
                      <dt>{field.name}</dt>
                      <dd>{field.value || "空"}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              {previewCase.attachment ? (
                <p className="muted">
                  附件 {previewCase.attachment.filename}
                  {previewCase.attachment.attached ? "，已随用例保存" : "，文件还没有放进来"}
                </p>
              ) : null}
              {previewCase.evaluationFieldNames.length > 0 ? (
                <p className="muted">评测字段 {previewCase.evaluationFieldNames.join("、")}</p>
              ) : (
                <p className="muted">这条没有评测字段名</p>
              )}
            </article>
          ) : (
            <p className="muted">从左侧选择一条数据，这里显示它的内容和字段。</p>
          )}
        </aside>
        </div>
          ) : (
            <p className="muted">点左侧一行，在这里预览这条数据集。</p>
          )}
        </aside>
      </div>
      <Drawer
        title={importing ? `导入 ${importing.name || "未命名数据集"}` : "导入"}
        open={Boolean(importing)}
        width={420}
        destroyOnClose
        onClose={() => setImportingId(null)}
      >
        {importing ? (
          <DatasetCard
            item={importing}
            token={token}
            projectId={projectId}
            onImported={(nextVersionId) => {
              setDatasetId(importing.id);
              setVersionId(nextVersionId);
              setImportingId(null);
              void refresh();
            }}
            onNotice={setMessage}
            onError={(detail) => setError(detail || null)}
          />
        ) : null}
      </Drawer>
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
              category: datasetLane(editing.kind) ?? undefined,
              description: editing.description,
            }}
            onFinish={async (values: { name: string; category: string; description?: string }) => {
              const category = datasetLane(values.category || "");
              if (!category) {
                setError("请选择 RAG、Agent 或通用 LLM");
                return;
              }
              setError(null);
              try {
                await api.updateDataset(token, projectId, editing.id, {
                  name: values.name.trim(),
                  kind: category,
                  description: values.description?.trim() || "",
                });
                setMessage(`已修改 ${values.name.trim()}`);
                setEditingId(null);
                await refresh();
              } catch (caught) {
                setError(errorPresentation(caught).detail);
              }
            }}
          >
            <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
              <Input />
            </Form.Item>
            <Form.Item name="category" label="类别" rules={[{ required: true, message: "请选择类别" }]}>
              <Select options={DATASET_LANES.map((item) => ({ value: item.kind, label: item.label }))} />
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
              setError(null);
              try {
                await api.updateCase(token, projectId, versionId, editingCase.id, {
                  query: values.query ?? "",
                  fields,
                });
                setMessage(`已修改 ${editingCase.caseKey || "用例"}`);
                setEditingCase(null);
                await refresh();
              } catch (caught) {
                setError(errorPresentation(caught).detail);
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

function DatasetTable({
  rows,
  emptyText,
  selectedId,
  onSelect,
  onImport,
  onEdit,
  onDelete,
}: {
  rows: DatasetListItem[];
  emptyText: string;
  selectedId: string | null;
  onSelect: (row: DatasetListItem) => void;
  onImport: (id: string) => void;
  onEdit: (id: string) => void;
  onDelete: (row: DatasetListItem) => Promise<void>;
}) {
  return (
    <div className="dataset-table">
      <Table
        rowKey="id"
        size="small"
        pagination={false}
        dataSource={rows}
        locale={{ emptyText }}
        rowClassName={(row) => (row.id === selectedId ? "dataset-row-selected" : "")}
        onRow={(row) => ({
          onClick: () => onSelect(row),
        })}
        columns={[
          { title: "名称", dataIndex: "name", render: (value: string) => value || "未命名数据集" },
          { title: "类别", width: 110, render: (_value, row) => categoryOf(row.kind).label },
          { title: "说明", dataIndex: "description", ellipsis: true, render: (value: string) => value || "没有说明" },
          { title: "数据量", dataIndex: "caseCount", width: 90, render: (value: number) => `${value || 0} 条` },
          {
            title: "操作",
            width: 200,
            render: (_value, row) => (
              <span className="table-actions" onClick={(event) => event.stopPropagation()}>
                <Button size="small" onClick={() => onImport(row.id)}>
                  导入
                </Button>
                <Button size="small" onClick={() => onEdit(row.id)}>
                  修改
                </Button>
                <Popconfirm
                  title="删除这个数据集？"
                  description="草稿和未引用的版本会一起删除。已被评测基准引用时会拒绝。"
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

function structureFolders(value: unknown): StructureFolder[] {
  const record = asRecord(value);
  const folders = Array.isArray(record?.folders) ? record.folders : [];
  return folders.flatMap((item) => {
    const folder = asRecord(item);
    if (!folder) {
      return [];
    }
    const cases = Array.isArray(folder.cases) ? folder.cases : [];
    return [
      {
        name: text(folder.name) || "未分组",
        path: text(folder.path) || text(folder.name) || "未分组",
        cases: cases.flatMap((entry) => {
          const row = asRecord(entry);
          if (!row) {
            return [];
          }
          const attachment = asRecord(row.attachment);
          const fields = Array.isArray(row.fields) ? row.fields : [];
          return [
            {
              id: text(row.id),
              caseKey: text(row.caseKey),
              caseType: text(row.caseType),
              path: text(row.path),
              query: text(row.query),
              fields: fields.flatMap((field) => {
                const item = asRecord(field);
                if (!item) {
                  return [];
                }
                return [{ name: text(item.name), value: text(item.value), editable: item.editable === true }];
              }),
              attachment: attachment
                ? { filename: text(attachment.filename) || "未命名文件", attached: attachment.attached === true }
                : null,
              evaluationFieldNames: Array.isArray(row.evaluationFieldNames)
                ? row.evaluationFieldNames.map((name) => text(name)).filter(Boolean)
                : [],
            },
          ];
        }),
      },
    ];
  });
}
