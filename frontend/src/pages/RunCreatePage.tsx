import { useQuery, useQueryClient } from "@tanstack/react-query";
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
  const client = useQueryClient();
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
      {benchmarks.isError ? (
        <Alert
          type="error"
          showIcon
          message="Benchmark 读取失败"
          description="请确认当前项目和 API 状态，刷新页面后重试。"
          style={{ marginBottom: 12 }}
        />
      ) : null}
      {targets.isError ? (
        <Alert
          type="error"
          showIcon
          message="被测系统读取失败"
          description="请确认当前项目和 API 状态，刷新页面后重试。"
          style={{ marginBottom: 12 }}
        />
      ) : null}
      {benchmarks.isSuccess && (benchmarks.data?.length ?? 0) === 0 ? (
        <Alert
          type="warning"
          showIcon
          message="当前项目还没有 Benchmark"
          description="创建评测前需要先建立 Benchmark 和冻结版本。"
          action={<Button size="small" onClick={() => navigate("/benchmarks")}>去创建</Button>}
          style={{ marginBottom: 12 }}
        />
      ) : null}
      {targets.isSuccess && (targets.data?.length ?? 0) === 0 ? (
        <Alert
          type="warning"
          showIcon
          message="当前项目还没有被测系统"
          description="创建评测前需要先登记 Target 和可用版本。"
          action={<Button size="small" onClick={() => navigate("/targets")}>去创建</Button>}
          style={{ marginBottom: 12 }}
        />
      ) : null}
      <Form
        form={form}
        layout="vertical"
        className="run-create-form"
        onFinish={async (values: {
          name: string;
          targetVersionId: string;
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
            const selection = {
              benchmarkVersionId: values.benchmarkVersionId,
              targetVersionId: values.targetVersionId,
              evaluatorVersionIds: benchmark.evaluatorVersionIds,
              judgeConfigVersionIds: [],
              ragMode: inputShape === "query" ? values.ragMode || benchmark.ragMode || null : null,
            };
            const spec = {
              name: values.name,
              ...selection,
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
            const compatibility = await api.checkCompatibility(token, projectId, mode, selection);
            if (Array.isArray(compatibility.incompatibleMetrics) && compatibility.incompatibleMetrics.length > 0) {
              setPreview({ spec, compatibility });
              setError("指标与 Target 能力不兼容，任务没有提交。");
              return;
            }
            const created = await api.createRun(token, projectId, {
              name: values.name,
              ...selection,
              maxConcurrency: values.maxConcurrency,
              timeoutSeconds: values.timeoutSeconds,
              maxAttempts: 2,
              evaluatorMaxAttempts: 1,
              seed: 42,
              experimentName: values.name,
              experimentAllowedChanges: values.experimentAllowedChanges,
              workflowId: demoFlow?.id ?? null,
            }, keyRef.current);
            await client.invalidateQueries({predicate:q=>q.queryKey[1]===projectId && String(q.queryKey[0]).includes("runs")});
            navigate(`/runs/${text(created.id)}`);
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Form.Item name="name" label="任务名称" rules={[{ required: true, message: "请填写任务名称" }]}><Input placeholder="例如 可比分析智能体" /></Form.Item>
        <VersionPicker
          label="Benchmark"
          versionName="benchmarkVersionId"
          kind="benchmarks"
          parents={benchmarks.data ?? []}
          isLoading={benchmarks.isLoading}
          loadError={benchmarks.error}
          token={token}
          projectId={projectId}
        />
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
        <VersionPicker
          label="被测系统"
          versionName="targetVersionId"
          kind="targets"
          parents={targets.data ?? []}
          isLoading={targets.isLoading}
          loadError={targets.error}
          token={token}
          projectId={projectId}
        />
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
          <Select
            mode="multiple"
            placeholder="请选择允许变化的实验因素"
            options={[{ value: "target_version_id", label: "target_version_id" }, { value: "rag_mode", label: "rag_mode" }]}
          />
        </Form.Item>
        <Form.Item name="maxConcurrency" label="最大并发" initialValue={2}><InputNumber min={1} max={8} /></Form.Item>
        <Form.Item name="timeoutSeconds" label="单次超时（秒）" initialValue={60}><InputNumber min={1} max={600} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>预览并提交</Button>
      </Form>
      <SpaceNote />
      {preview ? <SafeJson value={preview} /> : null}
      <BootstrapActions token={token} projectId={projectId} onError={setError} />
    </div>
  );
}

function SpaceNote() {
  return <p>提交前会读取冻结版本、样本数和计划 Trial 数。超过 200 个 Trial 的任务会被拒绝。</p>;
}

function VersionPicker({
  label,
  versionName,
  kind,
  parents,
  isLoading,
  loadError,
  token,
  projectId,
}: {
  label: string;
  versionName: string;
  kind: "benchmarks" | "targets";
  parents: { id?: unknown; name?: unknown }[];
  isLoading: boolean;
  loadError: unknown;
  token: string;
  projectId: string;
}) {
  const form = Form.useFormInstance();
  const parentId = Form.useWatch(kind, form) || "";
  const versions = useQuery({
    queryKey: [kind, projectId, parentId],
    enabled: Boolean(parentId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, kind, parentId, signal),
  });
  const parentPlaceholder = isLoading
    ? `正在读取 ${label}`
    : loadError
      ? `${label} 读取失败`
      : parents.length === 0
        ? `没有可选的${label}`
        : `请选择 ${label}`;
  const versionPlaceholder = !parentId
    ? `请先选择 ${label}`
    : versions.isLoading
      ? "正在读取版本"
      : versions.isError
        ? "版本读取失败"
        : (versions.data?.length ?? 0) === 0
          ? `该${label}还没有版本`
          : "请选择版本";
  return (
    <>
      <Form.Item label={label} name={kind}>
        <Select
          aria-label={label}
          showSearch
          optionFilterProp="label"
          loading={isLoading}
          disabled={!isLoading && Boolean(loadError)}
          placeholder={parentPlaceholder}
          onChange={() => {
            form.setFieldValue(versionName, undefined);
          }}
          options={parents.map((item) => ({ value: text(item.id), label: text(item.name) }))}
          notFoundContent={isLoading ? "正在读取…" : loadError ? "读取失败" : `当前项目还没有${label}`}
        />
      </Form.Item>
      <Form.Item
        name={versionName}
        label={`${label}版本`}
        rules={[{ required: true, message: `请选择${label}版本` }]}
      >
        <Select
          aria-label={`${label}版本`}
          showSearch
          optionFilterProp="label"
          loading={versions.isLoading}
          disabled={!parentId || versions.isLoading || versions.isError}
          placeholder={versionPlaceholder}
          notFoundContent={versionPlaceholder}
          options={(versions.data ?? []).map((item) => ({
            value: text(item.id),
            label: `v${text(item.version)} · ${text(item.status)} · ${text(item.id)}`,
          }))}
        />
      </Form.Item>
    </>
  );
}

function BootstrapActions({
  token,
  projectId,
  onError,
}: {
  token: string;
  projectId: string;
  onError: (value: string) => void;
}) {
  const client = useQueryClient();
  const [busy,setBusy] = useState("");
  const [notice,setNotice] = useState("");
  async function load(kind:"rag"|"agent") {
    if (busy) return;
    setBusy(kind);
    setNotice("");
    onError("");
    try {
      const result = await api.bootstrap(token, projectId, kind);
      await client.invalidateQueries({predicate:q=>q.queryKey[1]===projectId});
      setNotice(`已载入 ${text(result.caseCount)} 条未审核样本，Benchmark 和 Target 列表已刷新。`);
    } catch(caught) {
      onError(errorPresentation(caught).detail);
    } finally {setBusy("");}
  }
  return (
    <div style={{ marginTop: 16 }}>
      <p>候选集按钮会导入仓库中的未审核样本，并登记确定性测试替身。它不会把这些样本标成公司黄金集。</p>
      {notice && <Alert type="success" message={notice}/>}
      <Button disabled={!!busy} loading={busy==="rag"} onClick={()=>load("rag")}>
        载入 RAG 未审核候选集
      </Button>
      <Button
        style={{ marginLeft: 8 }}
        disabled={!!busy} loading={busy==="agent"} onClick={()=>load("agent")}
      >
        载入 Agent 未审核合成候选集
      </Button>
    </div>
  );
}
