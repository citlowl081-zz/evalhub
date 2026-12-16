import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Checkbox, Empty, Form, Input, InputNumber, Modal, Segmented, Select, Space, Table, Tag } from "antd";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { datasetTaskLane } from "../datasets/catalog";
import { describeMetric, latestMetricVersions, shownInAgentChoice } from "../evaluators/catalog";
import { errorPresentation, text } from "../lib/display";
import { toast } from "../lib/toast";
import { platformLabel, projectPlatform } from "../projects/platform";
import { groupByKind } from "../reports/matrix";
import { useSession } from "../session";

type Version = {
  id: string;
  version: number;
  status: string;
  createdAt: string;
  datasetId: string;
  datasetName: string;
  datasetVersion: number | null;
  caseCount: number | null;
  metrics: string[];
  trialsPerCase: number;
  ragMode: string;
  runCount: number;
};
type BenchRun = {
  id: string;
  pipelineCode: string;
  name: string;
  status: string;
  lane: string;
  targetName: string;
  createdAt: string;
  averageScore: number | null;
  scoredCount: number;
  metricCount: number;
  benchmarkVersion: number | null;
};
type Bench = {
  id: string;
  name: string;
  benchmarkType: string;
  auto: boolean;
  versions: Version[];
  runs: BenchRun[];
};

const TYPE_LABEL: Record<string, string> = { RAG: "知识库", AGENT: "Agent", MIXED: "混合", LLM: "通用 LLM" };
const KB_MODE: Record<string, string> = {
  RETRIEVAL_ONLY: "只评检索",
  GENERATION_ONLY: "只评生成",
  END_TO_END: "端到端",
};

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function readBench(row: JsonRecord, platform: ReturnType<typeof projectPlatform>): Bench {
  const versions = Array.isArray(row.versions) ? (row.versions as JsonRecord[]) : [];
  const runs = Array.isArray(row.runs) ? (row.runs as JsonRecord[]) : [];
  return {
    id: text(row.id),
    name: text(row.name),
    benchmarkType: text(row.benchmarkType),
    auto: row.auto === true,
    versions: versions
      .map((item) => ({
        id: text(item.id),
        version: Number(item.version) || 0,
        status: text(item.status),
        createdAt: text(item.createdAt),
        datasetId: text(item.datasetId),
        datasetName: text(item.datasetName),
        datasetVersion: numberOrNull(item.datasetVersion),
        caseCount: numberOrNull(item.caseCount),
        metrics: Array.isArray(item.metrics) ? item.metrics.map(text) : [],
        trialsPerCase: Number(item.trialsPerCase) || 1,
        ragMode: text(item.ragMode),
        runCount: Number(item.runCount) || 0,
      }))
      .sort((a, b) => b.version - a.version),
    runs: runs
      .filter((item) => !platform || text(item.lane) === platform)
      .map((item) => ({
        id: text(item.id),
        pipelineCode: text(item.pipelineCode),
        name: text(item.name),
        status: text(item.status),
        lane: text(item.lane),
        targetName: text(item.targetName),
        createdAt: text(item.createdAt),
        averageScore: numberOrNull(item.averageScore),
        scoredCount: Number(item.scoredCount) || 0,
        metricCount: Number(item.metricCount) || 0,
        benchmarkVersion: numberOrNull(item.benchmarkVersion),
      })),
  };
}

function displayName(bench: Bench): string {
  const latest = bench.versions[0];
  if (bench.auto && latest?.datasetName) {
    return latest.datasetVersion === null ? latest.datasetName : `${latest.datasetName} v${latest.datasetVersion}`;
  }
  return bench.name;
}

function day(value: string): string {
  return value ? value.slice(0, 10) : "—";
}

export function BenchmarksPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const platformName = platformLabel(platform);
  const [scope, setScope] = useState<"used" | "all">("used");
  const [picked, setPicked] = useState("");
  const [creating, setCreating] = useState(false);
  const overview = useQuery({
    queryKey: ["benchmark-overview", projectId],
    queryFn: ({ signal }) => api.benchmarkOverview(token, projectId, signal),
  });
  const all = useMemo(
    () =>
      (overview.data ?? [])
        .map((row) => readBench(row, platform))
        .filter((item) => !platform || item.benchmarkType === platform),
    [overview.data, platform],
  );
  const used = all.filter((item) => item.runs.length > 0);
  const listed = scope === "used" ? used : all;
  const selected = listed.find((item) => item.id === picked) ?? listed[0];

  return (
    <div className="page benchmarks">
      <div className="page-heading">
        <div>
          <h1>评测方案</h1>
          <p>
            {platform ? `当前项目只创建和显示${platformName}评测方案。` : ""}
            评测方案冻结一份数据集版本、一组指标和重复次数。同一个评测方案版本下的测评才能直接比较。
          </p>
        </div>
        <Button type="primary" onClick={() => setCreating(true)}>
          新建评测方案
        </Button>
      </div>
      <QueryState isLoading={overview.isLoading} error={overview.error}>
        <div className="bm-toolbar">
          <Segmented
            value={scope}
            onChange={(value) => setScope(value as "used" | "all")}
            options={[
              { value: "used", label: `跑过的 ${used.length}` },
              { value: "all", label: `全部 ${all.length}` },
            ]}
          />
        </div>
        {listed.length === 0 ? (
          <Empty
            description={
              scope === "used"
                ? "还没有测评用过评测方案"
                : platform
                  ? `当前项目还没有${platformName}评测方案`
                  : "还没有评测方案"
            }
          />
        ) : (
          <Table
            size="middle"
            rowKey="id"
            dataSource={listed}
            pagination={listed.length > 10 ? { pageSize: 10, showSizeChanger: false } : false}
            rowClassName={(row) => (row.id === selected?.id ? "bm-row-picked" : "")}
            onRow={(row) => ({ onClick: () => setPicked(row.id) })}
            columns={[
              {
                title: "名称",
                render: (_value, row) => (
                  <span>
                    <b>{displayName(row)}</b>
                    {row.auto ? (
                      <Tag className="bm-tag" title="按数据集自动生成，指标在每次测评里选">
                        自动
                      </Tag>
                    ) : null}
                  </span>
                ),
              },
              { title: "类型", width: 80, render: (_value, row) => TYPE_LABEL[row.benchmarkType] ?? row.benchmarkType },
              { title: "用例", width: 70, render: (_value, row) => row.versions[0]?.caseCount ?? "—" },
              {
                title: "指标",
                width: 90,
                render: (_value, row) => (row.versions[0]?.metrics.length ? row.versions[0].metrics.length : <span className="muted">每次选</span>),
              },
              { title: "版本", width: 70, render: (_value, row) => (row.versions[0] ? `v${row.versions[0].version}` : "—") },
              { title: "跑过", width: 70, render: (_value, row) => `${row.runs.length} 次` },
              { title: "评分走势", width: 150, render: (_value, row) => <Sparkline runs={row.runs} /> },
            ]}
          />
        )}
        {selected ? (
          <Detail
            key={selected.id}
            bench={selected}
            onCompare={(a, b) => navigate(`/experiments?left=${a}&right=${b}`)}
          />
        ) : null}
      </QueryState>
      {creating ? (
        <CreateBenchmark
          token={token}
          projectId={projectId}
          platform={platform}
          onClose={() => setCreating(false)}
        />
      ) : null}
    </div>
  );
}

function Sparkline({ runs }: { runs: BenchRun[] }) {
  const points = runs
    .filter((item) => item.averageScore !== null)
    .slice()
    .reverse()
    .map((item) => item.averageScore as number);
  if (points.length === 0) return <span className="muted">还没有评分</span>;
  const width = 90;
  const height = 22;
  const step = points.length > 1 ? width / (points.length - 1) : 0;
  const path = points.map((value, index) => `${(index * step).toFixed(1)},${(height - value * height).toFixed(1)}`).join(" ");
  const last = points[points.length - 1];
  return (
    <span className="bm-spark">
      <svg width={width} height={height} viewBox={`-2 -2 ${width + 4} ${height + 4}`} aria-hidden>
        <polyline points={path} fill="none" stroke="#4b7bec" strokeWidth={1.5} />
        <circle cx={(points.length - 1) * step} cy={height - last * height} r={2.5} fill="#4b7bec" />
      </svg>
      <b>{last.toFixed(2)}</b>
    </span>
  );
}

function Detail({ bench, onCompare }: { bench: Bench; onCompare: (left: string, right: string) => void }) {
  const navigate = useNavigate();
  const [versionId, setVersionId] = useState(bench.versions[0]?.id ?? "");
  const [chosen, setChosen] = useState<string[]>([]);
  const version = bench.versions.find((item) => item.id === versionId) ?? bench.versions[0];
  const groups = groupByKind(
    (version?.metrics ?? []).map((name) => describeMetric(name)),
    (item) => item.kind,
  );
  const ordered = bench.runs.filter((item) => item.id === chosen[0] || item.id === chosen[1]).reverse();
  const createRun = () => {
    const query = new URLSearchParams({ create: "1" });
    if (version?.datasetId) query.set("datasetId", version.datasetId);
    if (["RAG", "AGENT", "LLM"].includes(bench.benchmarkType)) {
      query.set("module", bench.benchmarkType);
    }
    navigate(`/runs?${query.toString()}`);
  };

  return (
    <section className="bm-detail">
      <header>
        <div>
          <h2>{displayName(bench)}</h2>
          <span className="muted">
            {bench.auto ? "按数据集自动生成，第一次用这个数据集测评时建立" : TYPE_LABEL[bench.benchmarkType] ?? bench.benchmarkType}
          </span>
        </div>
        <Space>
          {bench.versions.length > 1 ? (
            <Select
              size="small"
              value={version?.id}
              onChange={setVersionId}
              options={bench.versions.map((item) => ({ value: item.id, label: `v${item.version}` }))}
            />
          ) : null}
          <Button onClick={createRun}>用它创建测评</Button>
        </Space>
      </header>

      {version ? (
        <div className="bm-frozen">
          <div>
            <span>数据集</span>
            <b>{version.datasetName ? `${version.datasetName}${version.datasetVersion === null ? "" : ` v${version.datasetVersion}`}` : "读不到"}</b>
          </div>
          <div>
            <span>用例</span>
            <b>{version.caseCount ?? "—"}</b>
          </div>
          <div>
            <span>每个用例跑</span>
            <b>{version.trialsPerCase} 次</b>
          </div>
          {version.ragMode ? (
            <div>
              <span>知识库模式</span>
              <b>{KB_MODE[version.ragMode] ?? version.ragMode}</b>
            </div>
          ) : null}
          <div>
            <span>状态</span>
            <b>{version.status === "PUBLISHED" ? "已发布" : version.status === "DRAFT" ? "草稿" : version.status}</b>
          </div>
        </div>
      ) : null}

      <div className="bm-metrics">
        <h3>冻结的指标</h3>
        {groups.length === 0 ? (
          <p className="muted">这个版本没有冻结指标，指标在每次测评里选。所以同一评测方案下的两次测评，指标组也可能不同。</p>
        ) : (
          groups.map((group) => (
            <div key={group.kind} className="bm-metric-group">
              <span>{group.kind}</span>
              {group.items.map((item) => (
                <Tag key={item.title}>{item.title}</Tag>
              ))}
            </div>
          ))
        )}
      </div>

      <div className="bm-runs">
        <header>
          <h3>成绩单</h3>
          <Space>
            <span className="muted">勾两次测评去对比</span>
            <Button
              type="primary"
              size="small"
              disabled={ordered.length !== 2}
              onClick={() => onCompare(ordered[0].id, ordered[1].id)}
            >
              对比这两次
            </Button>
          </Space>
        </header>
        <Table
          size="small"
          rowKey="id"
          dataSource={bench.runs}
          pagination={bench.runs.length > 10 ? { pageSize: 10, showSizeChanger: false } : false}
          locale={{ emptyText: "还没有测评用过这个评测方案" }}
          rowSelection={{
            selectedRowKeys: chosen,
            hideSelectAll: true,
            onChange: (keys) => setChosen((keys as string[]).slice(-2)),
          }}
          columns={[
            {
              title: "测评",
              render: (_value, row) => (
                <a onClick={() => navigate(`/runs/${row.id}`)}>
                  <b>{row.pipelineCode || row.id.slice(0, 8)}</b> {row.name}
                </a>
              ),
            },
            { title: "版本", width: 60, render: (_value, row) => (row.benchmarkVersion === null ? "—" : `v${row.benchmarkVersion}`) },
            { title: "被测系统", render: (_value, row) => row.targetName || "—" },
            { title: "指标", width: 60, render: (_value, row) => row.metricCount },
            {
              title: "提示词评分",
              width: 110,
              render: (_value, row) =>
                row.averageScore === null ? <span className="muted">未评分</span> : (
                  <span>
                    <b>{row.averageScore.toFixed(2)}</b> <small className="muted">{row.scoredCount} 个</small>
                  </span>
                ),
            },
            { title: "时间", width: 100, render: (_value, row) => day(row.createdAt) },
          ]}
        />
      </div>

      {bench.versions.length > 1 ? (
        <div className="bm-history">
          <h3>版本历史</h3>
          {bench.versions.map((item, index) => {
            const previous = bench.versions[index + 1];
            const added = previous ? item.metrics.filter((name) => !previous.metrics.includes(name)) : [];
            const removed = previous ? previous.metrics.filter((name) => !item.metrics.includes(name)) : [];
            const datasetChanged = previous && previous.datasetVersion !== item.datasetVersion;
            return (
              <div key={item.id} className="bm-history-row">
                <b>v{item.version}</b>
                <span className="muted">{day(item.createdAt)}</span>
                <span>
                  {previous
                    ? [
                        datasetChanged ? `数据集 v${previous.datasetVersion ?? "?"} → v${item.datasetVersion ?? "?"}` : "",
                        added.length ? `加了 ${added.map((name) => describeMetric(name).title).join("、")}` : "",
                        removed.length ? `去掉 ${removed.map((name) => describeMetric(name).title).join("、")}` : "",
                        previous.trialsPerCase !== item.trialsPerCase ? `重复 ${previous.trialsPerCase} → ${item.trialsPerCase} 次` : "",
                      ]
                        .filter(Boolean)
                        .join("；") || "内容没变"
                    : "第一版"}
                </span>
                <span className="muted">跑过 {item.runCount} 次</span>
              </div>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}

type CreateValues = {
  name: string;
  benchmarkType: string;
  datasetVersionId: string;
  evaluatorNames: string[];
  trialsPerCase: number;
  ragMode?: string;
  targetVersionId?: string;
};

function CreateBenchmark({
  token,
  projectId,
  platform,
  onClose,
}: {
  token: string;
  projectId: string;
  platform: ReturnType<typeof projectPlatform>;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [form] = Form.useForm<CreateValues>();
  const [busy, setBusy] = useState(false);
  const [check, setCheck] = useState<JsonRecord | null>(null);
  const watchedType = Form.useWatch("benchmarkType", form);
  const type = platform ?? watchedType ?? "RAG";
  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const targetVersions = useQuery({
    queryKey: ["benchmark-target-versions", projectId, type],
    queryFn: async ({ signal }) => {
      const targets = await api.listTargets(token, projectId, signal);
      const groups = await Promise.all(
        targets
          .filter(
            (target) =>
              type === "MIXED" || projectPlatform(text(target.targetType)) === type,
          )
          .map(async (target) => {
            const versions = await api.listVersions(
              token,
              projectId,
              "targets",
              text(target.id),
              signal,
            );
            return versions.map((version) => ({
              value: text(version.id),
              label: `${text(target.name)} · v${text(version.version)} · ${text(version.status)}`,
            }));
          }),
      );
      return groups.flat();
    },
  });
  const datasetRows = (datasets.data?.data ?? []).filter((row) => {
    if (type === "MIXED") {
      return true;
    }
    const lane = datasetTaskLane({
      kind: text(row.kind),
      caseType: text(row.caseType),
      caseTypes: Array.isArray(row.caseTypes) ? row.caseTypes.map(text).filter(Boolean) : undefined,
    });
    return lane === type || (Boolean(platform) && lane === null);
  });
  const choices = useMemo(() => {
    const current = latestMetricVersions(
      (evaluators.data ?? []).map((row) => ({
        name: text(row.name),
        version: row.version,
        appliesTo: Array.isArray(row.appliesTo) ? row.appliesTo.map(text) : [],
      })),
    ).map((item) => item.latest);
    const rows = current.filter((row) => {
      const name = text(row.name);
      if (type === "AGENT" && !shownInAgentChoice(name)) return false;
      return (
        type === "MIXED" ||
        row.appliesTo.length === 0 ||
        row.appliesTo.includes(type) ||
        row.appliesTo.includes("ALL")
      );
    });
    return groupByKind(
      rows.map((row) => ({ name: text(row.name), ...describeMetric(text(row.name)) })),
      (item) => item.kind,
    );
  }, [evaluators.data, type]);

  const freeze = async (publish: boolean): Promise<string> => {
    const values = await form.validateFields();
    const kind = platform ?? values.benchmarkType;
    const benchmark = await api.createBenchmark(token, projectId, {
      name: publish ? values.name : `${values.name}-兼容性检查`,
      benchmarkType: kind,
    });
    const version = await api.createBenchmarkVersion(token, projectId, text(benchmark.id), {
      datasetVersionId: values.datasetVersionId,
      evaluatorNames: values.evaluatorNames,
      trialsPerCase: values.trialsPerCase,
      thresholdPolicy: {},
      ragMode: kind === "RAG" ? values.ragMode || null : null,
      publish,
    });
    return text(version.id);
  };

  return (
    <Modal
      open
      width={760}
      title="新建评测方案"
      onCancel={onClose}
      footer={
        <Space>
          <Button
            disabled={busy}
            onClick={async () => {
              const values = form.getFieldsValue();
              if (!values.targetVersionId) {
                toast("请先选择兼容性检查用的被测版本", "bad");
                return;
              }
              setBusy(true);
              try {
                const kind = platform ?? form.getFieldValue("benchmarkType");
                const versionId = await freeze(false);
                const result = await api.checkCompatibility(token, projectId, kind === "AGENT" ? "agent" : "rag", {
                  benchmarkVersionId: versionId,
                  targetVersionId: values.targetVersionId,
                  ragMode: kind === "RAG" ? values.ragMode || null : null,
                });
                setCheck(result);
              } catch (caught) {
                toast(errorPresentation(caught).detail, "bad");
              } finally {
                setBusy(false);
              }
            }}
          >
            先检查兼容性
          </Button>
          <Button
            type="primary"
            loading={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await freeze(true);
                toast("评测方案已发布并冻结");
                await queryClient.invalidateQueries({ queryKey: ["benchmark-overview", projectId] });
                onClose();
              } catch (caught) {
                if (caught && typeof caught === "object" && "errorFields" in caught) return;
                toast(errorPresentation(caught).detail, "bad");
              } finally {
                setBusy(false);
              }
            }}
          >
            发布并冻结
          </Button>
        </Space>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{ benchmarkType: platform ?? "RAG", trialsPerCase: 1, evaluatorNames: [] }}
      >
        <h3 className="bm-step">1 · 基本信息</h3>
        <Space size="large" align="start">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "填一个名称" }]}>
            <Input style={{ width: 280 }} />
          </Form.Item>
          <Form.Item name="benchmarkType" label="类型">
            <Select
              style={{ width: 160 }}
              disabled={Boolean(platform)}
              onChange={() => form.setFieldValue("evaluatorNames", [])}
              options={["RAG", "AGENT", "LLM", "MIXED"].map((value) => ({ value, label: TYPE_LABEL[value] }))}
            />
          </Form.Item>
        </Space>

        <h3 className="bm-step">2 · 冻结的数据集</h3>
        <DatasetVersionFields datasets={datasetRows} token={token} projectId={projectId} />

        <h3 className="bm-step">3 · 冻结的指标</h3>
        <Form.Item name="evaluatorNames" rules={[{ required: true, type: "array", min: 1, message: "至少选一项指标" }]}>
          <Checkbox.Group className="bm-pick">
            {choices.map((group) => (
              <div key={group.kind} className="bm-pick-group">
                <span>{group.kind}</span>
                <div>
                  {group.items.map((item) => (
                    <Checkbox key={item.name} value={item.name}>
                      {item.title}
                    </Checkbox>
                  ))}
                </div>
              </div>
            ))}
          </Checkbox.Group>
        </Form.Item>

        <h3 className="bm-step">4 · 运行条件</h3>
        <Space size="large" align="start">
          <Form.Item name="trialsPerCase" label="每个用例跑几次">
            <InputNumber min={1} max={20} />
          </Form.Item>
          {type === "RAG" ? (
            <Form.Item name="ragMode" label="知识库模式">
              <Select
                allowClear
                style={{ width: 160 }}
                options={Object.entries(KB_MODE).map(([value, label]) => ({ value, label }))}
              />
            </Form.Item>
          ) : null}
          <Form.Item name="targetVersionId" label="兼容性检查用的被测版本（可选）">
            <Select
              allowClear
              showSearch
              optionFilterProp="label"
              loading={targetVersions.isLoading}
              style={{ width: 300 }}
              placeholder="不检查兼容性"
              options={targetVersions.data ?? []}
            />
          </Form.Item>
        </Space>
        {check ? <CheckResult body={check} /> : null}
      </Form>
    </Modal>
  );
}

function CheckResult({ body }: { body: JsonRecord }) {
  const bad = Array.isArray(body.incompatibleMetrics) ? (body.incompatibleMetrics as JsonRecord[]) : [];
  const good = Array.isArray(body.availableMetrics) ? body.availableMetrics.length : 0;
  return (
    <div className={bad.length ? "bm-check bad" : "bm-check"}>
      <b>兼容性检查：{good} 项能算{bad.length ? `，${bad.length} 项算不了` : "，全部能算"}</b>
      {bad.map((item) => (
        <div key={text(item.name)}>
          {describeMetric(text(item.name)).title}：{Array.isArray(item.reasons) ? item.reasons.map(text).join("；") : ""}
        </div>
      ))}
      <small className="muted">检查会留下一个未发布的草稿版本。</small>
    </div>
  );
}

function DatasetVersionFields({
  datasets,
  token,
  projectId,
}: {
  datasets: { id?: unknown; name?: unknown }[];
  token: string;
  projectId: string;
}) {
  const [datasetId, setDatasetId] = useState("");
  const form = Form.useFormInstance();
  const versions = useQuery({
    queryKey: ["dataset-versions", projectId, datasetId],
    enabled: Boolean(datasetId),
    queryFn: ({ signal }) => api.listVersions(token, projectId, "datasets", datasetId, signal),
  });
  return (
    <Space size="large" align="start">
      <Form.Item label="数据集">
        <Select
          style={{ width: 280 }}
          value={datasetId || undefined}
          onChange={(value) => {
            setDatasetId(value);
            form.setFieldValue("datasetVersionId", undefined);
          }}
          options={datasets.map((item) => ({ value: text(item.id), label: text(item.name) }))}
        />
      </Form.Item>
      <Form.Item name="datasetVersionId" label="版本" rules={[{ required: true, message: "选一个数据集版本" }]}>
        <Select
          style={{ width: 200 }}
          options={(versions.data ?? []).map((item) => ({
            value: text(item.id),
            label: `v${text(item.version)} · ${text(item.status) === "PUBLISHED" ? "已发布" : text(item.status)}`,
          }))}
        />
      </Form.Item>
    </Space>
  );
}
