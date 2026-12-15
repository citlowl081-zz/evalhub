import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Collapse, Form, Input, InputNumber, Segmented, Select } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { SafeJson } from "../components/States";
import { datasetLane } from "../datasets/catalog";
import { allCases, retrievalProblem } from "../lib/allCases";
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
import {
  EVAL_MODULES,
  arrayOfIds,
  incompatibilityText,
  metricRef,
  metricsForModule,
  type EvalModule,
} from "../flows/runModules";
import { errorPresentation, idempotencyKey, text } from "../lib/display";
import { useSession } from "../session";

type RunFormValues = {
  name: string;
  datasetVersionId?: string;
  targetVersionId: string;
  benchmarkVersionId?: string;
  ragMode?: string;
  maxConcurrency: number;
  timeoutSeconds: number;
  experimentAllowedChanges: string[];
};

export function RunCreateRedirect() {
  const [params] = useSearchParams();
  const datasetId = params.get("datasetId");
  return <Navigate to={`/runs?create=1${datasetId ? `&datasetId=${encodeURIComponent(datasetId)}` : ""}`} replace />;
}

export function RunCreateForm({
  initialDatasetId = "",
  onCreated,
  onCancel,
}: {
  initialDatasetId?: string;
  onCreated: (runId: string) => void;
  onCancel: () => void;
}) {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const keyRef = useRef(idempotencyKey());
  const [form] = Form.useForm<RunFormValues>();
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [evalModule, setEvalModule] = useState<EvalModule>("AGENT");
  const [inputShape, setInputShape] = useState<AgentInputShape>("fields");
  const [outputShape, setOutputShape] = useState<AgentOutputShape>("fields");
  const [demoFlowId, setDemoFlowId] = useState("");
  const [datasetId, setDatasetId] = useState(initialDatasetId);
  const benchmarkVersionId = Form.useWatch("benchmarkVersionId", form);
  const pickedDatasetVersionId = Form.useWatch("datasetVersionId", form);
  const demoFlow = EVALUATION_FLOWS.find((item) => item.id === demoFlowId);

  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const targets = useQuery({
    queryKey: ["targets", projectId],
    queryFn: ({ signal }) => api.listTargets(token, projectId, signal),
  });
  const benchmarks = useQuery({
    queryKey: ["benchmarks", projectId],
    queryFn: ({ signal }) => api.listBenchmarks(token, projectId, signal),
  });
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const providers = useQuery({
    queryKey: ["providers", projectId],
    queryFn: ({ signal }) => api.listModelProviders(token, projectId, signal),
  });
  const standards = useQuery({
    queryKey: ["evaluation-standards", projectId],
    queryFn: ({ signal }) => api.listEvaluationStandards(token, projectId, signal),
  });
  const benchmarkVersion = useQuery({
    queryKey: ["benchmark-version", projectId, benchmarkVersionId],
    enabled: Boolean(benchmarkVersionId),
    queryFn: ({ signal }) => api.getBenchmarkVersion(token, projectId, benchmarkVersionId ?? "", signal),
  });
  const datasetVersionId = benchmarkVersionId
    ? text(benchmarkVersion.data?.datasetVersionId)
    : (pickedDatasetVersionId ?? "");
  const cases = useQuery({
    queryKey: ["contract-cases", projectId, datasetVersionId],
    enabled: Boolean(datasetVersionId),
    queryFn: ({ signal }) => allCases(page => api.listCases(token, projectId, datasetVersionId, page, signal)),
  });
  const samples = useMemo(
    () => (cases.data ?? []).map((row) => contractFromCase(row as JsonRecord)),
    [cases.data],
  );
  const contract = { input: inputShape, output: outputShape };
  const blockers = benchmarkVersionId && cases.isSuccess ? contractBlockers(contract, samples) : [];
  const notes = benchmarkVersionId && cases.isSuccess ? contractNotes(contract, samples) : [];
  const modulePlan = metricsForModule(
    (evaluators.data ?? []).map((item) => metricRef(item)),
    arrayOfIds(benchmarkVersion.data?.evaluatorVersionIds),
    evalModule,
  );
  const dataset = (datasets.data?.data ?? []).find((row) => text(row.id) === datasetId);
  const lane = datasetLane(text(dataset?.kind));
  const scoringModel = (providers.data ?? []).find(
    (row) => text(row.purpose) === "JUDGE" && text(row.caseType) === lane && row.active === true,
  );
  const scoringStandard = (standards.data ?? []).find((row) => text(row.caseType) === lane);

  const [retrievalVersion, setRetrievalVersion] = useState("");
  const canRetrieve = !benchmarkVersionId && cases.data?.every(row => row.caseType === "RAG");
  const retrieval = canRetrieve && (retrievalVersion === datasetVersionId || (session?.category==='电气' && !retrievalVersion));
  const issue = retrieval ? retrievalProblem(cases.data ?? []) : "";

  async function submit(values: RunFormValues) {
    if (issue) {
      setError(issue);
      return;
    }
    if (!cases.isSuccess || cases.isFetching || (!values.benchmarkVersionId && values.datasetVersionId !== datasetVersionId)) {
      setError('请先完成全部用例检查');
      return;
    }
    setBusy(true);
    setError(null);
    const common = {
      name: values.name,
      targetVersionId: values.targetVersionId,
      maxConcurrency: values.maxConcurrency,
      timeoutSeconds: values.timeoutSeconds,
      maxAttempts: 2,
      evaluatorMaxAttempts: 1,
      seed: 42,
      experimentName: values.name,
      workflowId: demoFlow?.id ?? null,
    };
    try {
      if (!values.benchmarkVersionId) {
        if (!values.datasetVersionId) {
          setError("请选择数据集");
          return;
        }
        const created = await api.createRun(
          token,
          projectId,
          {
            ...common,
            datasetVersionId: values.datasetVersionId,
            ...(retrieval ? { ragMode: "RETRIEVAL_ONLY" } : {}),
          },
          keyRef.current,
        );
        onCreated(text(created.id));
        return;
      }
      const problems = contractBlockers(contract, samples);
      if (problems.length > 0) {
        setError(problems[0]);
        return;
      }
      const ragMode = evalModule === "RAG" ? values.ragMode || text(benchmarkVersion.data?.ragMode) || null : null;
      if (evalModule === "RAG" && !ragMode) {
        setError("RAG 模块要选择评测方式：只评检索、只评生成，或检索加生成。");
        return;
      }
      if (modulePlan.selected.length === 0) {
        const present = modulePlan.skipped.map((item) => item.name).join("、") || "无";
        setError(`这份基准没有适用于${moduleLabel(evalModule)}的指标。基准里现有指标是：${present}。`);
        return;
      }
      const evaluatorVersionIds = modulePlan.selected.map((item) => item.id);
      const compatibility = await api.checkCompatibility(token, projectId, evalModule === "RAG" ? "rag" : "agent", {
        benchmarkVersionId: values.benchmarkVersionId,
        targetVersionId: values.targetVersionId,
        evaluatorVersionIds,
        ...(evalModule === "RAG" ? { ragMode } : {}),
      });
      if (Array.isArray(compatibility.incompatibleMetrics) && compatibility.incompatibleMetrics.length > 0) {
        setPreview(compatibility);
        setError(incompatibilityText(compatibility.incompatibleMetrics, compatibility.targetCapabilities));
        return;
      }
      const created = await api.createRun(
        token,
        projectId,
        {
          ...common,
          benchmarkVersionId: values.benchmarkVersionId,
          evaluatorVersionIds,
          ragMode,
          experimentAllowedChanges: values.experimentAllowedChanges,
        },
        keyRef.current,
      );
      onCreated(text(created.id));
    } catch (caught) {
      setError(errorPresentation(caught).detail);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="run-create">
      <p className="muted">选一份数据集和一个被测系统就能开始。参考答案只留在评测侧，不会发给被测系统。</p>
      {error ? <Alert type="error" message={error} style={{ marginBottom: 12 }} /> : null}
      <Form form={form} layout="vertical" onFinish={submit} requiredMark={false}>
        <Form.Item name="name" label="名称" rules={[{ required: true, message: "请填写名称" }]}>
          <Input placeholder={session?.category === "电气" ? "例如 质量管理检索评测" : "例如 海关智能体 第一轮"} />
        </Form.Item>
        <div className="run-create-grid">
        <VersionPicker
          label="数据集"
          versionName="datasetVersionId"
          kind="datasets"
          parents={datasets.data?.data ?? []}
          parentId={datasetId}
          onParentChange={setDatasetId}
          required={!benchmarkVersionId}
          disabled={Boolean(benchmarkVersionId)}
          token={token}
          projectId={projectId}
        />
        <VersionPicker
          label="被测系统"
          versionName="targetVersionId"
          kind="targets"
          parents={targets.data ?? []}
          required
          token={token}
          projectId={projectId}
        />
        </div>
        {targets.isSuccess && (targets.data ?? []).length === 0 ? (
          <p className="muted">
            还没有被测系统，先去 <Link to="/targets">被测系统</Link> 接入。
          </p>
        ) : null}
        {cases.isError && <p role="alert">{cases.error.message}</p>}
        {datasetVersionId && cases.isFetching && <p role="status">正在检查全部用例…</p>}
        {cases.isSuccess && <p>预计执行 {samples.length} 条用例</p>}
        {canRetrieve && (
          <Form.Item label="评分方案">
            <Select value={retrieval ? "retrieval" : "project"}
              onChange={value => setRetrievalVersion(value === "retrieval" ? datasetVersionId : "project")}
              options={[
                { value: "project", label: "项目默认评分" },
                { value: "retrieval", label: "知识库仅检索 · Top 3" },
              ]} />
          </Form.Item>
        )}
        {issue && <p role="alert">{issue}</p>}
        {retrieval ? (
          <p>仅检索 · Recall@3、Precision@3、MRR@3、NDCG@3 · 不使用外部评分模型</p>
        ) : <ScoringNote
          benchmark={Boolean(benchmarkVersionId)}
          lane={lane}
          model={scoringModel}
          standard={scoringStandard}
        />}
        {pickedDatasetVersionId && !benchmarkVersionId && cases.isSuccess ? (
          <p className="muted">会发给被测系统的字段：{sentInputSummary(samples).join("、") || "没有可发送的输入"}</p>
        ) : null}
        <Collapse
          ghost
          style={{ marginBottom: 16 }}
          items={[
            {
              key: "advanced",
              label: "高级选项",
              forceRender: true,
              children: (
                <>
                  <VersionPicker
                    label="Benchmark（可不填）"
                    versionName="benchmarkVersionId"
                    kind="benchmarks"
                    parents={benchmarks.data ?? []}
                    allowClear
                    token={token}
                    projectId={projectId}
                  />
                  <p className="muted">选了 Benchmark 就按它的数据集和指标跑，上面的数据集不再使用。</p>
                  {benchmarkVersionId ? (
                    <>
                      <Form.Item label="评测模块">
                        <Segmented
                          block
                          value={evalModule}
                          options={EVAL_MODULES.map((item) => ({ value: item.value, label: item.label }))}
                          onChange={(value) => setEvalModule(value as EvalModule)}
                        />
                        <p className="muted">
                          本次使用：{modulePlan.selected.map((item) => item.name).join("、") || "这份基准里还没有该模块的指标"}
                        </p>
                      </Form.Item>
                      {evalModule === "RAG" ? (
                        <Form.Item name="ragMode" label="RAG 评测方式">
                          <Select
                            placeholder="选择只评检索、只评生成，或检索加生成"
                            options={[
                              { value: "RETRIEVAL_ONLY", label: "只评检索" },
                              { value: "GENERATION_ONLY", label: "只评生成" },
                              { value: "END_TO_END", label: "检索加生成" },
                            ]}
                          />
                        </Form.Item>
                      ) : null}
                      <section className="contract-board">
                        <h2>智能体接口</h2>
                        <div className="contract-grid">
                          <div>
                            <span>发给智能体</span>
                            <Segmented
                              block
                              value={inputShape}
                              options={INPUT_SHAPES.map((item) => ({ value: item.value, label: item.label }))}
                              onChange={(value) => setInputShape(value as AgentInputShape)}
                            />
                          </div>
                          <div>
                            <span>用来评分</span>
                            <Segmented
                              block
                              value={outputShape}
                              options={OUTPUT_SHAPES.map((item) => ({ value: item.value, label: item.label }))}
                              onChange={(value) => setOutputShape(value as AgentOutputShape)}
                            />
                          </div>
                        </div>
                        {cases.isSuccess ? (
                          <p className="muted">
                            送出：{sentInputSummary(samples).join("、") || "无"}；只用于评分：
                            {scoreFieldSummary(samples).join("、") || "没有列出字段名"}
                          </p>
                        ) : null}
                        {blockers.map((item) => <Alert key={item} type="warning" showIcon message={item} style={{ marginTop: 8 }} />)}
                        {notes.map((item) => <Alert key={item} type="info" showIcon message={item} style={{ marginTop: 8 }} />)}
                      </section>
                      <Form.Item name="experimentAllowedChanges" label="允许变化的实验因素" initialValue={["target_version_id"]}>
                        <Select
                          mode="multiple"
                          options={[
                            { value: "target_version_id", label: "target_version_id" },
                            { value: "rag_mode", label: "rag_mode" },
                          ]}
                        />
                      </Form.Item>
                    </>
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
                  <Form.Item name="maxConcurrency" label="最大并发" initialValue={2}>
                    <InputNumber min={1} max={8} />
                  </Form.Item>
                  <Form.Item name="timeoutSeconds" label="单次超时（秒）" initialValue={300}>
                    <InputNumber min={1} max={600} />
                  </Form.Item>
                  <BootstrapActions token={token} projectId={projectId} onError={setError} onNotice={setPreview} />
                </>
              ),
            },
          ]}
        />
        <div className="run-create-actions">
          <Button onClick={onCancel}>取消</Button>
          <Button type="primary" htmlType="submit" loading={busy}>开始测评</Button>
        </div>
      </Form>
      {preview ? <SafeJson value={preview} /> : null}
    </div>
  );
}

function ScoringNote({
  benchmark,
  lane,
  model,
  standard,
}: {
  benchmark: boolean;
  lane: string | null;
  model: JsonRecord | undefined;
  standard: JsonRecord | undefined;
}) {
  if (benchmark) {
    return <Alert type="info" showIcon style={{ marginBottom: 16 }} message="按 Benchmark 的指标打分；项目里有使用中的打分模型时也会一起打分。" />;
  }
  if (!lane) {
    return <Alert type="info" showIcon style={{ marginBottom: 16 }} message="选好数据集后，这里会显示跑完用哪个模型打分。" />;
  }
  if (!model || !standard) {
    return (
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 16 }}
        message={
          <span>
            这类数据还没有{!model ? "使用中的打分模型" : "评分提示词"}，这次只执行不打分。可以先去
            <Link to={!model ? "/models" : "/standards"}>{!model ? "模型配置" : "评分标准"}</Link> 配好。
          </span>
        }
      />
    );
  }
  return (
    <Alert
      type="success"
      showIcon
      style={{ marginBottom: 16 }}
      message={`跑完自动用 ${text(model.name) || text(model.modelId)} 打分，提示词「${text(standard.name)}」。分数在详情页「打分」里看。`}
    />
  );
}

function moduleLabel(module: EvalModule): string {
  return EVAL_MODULES.find((item) => item.value === module)?.label ?? module;
}

function VersionPicker({
  label,
  versionName,
  kind,
  parents,
  parentId: controlledParentId,
  onParentChange,
  required = false,
  disabled = false,
  allowClear = false,
  token,
  projectId,
}: {
  label: string;
  versionName: keyof RunFormValues;
  kind: string;
  parents: { id?: unknown; name?: unknown }[];
  parentId?: string;
  onParentChange?: (value: string) => void;
  required?: boolean;
  disabled?: boolean;
  allowClear?: boolean;
  token: string;
  projectId: string;
}) {
  const form = Form.useFormInstance<RunFormValues>();
  const [ownParentId, setOwnParentId] = useState("");
  const parentId = controlledParentId ?? ownParentId;
  const versions = useQuery({
    queryKey: [kind, projectId, parentId],
    enabled: Boolean(parentId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, kind, parentId, signal),
  });
  const latest = versions.data?.find((item) => text(item.status) === "PUBLISHED") ?? versions.data?.[0];
  useEffect(() => {
    if (latest && !form.getFieldValue(versionName)) {
      form.setFieldValue(versionName, text(latest.id));
    }
  }, [form, latest, versionName]);

  function changeParent(value: string | undefined) {
    form.setFieldValue(versionName, undefined);
    setOwnParentId(value ?? "");
    onParentChange?.(value ?? "");
  }

  return (
    <div className="version-picker">
      <Form.Item label={label} required={required}>
        <Select
          value={parentId || undefined}
          disabled={disabled}
          allowClear={allowClear}
          placeholder={`选择${label.replace(/（.*）/, "")}`}
          onChange={changeParent}
          options={parents.map((item) => ({ value: text(item.id), label: text(item.name) }))}
        />
      </Form.Item>
      <Form.Item
        name={versionName}
        label="版本"
        hidden={!parentId}
        rules={required ? [{ required: true, message: `请选择${label}版本` }] : []}
      >
        <Select
          disabled={disabled}
          options={(versions.data ?? []).map((item) => ({
            value: text(item.id),
            label: `v${text(item.version)} · ${text(item.status)}${item.caseCount !== undefined ? ` · ${text(item.caseCount)} 条` : ""}`,
          }))}
        />
      </Form.Item>
    </div>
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
      <p className="muted">候选集按钮会导入仓库中的未审核样本，并登记确定性测试替身。它不会把这些样本标成公司黄金集。</p>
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
