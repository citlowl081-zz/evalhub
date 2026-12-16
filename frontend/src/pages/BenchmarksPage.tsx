import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Empty, Form, Input, InputNumber, Segmented, Select, Space, Tag } from "antd";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { categoryOf, datasetTaskLane } from "../datasets/catalog";
import { describeMetric } from "../evaluators/catalog";
import { asRecord, errorPresentation, numberOrNull, text } from "../lib/display";
import { toast } from "../lib/toast";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

const BENCHMARK_TYPES = [
  { value: "RAG", label: "知识库" },
  { value: "AGENT", label: "Agent" },
  { value: "LLM", label: "通用 LLM" },
  { value: "MIXED", label: "混合" },
];

const RAG_MODES = [
  { value: "RETRIEVAL_ONLY", label: "只评检索" },
  { value: "GENERATION_ONLY", label: "只评生成" },
  { value: "END_TO_END", label: "检索加生成" },
];

const EMPTY_METRICS: string[] = [];

type ResultState =
  | { kind: "created"; name: string; detail: JsonRecord }
  | { kind: "compatibility"; name: string; detail: JsonRecord };

type BenchmarkFormValues = {
  name: string;
  benchmarkType: string;
  datasetId: string;
  datasetVersionId: string;
  evaluatorNames: string[];
  trialsPerCase: number;
  ragMode?: string;
  targetVersionId?: string;
};

export function benchmarkMetricOptions(rows: JsonRecord[] | undefined, benchmarkType: string) {
  const byName = new Map<
    string,
    { value: string; label: string; version: number; summary: string }
  >();
  for (const row of rows ?? []) {
    const name = text(row.name);
    const appliesTo = Array.isArray(row.appliesTo) ? row.appliesTo.map(text) : [];
    if (!name || (benchmarkType !== "MIXED" && !appliesTo.includes(benchmarkType))) {
      continue;
    }
    const version = numberOrNull(row.version) ?? 0;
    const previous = byName.get(name);
    if (previous && previous.version >= version) {
      continue;
    }
    const copy = describeMetric(name);
    byName.set(name, {
      value: name,
      label: `${copy.title} · ${copy.kind}`,
      version,
      summary: copy.summary,
    });
  }
  return [...byName.values()].sort((left, right) => left.label.localeCompare(right.label, "zh"));
}

function typeLabel(value: unknown): string {
  const raw = text(value);
  return BENCHMARK_TYPES.find((item) => item.value === raw)?.label ?? (raw || "未分类");
}

function ragModeLabel(value: unknown): string {
  return RAG_MODES.find((item) => item.value === text(value))?.label ?? "未选择";
}

export function BenchmarksPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const platformName = platformLabel(platform);
  const [form] = Form.useForm<BenchmarkFormValues>();
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<ResultState | null>(null);
  const watchedBenchmarkType = Form.useWatch("benchmarkType", form) as string | undefined;
  const benchmarkType = platform ?? watchedBenchmarkType ?? "RAG";
  const datasetId = text(Form.useWatch("datasetId", form));
  const datasetVersionId = text(Form.useWatch("datasetVersionId", form));
  const metricNames = (Form.useWatch("evaluatorNames", form) as string[] | undefined) ?? EMPTY_METRICS;
  const trialsPerCase = numberOrNull(Form.useWatch("trialsPerCase", form)) ?? 1;
  const ragMode = Form.useWatch("ragMode", form);

  const datasets = useQuery({
    queryKey: ["datasets", projectId, "benchmarks"],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const datasetVersions = useQuery({
    queryKey: ["dataset-versions", projectId, datasetId],
    enabled: Boolean(datasetId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, "datasets", datasetId, signal),
  });
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const benchmarks = useQuery({
    queryKey: ["benchmarks", projectId],
    queryFn: ({ signal }) => api.listBenchmarks(token, projectId, signal),
  });
  const targetVersions = useQuery({
    queryKey: ["benchmark-target-versions", projectId, benchmarkType],
    queryFn: async ({ signal }) => {
      const targets = await api.listTargets(token, projectId, signal);
      const groups = await Promise.all(
        targets
          .filter(
            (target) =>
              benchmarkType === "MIXED" ||
              projectPlatform(text(target.targetType)) === benchmarkType,
          )
          .map(async (target) => {
          const targetId = text(target.id);
          const versions = await api.listVersions(token, projectId, "targets", targetId, signal);
          return versions.map((version) => ({
            value: text(version.id),
            label: `${text(target.name)} · v${text(version.version)} · ${text(version.status)}`,
          }));
          }),
      );
      return groups.flat().sort((left, right) => left.label.localeCompare(right.label, "zh"));
    },
  });

  const datasetRows = (datasets.data?.data ?? []).filter((row) => {
    if (benchmarkType === "MIXED") {
      return true;
    }
    const lane = datasetTaskLane({
      kind: text(row.kind),
      caseType: text(row.caseType),
      caseTypes: Array.isArray(row.caseTypes) ? row.caseTypes.map(text).filter(Boolean) : undefined,
    });
    return lane === benchmarkType || (Boolean(platform) && lane === null);
  });
  const visibleBenchmarks = (benchmarks.data ?? []).filter(
    (item) => !platform || text(item.benchmarkType) === platform,
  );
  const selectedDataset = datasetRows.find((item) => text(item.id) === datasetId);
  const selectedVersion = (datasetVersions.data ?? []).find(
    (item) => text(item.id) === datasetVersionId,
  );
  const metricOptions = useMemo(
    () => benchmarkMetricOptions(evaluators.data, benchmarkType),
    [benchmarkType, evaluators.data],
  );
  const metricSummary = useMemo(
    () =>
      metricNames.map((name) => {
        const copy = describeMetric(name);
        return { name, title: copy.title, summary: copy.summary };
      }),
    [metricNames],
  );

  async function refreshBenchmarks() {
    await queryClient.invalidateQueries({ queryKey: ["benchmarks", projectId] });
  }

  async function create(values: BenchmarkFormValues) {
    setSaving(true);
    setResult(null);
    try {
      const kind = platform ?? values.benchmarkType;
      const benchmark = await api.createBenchmark(token, projectId, {
        name: values.name.trim(),
        benchmarkType: kind,
      });
      const version = await api.createBenchmarkVersion(token, projectId, text(benchmark.id), {
        datasetVersionId: values.datasetVersionId,
        evaluatorNames: values.evaluatorNames,
        trialsPerCase: values.trialsPerCase,
        thresholdPolicy: {},
        ragMode: kind === "RAG" ? values.ragMode || null : null,
        publish: true,
      });
      setResult({ kind: "created", name: values.name.trim(), detail: version });
      toast(`已创建并冻结「${values.name.trim()}」`);
      form.resetFields();
      await refreshBenchmarks();
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    } finally {
      setSaving(false);
    }
  }

  async function checkCompatibility() {
    let values: BenchmarkFormValues;
    try {
      const fields = [
        "name",
        "datasetId",
        "datasetVersionId",
        "evaluatorNames",
        "trialsPerCase",
        "targetVersionId",
      ];
      if (!platform) {
        fields.push("benchmarkType");
      }
      if (benchmarkType === "RAG") {
        fields.push("ragMode");
      }
      values = await form.validateFields(fields);
    } catch {
      return;
    }
    if (!values.targetVersionId) {
      toast("请先选择用于检查的被测版本", "bad");
      return;
    }
    setChecking(true);
    setResult(null);
    try {
      const kind = platform ?? values.benchmarkType;
      const benchmark = await api.createBenchmark(token, projectId, {
        name: `${values.name.trim()}-兼容性检查`,
        benchmarkType: kind,
      });
      const version = await api.createBenchmarkVersion(token, projectId, text(benchmark.id), {
        datasetVersionId: values.datasetVersionId,
        evaluatorNames: values.evaluatorNames,
        trialsPerCase: values.trialsPerCase || 1,
        thresholdPolicy: {},
        ragMode: kind === "RAG" ? values.ragMode || null : null,
        publish: false,
      });
      const response = await api.checkCompatibility(
        token,
        projectId,
        kind === "AGENT" ? "agent" : "rag",
        {
          benchmarkVersionId: text(version.id),
          targetVersionId: values.targetVersionId,
          ragMode: kind === "RAG" ? values.ragMode || null : null,
        },
      );
      setResult({ kind: "compatibility", name: values.name.trim(), detail: response });
      toast("兼容性检查完成；检查会保留一个未发布的草稿方案。");
      await refreshBenchmarks();
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    } finally {
      setChecking(false);
    }
  }

  return (
    <div className="page benchmark-page">
      <div className="page-heading">
        <div>
          <h1>评测方案</h1>
          <p>
            {platform
              ? `当前项目只创建和显示${platformName}评测方案。`
              : ""}
            把数据集版本、评测指标和重复次数冻结成可复用的方案。创建后，流水线可以直接引用它。
          </p>
        </div>
      </div>
      <div className="benchmark-layout">
        <section className="panel benchmark-form-panel">
          <div className="panel-head">
            <div>
              <h2>新建评测方案</h2>
              <p className="muted">发布后不可修改，需要调整时请新建一个版本。</p>
            </div>
          </div>
          <Form
            form={form}
            layout="vertical"
            className="benchmark-form"
            initialValues={{ benchmarkType: platform ?? "RAG", trialsPerCase: 1 }}
            onFinish={(values) => void create(values)}
          >
            <div className="benchmark-form-grid">
              <Form.Item
                name="name"
                label="名称"
                rules={[{ required: true, message: "请填写评测方案名称" }]}
              >
                <Input placeholder="例如：质量管理知识库检索评测" />
              </Form.Item>
              {platform ? (
                <Form.Item name="benchmarkType" hidden>
                  <Input />
                </Form.Item>
              ) : (
                <Form.Item name="benchmarkType" label="评测类型">
                  <Segmented
                    block
                    options={BENCHMARK_TYPES}
                    onChange={(value) => {
                      form.setFieldsValue({
                        datasetId: undefined,
                        datasetVersionId: undefined,
                        evaluatorNames: [],
                        ragMode: value === "AGENT" ? undefined : form.getFieldValue("ragMode"),
                      });
                    }}
                  />
                </Form.Item>
              )}
            </div>

            <div className="benchmark-section-label">评测范围</div>
            <div className="benchmark-form-grid">
              <Form.Item
                name="datasetId"
                label="数据集"
                rules={[{ required: true, message: "请选择数据集" }]}
              >
                <Select
                  showSearch
                  optionFilterProp="label"
                  placeholder="选择数据集"
                  options={datasetRows.map((item) => ({
                    value: text(item.id),
                    label: `${text(item.name)} · ${categoryOf(text(item.kind)).label}`,
                  }))}
                  onChange={() => form.setFieldValue("datasetVersionId", undefined)}
                />
              </Form.Item>
              <Form.Item
                name="datasetVersionId"
                label="数据集版本"
                rules={[{ required: true, message: "请选择数据集版本" }]}
              >
                <Select
                  loading={datasetVersions.isLoading}
                  disabled={!datasetId}
                  placeholder={datasetId ? "选择版本" : "先选择数据集"}
                  options={(datasetVersions.data ?? []).map((item) => ({
                    value: text(item.id),
                    label: `v${text(item.version)} · ${text(item.status)}`,
                  }))}
                />
              </Form.Item>
            </div>
            <Form.Item
              name="evaluatorNames"
              label="评测指标"
              rules={[{ required: true, message: "请至少选择一个评测指标" }]}
              extra="同一指标只显示最新版本；切换评测类型后，不适用于该类型的指标会自动隐藏。"
            >
              <Select
                mode="multiple"
                showSearch
                optionFilterProp="label"
                maxTagCount="responsive"
                placeholder="选择本次要计算的指标"
                options={metricOptions}
              />
            </Form.Item>

            <div className="benchmark-section-label">执行策略</div>
            <div className="benchmark-form-grid">
              <Form.Item name="trialsPerCase" label="每条样本重复次数">
                <InputNumber min={1} max={20} style={{ width: "100%" }} />
              </Form.Item>
              {benchmarkType === "RAG" ? (
                <Form.Item name="ragMode" label="知识库评测方式">
                  <Select
                    allowClear
                    placeholder="选择评测方式"
                    options={RAG_MODES}
                  />
                </Form.Item>
              ) : null}
            </div>
            <Form.Item
              name="targetVersionId"
              label="兼容性检查使用的被测版本（可选）"
              extra="只用于检查方案是否适配；不会改变本次冻结配置。"
            >
              <Select
                allowClear
                showSearch
                optionFilterProp="label"
                loading={targetVersions.isLoading}
                placeholder="不检查兼容性"
                options={targetVersions.data ?? []}
              />
            </Form.Item>
            <Space wrap className="benchmark-actions">
              <Button type="primary" htmlType="submit" loading={saving} disabled={checking}>
                创建并冻结
              </Button>
              <Button onClick={() => void checkCompatibility()} loading={checking} disabled={saving}>
                检查兼容性
              </Button>
              <Button
                onClick={() => {
                  form.resetFields();
                  setResult(null);
                }}
              >
                重置
              </Button>
            </Space>
          </Form>
        </section>

        <aside className="benchmark-aside">
          <section className="panel benchmark-summary-panel">
            <div className="panel-head">
              <div>
                <h2>当前配置</h2>
                <p className="muted">创建前先核对，避免选错数据集或指标。</p>
              </div>
            </div>
            <dl className="benchmark-summary-list">
              <div>
                <dt>类型</dt>
                <dd>{typeLabel(benchmarkType)}</dd>
              </div>
              <div>
                <dt>数据集</dt>
                <dd>{selectedDataset ? text(selectedDataset.name) : "未选择"}</dd>
              </div>
              <div>
                <dt>版本</dt>
                <dd>
                  {selectedVersion
                    ? `v${text(selectedVersion.version)} · ${text(selectedVersion.status)}`
                    : "未选择"}
                </dd>
              </div>
              <div>
                <dt>指标</dt>
                <dd>{metricNames.length > 0 ? `${metricNames.length} 项` : "未选择"}</dd>
              </div>
              <div>
                <dt>重复次数</dt>
                <dd>{trialsPerCase} 次</dd>
              </div>
              {benchmarkType === "RAG" ? (
                <div>
                  <dt>知识库模式</dt>
                  <dd>{ragModeLabel(ragMode)}</dd>
                </div>
              ) : null}
            </dl>
            {metricSummary.length > 0 ? (
              <ul className="benchmark-metric-list">
                {metricSummary.map((item) => (
                  <li key={item.name}>
                    <strong>{item.title}</strong>
                    <span>{item.summary}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>

          <section className="panel benchmark-list-panel">
            <div className="panel-head">
              <div>
                <h2>已有评测方案</h2>
                <p className="muted">共 {visibleBenchmarks.length} 个</p>
              </div>
            </div>
            {benchmarks.isLoading ? <p className="muted">正在读取…</p> : null}
            {benchmarks.error ? (
              <Alert type="error" showIcon message={errorPresentation(benchmarks.error).detail} />
            ) : null}
            {benchmarks.isSuccess && visibleBenchmarks.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有评测方案" />
            ) : null}
            <div className="benchmark-list">
              {visibleBenchmarks.map((item) => (
                <article key={text(item.id)} className="benchmark-list-item">
                  <div className="benchmark-list-head">
                    <strong>{text(item.name) || "未命名方案"}</strong>
                    <Tag>{typeLabel(item.benchmarkType)}</Tag>
                  </div>
                  <p>{text(item.description) || "没有填写说明"}</p>
                </article>
              ))}
            </div>
          </section>
        </aside>
      </div>

      {result ? (
        <ResultBanner
          result={result}
          onRun={() =>
            navigate(platform ? `/runs?create=1&module=${platform}` : "/runs?create=1")
          }
        />
      ) : null}
    </div>
  );
}

function ResultBanner({ result, onRun }: { result: ResultState; onRun: () => void }) {
  const detail = asRecord(result.detail) ?? {};
  if (result.kind === "created") {
    return (
      <section className="panel benchmark-result-panel" aria-live="polite">
        <Alert
          type="success"
          showIcon
          message="评测方案已创建并冻结"
          description={`${result.name} 已生成冻结版本 ${text(detail.id)}。创建测评时可以直接选择这个方案。`}
        />
        <Space>
          <Button type="primary" onClick={onRun}>
            去创建测评
          </Button>
          <span className="muted">也可以在高级选项中选择这个评测方案。</span>
        </Space>
      </section>
    );
  }
  const incompatible = Array.isArray(detail.incompatibleMetrics)
    ? detail.incompatibleMetrics
    : [];
  const reasons = incompatible
    .map((item) => {
      const row = asRecord(item) ?? {};
      const name = text(row.name) || "未命名指标";
      const values = Array.isArray(row.reasons) ? row.reasons.map(text).join("；") : "";
      return values ? `${name}：${values}` : name;
    })
    .join("；");
  return (
    <section className="panel benchmark-result-panel" aria-live="polite">
      <Alert
        type={incompatible.length > 0 ? "warning" : "success"}
        showIcon
        message={incompatible.length > 0 ? "兼容性检查未通过" : "兼容性检查通过"}
        description={
          incompatible.length > 0
            ? `${result.name} 有 ${incompatible.length} 个指标不适用于当前被测版本：${reasons}`
            : `${result.name} 可以用于当前被测版本。检查过程中会保留一个未发布草稿。`
        }
      />
    </section>
  );
}
