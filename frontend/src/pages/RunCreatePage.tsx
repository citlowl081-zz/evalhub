import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Checkbox, Collapse, Form, Input, InputNumber, Modal, Segmented, Select } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { SafeJson } from "../components/States";
import { datasetLane, datasetTaskLane } from "../datasets/catalog";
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
import { groupMetricChoices, metricChoices, type RagMode } from "../flows/metricChoice";
import {
  EVAL_MODULES,
  arrayOfIds,
  incompatibilityText,
  metricRef,
  metricsForModule,
  type EvalModule,
} from "../flows/runModules";
import { errorPresentation, idempotencyKey, text } from "../lib/display";
import { toast } from "../lib/toast";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

type RunFormValues = {
  name?: string;
  datasetVersionId?: string;
  targetVersionId: string;
  benchmarkVersionId?: string;
  ragMode?: string;
  maxConcurrency: number;
  timeoutSeconds: number;
  experimentAllowedChanges: string[];
};

type DatasetOptionRow = {
  id?: unknown;
  name?: unknown;
  kind?: unknown;
  caseType?: unknown;
  caseTypes?: unknown;
};

export function runDatasetOptions<T extends DatasetOptionRow>(
  rows: T[],
  platform: EvalModule | null,
): T[] {
  if (!platform) {
    return rows;
  }
  return rows.filter(
    (row) =>
      datasetTaskLane({
        kind: text(row.kind),
        caseType: text(row.caseType),
        caseTypes: Array.isArray(row.caseTypes) ? row.caseTypes.map(text).filter(Boolean) : undefined,
      }) === platform,
  );
}

export function runTargetOptions<T extends { targetType?: unknown }>(
  rows: T[],
  platform: EvalModule | null,
): T[] {
  if (!platform) {
    return rows;
  }
  return rows.filter((row) => projectPlatform(text(row.targetType)) === platform);
}

export function runBenchmarkOptions<T extends { benchmarkType?: unknown }>(
  rows: T[],
  platform: EvalModule | null,
): T[] {
  if (!platform) {
    return rows;
  }
  return rows.filter((row) => text(row.benchmarkType) === platform);
}

export function RunCreateRedirect() {
  const [params] = useSearchParams();
  const datasetId = params.get("datasetId");
  return <Navigate to={`/runs?create=1${datasetId ? `&datasetId=${encodeURIComponent(datasetId)}` : ""}`} replace />;
}

export function RunCreateForm({
  initialDatasetId = "",
  initialModule = "AGENT",
  onCreated,
  onCancel,
}: {
  initialDatasetId?: string;
  initialModule?: EvalModule;
  onCreated: (runId: string) => void;
  onCancel: () => void;
}) {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const keyRef = useRef(idempotencyKey());
  const [form] = Form.useForm<RunFormValues>();
  const [preview, setPreview] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [evalModule, setEvalModule] = useState<EvalModule>(platform ?? initialModule);
  const [inputShape, setInputShape] = useState<AgentInputShape>("fields");
  const [outputShape, setOutputShape] = useState<AgentOutputShape>("fields");
  const [demoFlowId, setDemoFlowId] = useState("");
  const [datasetId, setDatasetId] = useState(initialDatasetId);
  const [metricIds, setMetricIds] = useState<string[]>([]);
  const [metricsTouched, setMetricsTouched] = useState(false);
  const benchmarkVersionId = Form.useWatch("benchmarkVersionId", form);
  const targetVersionId = Form.useWatch("targetVersionId", form);
  const pickedDatasetVersionId = Form.useWatch("datasetVersionId", form);
  const ragMode = ragModeOf(Form.useWatch("ragMode", form));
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
  const targetVersion = useQuery({
    queryKey: ["target-version", projectId, targetVersionId],
    enabled: Boolean(targetVersionId),
    queryFn: ({ signal }) => api.getTargetVersion(token, projectId, targetVersionId ?? "", signal),
  });
  const datasetVersionId = benchmarkVersionId
    ? text(benchmarkVersion.data?.datasetVersionId)
    : (pickedDatasetVersionId ?? "");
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
  const targetRows = runTargetOptions(targets.data ?? [], platform);
  const benchmarkRows = runBenchmarkOptions(benchmarks.data ?? [], platform);
  const blockers =
    benchmarkVersionId && cases.isSuccess && evalModule === "AGENT"
      ? contractBlockers(contract, samples)
      : [];
  const notes =
    benchmarkVersionId && cases.isSuccess && evalModule === "AGENT"
      ? contractNotes(contract, samples)
      : [];
  const modulePlan = metricsForModule(
    (evaluators.data ?? []).map((item) => metricRef(item)),
    arrayOfIds(benchmarkVersion.data?.evaluatorVersionIds),
    evalModule,
  );
  const dataset = (datasets.data?.data ?? []).find((row) => text(row.id) === datasetId);
  const caseLane = samples.map((item) => datasetLane(item.caseType)).find((item) => item) ?? null;
  const datasetTask = dataset
    ? datasetTaskLane({
        kind: text(dataset.kind),
        caseType: text(dataset.caseType),
        caseTypes: Array.isArray(dataset.caseTypes)
          ? dataset.caseTypes.map(text).filter(Boolean)
          : undefined,
      })
    : null;
  const lane = datasetTask ?? caseLane;
  const scoringModel = (providers.data ?? []).find(
    (row) => text(row.purpose) === "JUDGE" && text(row.caseType) === lane && row.active === true,
  );
  const scoringStandard = (standards.data ?? []).find((row) => text(row.caseType) === lane);
  const adapterConfig = targetVersion.data?.adapterConfig;
  const choices = useMemo(
    () =>
      metricChoices({
        lane,
        metrics: (evaluators.data ?? []).map(metricOffer),
        capabilities: Array.isArray(targetVersion.data?.capabilities)
          ? targetVersion.data.capabilities.map(String)
          : [],
        adapterName: text(targetVersion.data?.adapterName),
        adapterConfig:
          adapterConfig !== null && typeof adapterConfig === "object"
            ? (adapterConfig as Record<string, unknown>)
            : null,
        hasJudge: Boolean(scoringModel && scoringStandard),
        ragMode: evalModule === "RAG" ? ragMode : null,
      }),
    [adapterConfig, evaluators.data, evalModule, lane, ragMode, scoringModel, scoringStandard, targetVersion.data],
  );
  const defaultMetricKey = choices
    .filter((item) => item.defaultOn)
    .map((item) => item.id)
    .join(",");
  useEffect(() => {
    setMetricsTouched(false);
  }, [datasetId, targetVersionId, ragMode]);
  useEffect(() => {
    if (!metricsTouched) {
      setMetricIds(defaultMetricKey ? defaultMetricKey.split(",") : []);
    }
  }, [defaultMetricKey, metricsTouched]);

  async function submit(values: RunFormValues) {
    setBusy(true);
    const common = {
      name: values.name?.trim() || null,
      targetVersionId: values.targetVersionId,
      maxConcurrency: values.maxConcurrency,
      timeoutSeconds: values.timeoutSeconds,
      maxAttempts: 2,
      evaluatorMaxAttempts: 1,
      seed: 42,
      experimentName: values.name?.trim() || null,
      workflowId: demoFlow?.id ?? null,
    };
    try {
      if (!values.benchmarkVersionId) {
        if (!values.datasetVersionId) {
          toast("请选择数据集", "bad");
          return;
        }
        const datasetMode = evalModule === "RAG" ? values.ragMode || null : null;
        if (evalModule === "RAG" && !datasetMode) {
          toast("知识库要选择评测方式：只评检索、只评生成，或检索加生成。", "bad");
          return;
        }
        if (values.targetVersionId && targetVersion.isLoading) {
          toast("被测系统还在加载", "bad");
          return;
        }
        if (lane && evaluators.isLoading) {
          toast("指标还在加载", "bad");
          return;
        }
        const enabled = new Set(choices.filter((item) => item.enabled).map((item) => item.id));
        const created = await api.createRun(
          token,
          projectId,
          {
            ...common,
            datasetVersionId: values.datasetVersionId,
            ...(lane ? { evaluatorVersionIds: metricIds.filter((id) => enabled.has(id)) } : {}),
            ...(datasetMode
              ? { ragMode: datasetMode, experimentAllowedChanges: ["target_version_id", "rag_mode"] }
              : {}),
          },
          keyRef.current,
        );
        onCreated(text(created.id));
        return;
      }
      const problems = evalModule === "AGENT" ? contractBlockers(contract, samples) : [];
      if (problems.length > 0) {
        toast(problems[0], "bad");
        return;
      }
      const ragMode = evalModule === "RAG" ? values.ragMode || text(benchmarkVersion.data?.ragMode) || null : null;
      if (evalModule === "RAG" && !ragMode) {
        toast("知识库模块要选择评测方式：只评检索、只评生成，或检索加生成。", "bad");
        return;
      }
      if (modulePlan.selected.length === 0) {
        const present = modulePlan.skipped.map((item) => item.name).join("、") || "无";
        toast(`这个评测方案没有适用于${moduleLabel(evalModule)}的指标。方案里现有指标是：${present}。`, "bad");
        return;
      }
      const evaluatorVersionIds = modulePlan.selected.map((item) => item.id);
      const compatibility = await api.checkCompatibility(token, projectId, evalModule === "AGENT" ? "agent" : "rag", {
        benchmarkVersionId: values.benchmarkVersionId,
        targetVersionId: values.targetVersionId,
        evaluatorVersionIds,
        ...(evalModule === "RAG" ? { ragMode } : {}),
      });
      if (Array.isArray(compatibility.incompatibleMetrics) && compatibility.incompatibleMetrics.length > 0) {
        setPreview(compatibility);
        toast(incompatibilityText(compatibility.incompatibleMetrics, compatibility.targetCapabilities), "bad");
        return;
      }
      const allowedChanges = new Set(values.experimentAllowedChanges ?? ["target_version_id"]);
      if (ragMode) {
        allowedChanges.add("rag_mode");
      }
      const created = await api.createRun(
        token,
        projectId,
        {
          ...common,
          benchmarkVersionId: values.benchmarkVersionId,
          evaluatorVersionIds,
          ragMode,
          experimentAllowedChanges: [...allowedChanges],
        },
        keyRef.current,
      );
      onCreated(text(created.id));
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="run-create">
      <p className="muted">选一份数据集和一个被测系统就能开始。参考答案只留在评测侧，不会发给被测系统。</p>
      {platform ? <p className="muted">这个项目只做{platformLabel(platform)}测评。</p> : null}
      <Form form={form} layout="vertical" onFinish={submit} requiredMark={false}>
        <Form.Item name="name" label="运行备注（可不填）">
          <Input placeholder="不填时自动使用规范名称" />
        </Form.Item>
        <div className="run-create-grid">
        <VersionPicker
          label="数据集"
          versionName="datasetVersionId"
          kind="datasets"
          parents={runDatasetOptions(datasets.data?.data ?? [], platform)}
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
          parents={targetRows}
          required
          token={token}
          projectId={projectId}
        />
        </div>
        {targets.isSuccess && targetRows.length === 0 ? (
          <p className="muted">
            还没有被测系统，先去 <Link to="/targets">被测系统</Link> 接入。
          </p>
        ) : null}
        <ScoringNote
          benchmark={Boolean(benchmarkVersionId)}
          lane={lane}
          model={scoringModel}
          standard={scoringStandard}
          metricsReady={Boolean(targetVersionId) && targetVersion.isSuccess}
        />
        {evalModule === "RAG" && !benchmarkVersionId ? (
          <Form.Item name="ragMode" label="知识库评测方式" rules={[{ required: true, message: "请选择评测方式" }]}>
            <Select
              placeholder="先选只评检索、只评生成，或检索加生成"
              options={[
                { value: "RETRIEVAL_ONLY", label: "只评检索" },
                { value: "GENERATION_ONLY", label: "只评生成" },
                { value: "END_TO_END", label: "检索加生成" },
              ]}
            />
          </Form.Item>
        ) : null}
        {!benchmarkVersionId && lane && targetVersion.isSuccess && (evalModule !== "RAG" || ragMode) ? (
          <MetricPicker
            choices={choices}
            selected={metricIds}
            note={evalModule === "RAG" ? "灰掉的是这个评测方式用不上的，不能勾选。" : undefined}
            onChange={(ids) => {
              setMetricsTouched(true);
              setMetricIds(ids);
            }}
          />
        ) : null}
        {evalModule === "RAG" && !benchmarkVersionId && lane && targetVersion.isSuccess && !ragMode ? (
          <p className="muted">先选择评测方式，再勾选指标。</p>
        ) : null}
        {!benchmarkVersionId && lane && !targetVersion.isSuccess ? (
          <p className="muted">选好被测系统后，再勾选这次要算的指标。比较重要的几项会默认勾上。</p>
        ) : null}
        {pickedDatasetVersionId && !benchmarkVersionId && cases.isSuccess ? (
          <p className="muted">会发给被测系统的字段：{sentInputSummary(samples).join("、") || "没有可发送的输入"}</p>
        ) : null}
        {evalModule === "RAG" ? (
          <>
            <p className="muted">没有自己的测试集时，可以载入仓库里的未审核候选集。它配的是确定性检索替身，不是公司黄金集。</p>
            <Button
              onClick={async () => {
                try {
                  setPreview(await api.bootstrap(token, projectId, "rag"));
                } catch (caught) {
                  toast(errorPresentation(caught).detail, "bad");
                }
              }}
            >
              载入知识库未审核候选集
            </Button>
          </>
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
                    label="评测方案（可不填）"
                    versionName="benchmarkVersionId"
                    kind="benchmarks"
                    parents={benchmarkRows}
                    allowClear
                    token={token}
                    projectId={projectId}
                  />
                  <p className="muted">选了评测方案就按它的数据集和指标跑，上面的数据集不再使用。</p>
                  {benchmarkVersionId ? (
                    <>
                      {platform ? (
                        <p className="muted">
                          本次使用：{modulePlan.selected.map((item) => item.name).join("、") || "这个评测方案里还没有该模块的指标"}
                        </p>
                      ) : (
                        <Form.Item label="评测模块">
                          <Segmented
                            block
                            value={evalModule}
                            options={EVAL_MODULES.map((item) => ({ value: item.value, label: item.label }))}
                            onChange={(value) => setEvalModule(value as EvalModule)}
                          />
                          <p className="muted">
                            本次使用：{modulePlan.selected.map((item) => item.name).join("、") || "这个评测方案里还没有该模块的指标"}
                          </p>
                        </Form.Item>
                      )}
                      {evalModule === "AGENT" ? (
                        <>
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
                              options={[{ value: "target_version_id", label: "被测系统版本" }]}
                            />
                          </Form.Item>
                        </>
                      ) : evalModule === "RAG" ? (
                        <Form.Item name="experimentAllowedChanges" label="允许变化的实验因素" initialValue={["target_version_id"]}>
                          <Select
                            mode="multiple"
                            options={[
                              { value: "target_version_id", label: "被测系统版本" },
                              { value: "rag_mode", label: "知识库模式" },
                            ]}
                          />
                        </Form.Item>
                      ) : null}
                    </>
                  ) : null}
                  {platform === "RAG" || platform === "LLM" ? null : (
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
                  )}
                  <Form.Item name="maxConcurrency" label="最大并发" initialValue={2}>
                    <InputNumber min={1} max={8} />
                  </Form.Item>
                  <Form.Item name="timeoutSeconds" label="单次超时（秒）" initialValue={300}>
                    <InputNumber min={1} max={600} />
                  </Form.Item>
                  <BootstrapActions
                    token={token}
                    projectId={projectId}
                    platform={platform}
                    onError={(value) => toast(value, "bad")}
                    onNotice={setPreview}
                  />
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
      <Modal
        title="操作结果"
        open={preview !== null}
        footer={null}
        destroyOnClose
        onCancel={() => setPreview(null)}
      >
        <SafeJson value={preview} />
      </Modal>
    </div>
  );
}

function ScoringNote({
  benchmark,
  lane,
  model,
  standard,
  metricsReady,
}: {
  benchmark: boolean;
  lane: string | null;
  model: JsonRecord | undefined;
  standard: JsonRecord | undefined;
  metricsReady: boolean;
}) {
  if (benchmark) {
    return <Alert type="info" showIcon style={{ marginBottom: 16 }} message="按评测方案里的指标打分；项目里有使用中的打分模型时也会一起打分。" />;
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
      message={
        metricsReady
          ? `提示词评分使用 ${text(model.name) || text(model.modelId)}，标准「${text(standard.name)}」。比较重要的指标已经勾上，可以再改。`
          : `提示词评分会使用 ${text(model.name) || text(model.modelId)}，标准「${text(standard.name)}」。`
      }
    />
  );
}

function ragModeOf(value: unknown): RagMode | null {
  if (value === "RETRIEVAL_ONLY" || value === "GENERATION_ONLY" || value === "END_TO_END") {
    return value;
  }
  return null;
}

function MetricPicker({
  choices,
  selected,
  onChange,
  note,
}: {
  choices: ReturnType<typeof metricChoices>;
  selected: string[];
  onChange: (ids: string[]) => void;
  note?: string;
}) {
  const groups = groupMetricChoices(choices);
  return (
    <section className="metric-picker">
      <h2>这次计算的指标</h2>
      <p className="muted">
        {note ?? "默认勾上现在会自动算的几项。其余能选的可以加上；灰掉的是这个被测系统给不出结果，或者还缺打分模型、向量模型。"}
      </p>
      {groups.map((group) => (
        <div key={group.kind} className="metric-choice-group">
          <h3>{group.kind}</h3>
          <div className="metric-choice-grid">
            {group.rows.map((row) => (
              <div key={row.id} className={row.enabled ? "metric-choice" : "metric-choice is-disabled"}>
                <Checkbox
                  checked={row.enabled && selected.includes(row.id)}
                  disabled={!row.enabled}
                  onChange={(event) =>
                    onChange(
                      event.target.checked
                        ? [...selected, row.id]
                        : selected.filter((id) => id !== row.id),
                    )
                  }
                />
                <span>
                  <strong>{row.title}</strong>
                  <span className="muted">{row.reason ?? row.summary}</span>
                </span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </section>
  );
}

function metricOffer(item: JsonRecord) {
  const config = item.config;
  return {
    id: text(item.id),
    name: text(item.name),
    appliesTo: Array.isArray(item.appliesTo) ? item.appliesTo.map(String) : [],
    requiredFields: Array.isArray(item.requiredFields) ? item.requiredFields.map(String) : [],
    config: config !== null && typeof config === "object" ? (config as Record<string, unknown>) : null,
  };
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
  parents: { id?: unknown; name?: unknown; displayName?: unknown }[];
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
          options={parents.map((item) => ({
            value: text(item.id),
            label: text(item.displayName) || text(item.name),
          }))}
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
  platform,
  onError,
  onNotice,
}: {
  token: string;
  projectId: string;
  platform: ReturnType<typeof projectPlatform>;
  onError: (value: string) => void;
  onNotice: (value: unknown) => void;
}) {
  if (platform === "RAG" || platform === "LLM") {
    return null;
  }
  return (
    <div style={{ marginTop: 16 }}>
      <p className="muted">候选集会导入仓库中的未审核样本，并登记确定性测试替身。它不会把这些样本标成公司黄金集。</p>
      {platform ? null : (
        <Button
          onClick={async () => {
            try {
              onNotice(await api.bootstrap(token, projectId, "rag"));
            } catch (caught) {
              onError(errorPresentation(caught).detail);
            }
          }}
        >
          载入知识库未审核候选集
        </Button>
      )}
      <Button
        style={{ marginLeft: platform ? 0 : 8 }}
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
