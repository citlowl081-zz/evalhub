import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Form, Input, InputNumber, Segmented, Select } from "antd";
import { useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { SafeJson } from "../components/States";
import {
  INPUT_SHAPES,
  OUTPUT_SHAPES,
  contractBlockers,
  contractFromCase,
  contractNotes,
  scoreFieldSummary,
  sentInputSummary,
  type AgentInputShape,
  type AgentOutputShape,
} from "../flows/agentContract";
import { EVALUATION_FLOWS, writeTaskFlowId } from "../flows/evaluationFlows";
import { errorPresentation, idempotencyKey, text } from "../lib/display";
import { useSession } from "../session";

export function RunCreatePage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const keyRef = useRef(idempotencyKey());
  const [form] = Form.useForm();
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [inputShape, setInputShape] = useState<AgentInputShape>("fields");
  const [outputShape, setOutputShape] = useState<AgentOutputShape>("fields");
  const [demoFlowId, setDemoFlowId] = useState("");
  const benchmarkVersionId = Form.useWatch("benchmarkVersionId", form) as string | undefined;
  const demoFlow = EVALUATION_FLOWS.find((item) => item.id === demoFlowId);
  const benchmarkVersion = useQuery({
    queryKey: ["benchmark-version", projectId, benchmarkVersionId],
    enabled: Boolean(benchmarkVersionId),
    queryFn: ({ signal }) => api.getBenchmarkVersion(token, projectId, benchmarkVersionId ?? "", signal),
  });
  const datasetVersionId = text(benchmarkVersion.data?.datasetVersionId);
  const cases = useQuery({
    queryKey: ["contract-cases", projectId, datasetVersionId],
    enabled: Boolean(datasetVersionId),
    queryFn: ({ signal }) => api.listCases(token, projectId, datasetVersionId, 1, signal),
  });
  const samples = useMemo(
    () => (cases.data?.data ?? []).map((row) => contractFromCase(row as JsonRecord)),
    [cases.data],
  );
  const contract = { input: inputShape, output: outputShape };
  const blockers = benchmarkVersionId && cases.isSuccess ? contractBlockers(contract, samples) : [];
  const notes = benchmarkVersionId && cases.isSuccess ? contractNotes(contract, samples) : [];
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
          <p>先按这份数据实际发给智能体的输入、以及只用于评分的输出来建任务。示例流程不会当成这个智能体的步骤。</p>
        </div>
        <Button onClick={() => { keyRef.current = idempotencyKey(); setPreview(null); }}>更换幂等键</Button>
      </div>
      {error ? <Alert type="error" message={error} style={{ marginBottom: 12 }} /> : null}
      <Form
        form={form}
        layout="vertical"
        style={{ maxWidth: 760 }}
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
            const problems = contractBlockers(contract, samples);
            if (problems.length > 0) {
              setError(problems[0]);
              return;
            }
            const mode = inputShape === "query" && (values.ragMode || benchmark.ragMode) ? "rag" : "agent";
            const compatibility = await api.checkCompatibility(token, projectId, mode, {
              benchmarkVersionId: values.benchmarkVersionId,
              targetVersionId: values.targetVersionId,
              ragMode: inputShape === "query" ? values.ragMode || benchmark.ragMode || null : null,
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
              ragMode: inputShape === "query" ? values.ragMode || null : null,
              maxConcurrency: values.maxConcurrency,
              timeoutSeconds: values.timeoutSeconds,
              maxAttempts: 2,
              evaluatorMaxAttempts: 1,
              seed: 42,
              experimentName: values.name,
              experimentAllowedChanges: values.experimentAllowedChanges,
              workflowId: demoFlow?.id ?? null,
            }, keyRef.current);
            navigate(`/runs/${text(created.id)}`);
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Form.Item name="name" label="任务名称" rules={[{ required: true, message: "请填写任务名称" }]}><Input placeholder="例如 可比分析智能体" /></Form.Item>
        <VersionPicker label="Benchmark" parentName="benchmarkId" versionName="benchmarkVersionId" kind="benchmarks" parents={benchmarks.data ?? []} token={token} projectId={projectId} />
        <section className="contract-board">
          <h2>智能体接口</h2>
          <p className="muted">输入会进入被测系统。评分字段只留在评测侧，创建页不显示预期值。</p>
          <div className="contract-grid">
            <div>
              <span>发给智能体</span>
              <Segmented
                block
                value={inputShape}
                options={INPUT_SHAPES.map((item) => ({ value: item.value, label: item.label }))}
                onChange={(value) => setInputShape(value as AgentInputShape)}
              />
              <p>{INPUT_SHAPES.find((item) => item.value === inputShape)?.detail}</p>
            </div>
            <div>
              <span>用来评分</span>
              <Segmented
                block
                value={outputShape}
                options={OUTPUT_SHAPES.map((item) => ({ value: item.value, label: item.label }))}
                onChange={(value) => setOutputShape(value as AgentOutputShape)}
              />
              <p>{OUTPUT_SHAPES.find((item) => item.value === outputShape)?.detail}</p>
            </div>
          </div>
          {benchmarkVersionId && !cases.isLoading ? (
            <div className="contract-grid">
              <div>
                <span>这份数据会送出</span>
                <strong>{sentInputSummary(samples).join("、") || "没有可发送的输入"}</strong>
              </div>
              <div>
                <span>只用于评分的字段</span>
                <strong>{scoreFieldSummary(samples).join("、") || "没有列出字段名"}</strong>
              </div>
            </div>
          ) : null}
          {blockers.map((item) => <Alert key={item} type="warning" showIcon message={item} style={{ marginTop: 8 }} />)}
          {notes.map((item) => <Alert key={item} type="info" showIcon message={item} style={{ marginTop: 8 }} />)}
        </section>
        <VersionPicker label="被测系统" parentName="targetId" versionName="targetVersionId" kind="targets" parents={targets.data ?? []} token={token} projectId={projectId} />
        {inputShape === "query" ? (
          <Form.Item name="ragMode" label="RAG 模式">
            <Select
              allowClear
              placeholder="不是检索问答时留空"
              options={[
                { value: "RETRIEVAL_ONLY", label: "只评检索" },
                { value: "GENERATION_ONLY", label: "只评生成" },
                { value: "END_TO_END", label: "检索加生成" },
              ]}
            />
          </Form.Item>
        ) : null}
        <Form.Item label="没有真实轨迹时的示例">
          <Select
            value={demoFlowId}
            onChange={(value) => {
              setDemoFlowId(value);
              if (value) {
                writeTaskFlowId(value);
              }
            }}
            options={[
              { value: "", label: "不套用示例流程" },
              ...EVALUATION_FLOWS.map((item) => ({ value: item.id, label: `${item.name}（示例，不是该智能体的步骤）` })),
            ]}
          />
        </Form.Item>
        {demoFlow ? (
          <div className="flow-strip">
            {demoFlow.steps.map((step, index) => (
              <div key={step.id} className="flow-step">
                <span>{index + 1}. {step.name}</span>
              </div>
            ))}
          </div>
        ) : null}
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
