import { lazy, Suspense } from "react";
import { useQuery } from "@tanstack/react-query";
import { PlayCircleOutlined } from "@ant-design/icons";
import { Button } from "antd";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";

import { categoryOf } from "../datasets/catalog";
import { EVALUATION_FLOWS, flowById, readTaskFlowId } from "../flows/evaluationFlows";
import { asRecord, errorPresentation, idempotencyKey, text } from "../lib/display";
import { useSession } from "../session";

const SAMPLE_PREVIEWS = [
  {
    title: "可比公司样本",
    kind: "Agent",
    lines: ["沪关可比A", "行业分类", "营收 / 利润", "独立性"],
  },
  {
    title: "附件解析样本",
    kind: "解析",
    lines: ["营收字段", "利润字段", "资产字段", "改动前后"],
  },
  {
    title: "问答样本",
    kind: "RAG",
    lines: ["问题", "检索片段", "回答", "证据"],
  },
];

const ReportsPage = lazy(() => import("./ReportsPage").then(m => ({default: m.ReportsPage})));
const CapabilityCharts = lazy(() => import("../components/CapabilityCharts").then(m => ({default: m.CapabilityCharts})));

export function OverviewPage() {
  const { session }=useSession();
  if(session?.category==='电气')return <ReportsPage/>;
  return <GeneralOverview/>;
}
function GeneralOverview() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [goldenPathBusy, setGoldenPathBusy] = useState(false);
  const [goldenPathError, setGoldenPathError] = useState<string | null>(null);
  const goldenPathLock = useRef(false);
  const activeProjectId = useRef(projectId);
  const mounted = useRef(true);
  const pendingGoldenPath = useRef<{
    benchmarkVersionId: string;
    targetVersionId: string;
    idempotencyKey: string;
  } | null>(null);
  activeProjectId.current = projectId;
  useEffect(() => {
    goldenPathLock.current = false;
    pendingGoldenPath.current = null;
    setGoldenPathBusy(false);
    setGoldenPathError(null);
  }, [projectId]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const runs = useQuery({
    queryKey: ["overview-runs", projectId],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 1 }, signal),
  });
  const flow = flowById(EVALUATION_FLOWS, readTaskFlowId());
  const showGoldenPath = runs.isSuccess && runs.data.pagination.total === 0;
  const live = (datasets.data?.data ?? []).slice(0, 3);
  const liveKey = live.map((row) => text(row.id)).join(",");
  const details = useQuery({
    queryKey: ["overview-dataset-preview", projectId, liveKey],
    enabled: datasets.isSuccess && live.length > 0,
    queryFn: ({ signal }) => loadPreviews(token, projectId, live, signal),
  });
  const previews: PreviewCard[] = datasets.isSuccess && live.length === 0
    ? SAMPLE_PREVIEWS.map((item) => ({ ...item, key: item.title, sample: true, snippet: "", count: "" }))
    : (details.data ??
      live.map((row) => ({
        key: text(row.id),
        title: text(row.name) || "未命名数据集",
        kind: categoryOf(text(row.kind)).label,
        lines: [],
        sample: false,
        snippet: "",
        count: "",
      })));

  return (
    <div className="page overview-page">
      <div className="page-heading">
        <div className="overview-title">
          <h1>项目总览</h1>
          <p>
            {session?.category || "未分类"} / {session?.projectName}
          </p>
        </div>
        <Button type="primary" size="large" onClick={() => navigate("/runs/new/rag")}>RAG 快速评测</Button>
        {showGoldenPath ? (
          <div className="golden-path-entry" aria-busy={goldenPathBusy}>
            <Button
              type="default"
              size="large"
              icon={<PlayCircleOutlined />}
              loading={goldenPathBusy}
              disabled={goldenPathBusy}
              onClick={async () => {
                if (goldenPathLock.current) {
                  return;
                }
                const requestProjectId = projectId;
                const currentProject = () =>
                  mounted.current && activeProjectId.current === requestProjectId;
                goldenPathLock.current = true;
                setGoldenPathBusy(true);
                setGoldenPathError(null);
                try {
                  let pending = pendingGoldenPath.current;
                  if (!pending) {
                    const bootstrap = await api.bootstrap(token, projectId, "agent_demo");
                    const benchmarkVersionId = text(bootstrap.benchmarkVersionId);
                    const targetVersionId = text(bootstrap.targetVersionId);
                    if (!benchmarkVersionId || !targetVersionId) {
                      throw new Error("确定性 Agent 示例缺少冻结版本标识");
                    }
                    if (!currentProject()) {
                      return;
                    }
                    pending = {
                      benchmarkVersionId,
                      targetVersionId,
                      idempotencyKey: idempotencyKey(),
                    };
                    pendingGoldenPath.current = pending;
                  }
                  if (!currentProject()) {
                    return;
                  }
                  const created = await api.createRun(
                    token,
                    projectId,
                    {
                      name: "确定性 Agent Golden Path",
                      benchmarkVersionId: pending.benchmarkVersionId,
                      targetVersionId: pending.targetVersionId,
                      maxConcurrency: 2,
                      timeoutSeconds: 30,
                      maxAttempts: 1,
                      evaluatorMaxAttempts: 1,
                      seed: 42,
                    },
                    pending.idempotencyKey,
                  );
                  if (!currentProject()) {
                    return;
                  }
                  pendingGoldenPath.current = null;
                  navigate(`/runs/${text(created.id)}?tab=agent`);
                } catch (caught) {
                  if (!currentProject()) {
                    return;
                  }
                  const presentation = errorPresentation(caught);
                  setGoldenPathError(
                    presentation.title === "请求失败"
                      ? presentation.detail
                      : `${presentation.title}：${presentation.detail}`,
                  );
                } finally {
                  if (currentProject()) {
                    goldenPathLock.current = false;
                    setGoldenPathBusy(false);
                  }
                }
              }}
            >
              运行确定性 Agent 示例
            </Button>
            <span className="golden-path-note">
              DEMO / DETERMINISTIC_TEST_DOUBLE · 非真实模型 · 非公司黄金集
            </span>
            {goldenPathError ? (
              <span className="golden-path-error" role="alert">
                {goldenPathError}
              </span>
            ) : null}
          </div>
        ) : null}
      </div>
      <div className="overview-board">
        <section className="panel overview-panel">
          <div className="panel-head">
            <h2>评估能力</h2>
            <span className="effect-badge">效果示意，不是本次评分</span>
            <Button type="link" onClick={() => navigate("/reports")}>
              报告
            </Button>
          </div>
          <Suspense fallback={<p role="status">图表加载中…</p>}><CapabilityCharts /></Suspense>
        </section>
        <div className="overview-lower">
          <section className="panel overview-panel">
            <div className="panel-head">
              <h2>数据集预览</h2>
              <Button type="link" onClick={() => navigate("/datasets")}>
                全部
              </Button>
            </div>
            {datasets.isLoading ? <p className="muted">正在读取</p> : null}
            {datasets.error ? <p className="trace-status bad">数据集没有读到</p> : null}
            <div
              className="preview-board"
              style={{ gridTemplateColumns: `repeat(${Math.max(previews.length, 1)}, minmax(0, 1fr))` }}
            >
              {previews.map((item) => (
                <article key={item.key} className="preview-sheet">
                  <header>
                    <strong>{item.title}</strong>
                    <span>{item.sample ? "预览示意" : [item.kind, item.count].filter(Boolean).join(" · ")}</span>
                  </header>
                  <div className="preview-page">
                    <p>{item.snippet || (item.sample ? item.lines[0] : "还没有可预览的条目")}</p>
                    {item.sample ? (
                      <div className="preview-tags">
                        {item.lines.slice(1).map((line) => (
                          <em key={line}>{line}</em>
                        ))}
                      </div>
                    ) : null}
                    <div className="preview-lines" aria-hidden="true">
                      <i />
                      <i />
                      <i />
                      <i />
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </section>
          <section className="panel overview-panel">
            <div className="panel-head">
              <h2>测评流程</h2>
              <Button type="link" onClick={() => navigate("/traces")}>
                完整轨迹
              </Button>
            </div>
            <p className="overview-kicker">{flow.name} · 流程示例，不是模型结果</p>
            <ol className="process-map">
              {flow.steps.map((step, index) => (
                <li key={step.id}>
                  <span>{index + 1}</span>
                  <div>
                    <strong>{step.name}</strong>
                    <small>{step.summary}</small>
                  </div>
                  {step.confirmBefore ? <em className="flow-gate">确认</em> : null}
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>
    </div>
  );
}

type PreviewCard = {
  key: string;
  title: string;
  kind: string;
  lines: string[];
  sample: boolean;
  snippet: string;
  count: string;
};

async function loadPreviews(
  token: string,
  projectId: string,
  rows: JsonRecord[],
  signal: AbortSignal,
): Promise<PreviewCard[]> {
  const cards: PreviewCard[] = [];
  for (const row of rows) {
    const id = text(row.id);
    let snippet = "";
    let count = "";
    try {
      const versions = await api.listVersions(token, projectId, "datasets", id, signal);
      const versionId = text(versions[0]?.id);
      if (versionId) {
        const page = await api.listCases(token, projectId, versionId, 1, signal);
        snippet = text(asRecord(page.data[0]?.targetInput)?.query);
        count = `${page.pagination.total} 条`;
      }
    } catch {
      snippet = "";
    }
    cards.push({
      key: id,
      title: text(row.name) || "未命名数据集",
      kind: categoryOf(text(row.kind)).label,
      lines: [],
      sample: false,
      snippet,
      count,
    });
  }
  return cards;
}
