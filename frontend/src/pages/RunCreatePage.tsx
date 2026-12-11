import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Form, Input, InputNumber, Select } from "antd";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { SafeJson } from "../components/States";
import { errorPresentation, idempotencyKey, text } from "../lib/display";
import { useSession } from "../session";

export function RunCreatePage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const keyRef = useRef(idempotencyKey());
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const targets = useQuery({
    queryKey: ["targets", projectId],
    queryFn: ({ signal }) => api.listTargets(token, projectId, signal),
  });
  const benchmarks = useQuery({
    queryKey: ["benchmarks", projectId],
    queryFn: ({ signal }) => api.listBenchmarks(token, projectId, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>创建评测</h1>
          <p>选择已冻结的 TargetVersion 和 BenchmarkVersion。重复点击会复用同一次幂等键。</p>
        </div>
        <Button onClick={() => { keyRef.current = idempotencyKey(); setPreview(null); }}>更换幂等键</Button>
      </div>
      {error ? <Alert type="error" message={error} style={{ marginBottom: 12 }} /> : null}
      <Form
        layout="vertical"
        style={{ maxWidth: 720 }}
        onFinish={async (values: {
          name: string;
          targetId: string;
          targetVersionId: string;
          benchmarkId: string;
          benchmarkVersionId: string;
          ragMode?: string;
          maxConcurrency: number;
          timeoutSeconds: number;
          experimentAllowedChanges: string[];
        }) => {
          setBusy(true);
          setError(null);
          try {
            const benchmark = await api.getBenchmarkVersion(token, projectId, values.benchmarkVersionId);
            const target = await api.getTargetVersion(token, projectId, values.targetVersionId);
            const dataset = await api.getDatasetVersion(token, projectId, text(benchmark.datasetVersionId));
            const caseCount = Number(dataset.caseCount ?? 0);
            const trialsPerCase = Number(benchmark.trialsPerCase ?? 1);
            const spec = {
              name: values.name,
              benchmarkVersionId: values.benchmarkVersionId,
              targetVersionId: values.targetVersionId,
              ragMode: values.ragMode || null,
              maxConcurrency: values.maxConcurrency,
              timeoutSeconds: values.timeoutSeconds,
              maxAttempts: 2,
              evaluatorMaxAttempts: 1,
              seed: 42,
              experimentName: values.name,
              experimentAllowedChanges: values.experimentAllowedChanges,
              preview: {
                caseCount,
                trialsPerCase,
                plannedTrials: caseCount * trialsPerCase,
                executionClass: target.executionClass,
                benchmarkStatus: benchmark.status,
              },
            };
            setPreview(spec);
            if (caseCount < 1 || caseCount * trialsPerCase > 200) {
              setError("样本数为空，或计划 Trial 数超过 200。请缩小数据集或重复次数。");
              return;
            }
            const mode = values.ragMode || benchmark.ragMode ? "rag" : "agent";
            const compatibility = await api.checkCompatibility(token, projectId, mode, {
              benchmarkVersionId: values.benchmarkVersionId,
              targetVersionId: values.targetVersionId,
              ragMode: values.ragMode || benchmark.ragMode || null,
            });
            if (Array.isArray(compatibility.incompatibleMetrics) && compatibility.incompatibleMetrics.length > 0) {
              setPreview({ spec, compatibility });
              setError("指标与 Target 能力不兼容，任务没有提交。");
              return;
            }
            const created = await api.createRun(token, projectId, {
              name: values.name,
              benchmarkVersionId: values.benchmarkVersionId,
              targetVersionId: values.targetVersionId,
              ragMode: values.ragMode || null,
              maxConcurrency: values.maxConcurrency,
              timeoutSeconds: values.timeoutSeconds,
              maxAttempts: 2,
              evaluatorMaxAttempts: 1,
              seed: 42,
              experimentName: values.name,
              experimentAllowedChanges: values.experimentAllowedChanges,
            }, keyRef.current);
            navigate(`/runs/${text(created.id)}`);
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Form.Item name="name" label="任务名称" rules={[{ required: true }]}><Input /></Form.Item>
        <VersionPicker label="被测系统" parentName="targetId" versionName="targetVersionId" kind="targets" parents={targets.data ?? []} token={token} projectId={projectId} />
        <VersionPicker label="Benchmark" parentName="benchmarkId" versionName="benchmarkVersionId" kind="benchmarks" parents={benchmarks.data ?? []} token={token} projectId={projectId} />
        <Form.Item name="ragMode" label="覆盖 RAG 模式">
          <Select allowClear options={["RETRIEVAL_ONLY", "GENERATION_ONLY", "END_TO_END"].map((value) => ({ value, label: value }))} />
        </Form.Item>
        <Form.Item name="experimentAllowedChanges" label="允许变化的实验因素" initialValue={["target_version_id"]}>
          <Select mode="multiple" options={[{ value: "target_version_id", label: "target_version_id" }, { value: "rag_mode", label: "rag_mode" }]} />
        </Form.Item>
        <Form.Item name="maxConcurrency" label="最大并发" initialValue={2}><InputNumber min={1} max={8} /></Form.Item>
        <Form.Item name="timeoutSeconds" label="单次超时（秒）" initialValue={60}><InputNumber min={1} max={600} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>预览并提交</Button>
      </Form>
      <SpaceNote />
      {preview ? <SafeJson value={preview} /> : null}
      <BootstrapActions token={token} projectId={projectId} onError={setError} onNotice={(value) => setPreview(value)} />
    </div>
  );
}

function SpaceNote() {
  return <p>提交前会读取冻结版本、样本数和计划 Trial 数。超过 200 个 Trial 的任务会被拒绝。</p>;
}

function VersionPicker({
  label,
  parentName,
  versionName,
  kind,
  parents,
  token,
  projectId,
}: {
  label: string;
  parentName: string;
  versionName: string;
  kind: string;
  parents: { id?: unknown; name?: unknown }[];
  token: string;
  projectId: string;
}) {
  const [parentId, setParentId] = useState("");
  const versions = useQuery({
    queryKey: [kind, projectId, parentId],
    enabled: Boolean(parentId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, kind, parentId, signal),
  });
  return (
    <>
      <Form.Item label={label}>
        <Select
          value={parentId || undefined}
          onChange={(value) => setParentId(value)}
          options={parents.map((item) => ({ value: text(item.id), label: text(item.name) }))}
        />
      </Form.Item>
      <Form.Item name={parentName} hidden initialValue={parentId}><Input /></Form.Item>
      <Form.Item name={versionName} label={`${label}版本`} rules={[{ required: true }]}>
        <Select options={(versions.data ?? []).map((item) => ({ value: text(item.id), label: `v${text(item.version)} · ${text(item.status)} · ${text(item.id)}` }))} />
      </Form.Item>
    </>
  );
}

function BootstrapActions({
  token,
  projectId,
  onError,
  onNotice,
}: {
  token: string;
  projectId: string;
  onError: (value: string) => void;
  onNotice: (value: unknown) => void;
}) {
  return (
    <div style={{ marginTop: 16 }}>
      <p>候选集按钮会导入仓库中的未审核样本，并登记确定性测试替身。它不会把这些样本标成公司黄金集。</p>
      <Button
        onClick={async () => {
          try {
            onNotice(await api.bootstrap(token, projectId, "rag"));
          } catch (caught) {
            onError(errorPresentation(caught).detail);
          }
        }}
      >
        载入 RAG 未审核候选集
      </Button>
      <Button
        style={{ marginLeft: 8 }}
        onClick={async () => {
          try {
            onNotice(await api.bootstrap(token, projectId, "agent"));
          } catch (caught) {
            onError(errorPresentation(caught).detail);
          }
        }}
      >
        载入 Agent 未审核合成候选集
      </Button>
    </div>
  );
}
