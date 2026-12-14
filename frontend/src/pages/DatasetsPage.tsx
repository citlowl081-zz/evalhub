import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, AutoComplete, Button, Drawer, Form, Input, Table } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { QueryState, SafeJson } from "../components/States";
import { casePortrait, portraitSummary } from "../datasets/casePortrait";
import { DatasetCard } from "../datasets/DatasetCard";
import { DATASET_CATEGORIES, categoryOf, groupDatasets, kindForCategory, type DatasetListItem } from "../datasets/catalog";
import { asRecord, errorPresentation, reviewStatusLabel, text } from "../lib/display";
import { useSession } from "../session";

export function DatasetsPage() {
  const [saving, setSaving] = useState(false);
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [showReference, setShowReference] = useState(false);
  const [creating, setCreating] = useState(false);
  const [importingId, setImportingId] = useState<string | null>(null);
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

  const items = useMemo<DatasetListItem[]>(
    () =>
      (datasets.data?.data ?? []).map((row) => ({
        id: text(row.id),
        name: text(row.name),
        kind: text(row.kind),
        description: text(row.description),
      })),
    [datasets.data],
  );
  const groups = groupDatasets(items.filter((item) => item.id));
  const tableRows = groups.flatMap((group) => group.datasets);
  const selected = items.find((item) => item.id === datasetId) ?? null;
  const importing = items.find((item) => item.id === importingId) ?? null;
  const portraits = (cases.data?.data ?? []).map((row) => casePortrait(row));
  const summary = portraitSummary(portraits);

  useEffect(() => {
    const latest = versions.data?.[0];
    if (datasetId && !versionId && latest) {
      setVersionId(text(latest.id));
    }
  }, [datasetId, versionId, versions.data]);

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["datasets", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["dataset-versions", projectId] });
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>数据集</h1>
          <p>
            {session?.projectName || "当前项目"}的数据集按类别列在表里。点一行查看预览，点「导入」指定这次是 RAG、Agent 还是通用 LLM。JSON、JSONL、CSV 按文件导入；转让定价测试集可以选择整个文件夹，或上传包含用例和审计报告的 ZIP。普通预览不返回参考答案。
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
            const category = kindForCategory(values.category || "自定义");
            if (!category) {
              setError("请填写数据类别");
              return;
            }
            if (saving) return;
            setSaving(true);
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
            } finally { setSaving(false); }
          }}
        >
          <Form.Item name="name" rules={[{ required: true, message: "请填写名称" }]}>
            <Input placeholder="数据集名称" />
          </Form.Item>
          <Form.Item name="category" initialValue="候选集" rules={[{ required: true, message: "请填写类别" }]}>
            <AutoComplete
              placeholder="数据类别"
              options={DATASET_CATEGORIES.map((item) => ({ value: item.label }))}
              style={{ width: 160 }}
            />
          </Form.Item>
          <Form.Item name="description">
            <Input placeholder="说明" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={saving} disabled={saving}>
            创建
          </Button>
        </Form>
      ) : null}
      <QueryState isLoading={datasets.isLoading} error={datasets.error} empty={tableRows.length === 0}>
        <div className="dataset-table">
        <Table
          rowKey="id"
          size="small"
          pagination={false}
          dataSource={tableRows}
          rowClassName={(row) => (row.id === datasetId ? "dataset-row-selected" : "")}
          onRow={(row) => ({
            onClick: () => {
              setDatasetId(row.id);
              setVersionId(null);
              setPage(1);
            },
          })}
          columns={[
            { title: "名称", dataIndex: "name", render: (value: string) => value || "未命名数据集" },
            { title: "类别", width: 140, render: (_value, row) => categoryOf(row.kind).label },
            { title: "说明", dataIndex: "description", render: (value: string) => value || "没有说明" },
            {
              title: "操作",
              width: 120,
              render: (_value, row) => (
                <Button
                  size="small"
                  onClick={(event) => {
                    event.stopPropagation();
                    setImportingId(row.id);
                  }}
                >
                  导入
                </Button>
              ),
            },
          ]}
        />
        </div>
      </QueryState>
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
              setPage(1);
              setImportingId(null);
              void refresh();
            }}
            onNotice={setMessage}
            onError={(detail) => setError(detail || null)}
          />
        ) : null}
      </Drawer>
      {selected ? (
        <section className="panel dataset-preview">
          <div className="panel-head">
            <h2>{selected.name} · 预览</h2>
            <span className="muted">{categoryOf(selected.kind).label}</span>
          </div>
          <p className="muted">
            这里列出输入字段和附件。评测字段只显示名称，数值仍在评测查看侧，不会发给被测系统。导入使用固定规则，不交给模型改写。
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
                  onClick={() => {
                    setVersionId(id);
                    setPage(1);
                  }}
                >
                  <strong>v{text(row.version)}</strong>
                  <span>{status === "PUBLISHED" ? "已冻结" : status === "DRAFT" ? "草稿" : status || "未声明"}</span>
                  {text(row.caseCount) ? <span>{text(row.caseCount)} 条</span> : null}
                  {status === "PUBLISHED" ? null : (
                    <span
                      className="version-publish"
                      onClick={(event) => {
                        event.stopPropagation();
                        void api
                          .publishDataset(token, projectId, selected.id, id)
                          .then(async () => {
                            setMessage("版本已发布，不能再原地修改");
                            await queryClient.invalidateQueries({
                              queryKey: ["dataset-versions", projectId, selected.id],
                            });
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
          {versionId ? (
            <>
              <div className="case-summary">
                <span>共 {cases.data?.pagination.total ?? portraits.length} 条</span>
                <span>{summary.types.join("、") || "类型未声明"}</span>
                <span>{summary.attachments > 0 ? `${summary.attachments} 份附件` : "本页没有附件"}</span>
                <span>
                  {summary.evaluationFields.length > 0
                    ? `评测字段 ${summary.evaluationFields.join("、")}`
                    : "本页没有评测字段名"}
                </span>
                <Button size="small" onClick={() => setShowReference(true)}>
                  打开评测查看侧
                </Button>
              </div>
              <QueryState isLoading={cases.isLoading} error={cases.error}>
                <div className="case-board">
                  {(cases.data?.data ?? []).map((row) => {
                    const portrait = casePortrait(row);
                    return (
                      <article key={text(row.id) || portrait.caseKey} className="case-sheet">
                        <header>
                          <strong>{portrait.caseKey}</strong>
                          <span>{portrait.caseType}</span>
                          <span>{reviewStatusLabel(asRecord(row.metadata)?.reviewStatus)}</span>
                        </header>
                        {portrait.query ? <p>{portrait.query}</p> : <p className="muted">没有查询文本</p>}
                        {portrait.fields.length > 0 ? (
                          <dl>
                            {portrait.fields.map((field) => (
                              <div key={field.label}>
                                <dt>{field.label}</dt>
                                <dd>{field.value}</dd>
                              </div>
                            ))}
                          </dl>
                        ) : null}
                        {portrait.attachment ? (
                          <p className="muted">
                            附件 {portrait.attachment.filename}
                            {portrait.attachment.attached ? "，已随用例保存" : "，文件还没有放进来"}
                          </p>
                        ) : null}
                        {portrait.evaluationFields.length > 0 ? (
                          <p className="muted">评测字段 {portrait.evaluationFields.join("、")}</p>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
                <div className="version-row">
                  <Button size="small" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>
                    上一页
                  </Button>
                  <span className="muted">第 {page} 页</span>
                  <Button
                    size="small"
                    disabled={!cases.data?.pagination.hasMore}
                    onClick={() => setPage((current) => current + 1)}
                  >
                    下一页
                  </Button>
                </div>
              </QueryState>
            </>
          ) : null}
        </section>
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
