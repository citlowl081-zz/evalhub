import { RetrievalScore } from "../components/RetrievalScore";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Input, Modal, Popconfirm, Segmented, Table, Tabs, Tag, Tooltip } from "antd";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { asRecord, errorPresentation, formatMetric, idempotencyKey, isActiveRun, numberOrNull, text } from "../lib/display";
import { useSession } from "../session";
import { RunCreateForm } from "./RunCreatePage";

const LANES = [
  { key: "", label: "全部" },
  { key: "AGENT", label: "Agent" },
  { key: "RAG", label: "RAG" },
  { key: "LLM", label: "通用 LLM" },
  { key: "OTHER", label: "未分类" },
];

const STATUS_LABEL: Record<string, { label: string; color: string }> = {
  QUEUED: { label: "排队中", color: "default" },
  RUNNING: { label: "运行中", color: "processing" },
  COMPLETED: { label: "已完成", color: "success" },
  COMPLETED_WITH_ERRORS: { label: "评测不完整", color: "warning" },
  INCOMPLETE: { label: "未完成", color: "warning" },
  FAILED: { label: "失败", color: "error" },
  CANCELLED: { label: "已取消", color: "default" },
};

const STAT_GROUPS = [
  { key: "", label: "全部", statuses: [] as string[] },
  { key: "ACTIVE", label: "进行中", statuses: ["QUEUED", "RUNNING"] },
  { key: "COMPLETED", label: "已完成", statuses: ["COMPLETED"] },
  { key: "PROBLEM", label: "需要关注", statuses: ["COMPLETED_WITH_ERRORS", "INCOMPLETE", "FAILED"] },
  { key: "CANCELLED", label: "已取消", statuses: ["CANCELLED"] },
];

export function RunsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [page, setPage] = useState(1);
  const [lane, setLane] = useState("");
  const [status, setStatus] = useState("");
  const [order, setOrder] = useState<"desc" | "asc">("desc");
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const electric = session?.category === "电气";
  const creating = params.get("create") === "1";
  const board = useQuery({
    queryKey: ["run-board", projectId, page, lane, status, order, query],
    queryFn: ({ signal }) =>
      api.runBoard(
        token,
        projectId,
        { page, pageSize: 20, lane: lane || undefined, status: status || undefined, order, q: query || undefined },
        signal,
      ),
    refetchInterval: (state) => ((state.state.data?.data ?? []).some((row) => isActiveRun(row.status)) ? 5000 : false),
  });
  const laneCounts = board.data?.laneCounts ?? {};
  const statusCounts = board.data?.statusCounts ?? {};
  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["run-board", projectId] });
    await queryClient.invalidateQueries({queryKey:["report-list",projectId]});
  }

  async function act(label: string, action: () => Promise<unknown>) {
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(label);
      await refresh();
    } catch (caught) {
      setError(errorPresentation(caught).detail);
    }
  }

  function rerun(row: JsonRecord) {
    const spec = asRecord(row.spec) ?? {};
    const experiment = asRecord(spec.experiment) ?? {};
    return act("已重新发起，结果会出现在列表最前面。", () =>
      api.createRun(
        token,
        projectId,
        {
          name: text(spec.name),
          benchmarkVersionId: text(spec.benchmarkVersionId),
          targetVersionId: text(spec.targetVersionId),
          evaluatorVersionIds: spec.evaluatorVersionIds,
          judgeConfigVersionIds: spec.judgeConfigVersionIds,
          ragMode: spec.ragMode ?? null,
          maxConcurrency: spec.maxConcurrency,
          timeoutSeconds: spec.timeoutSeconds,
          maxAttempts: spec.maxAttempts,
          evaluatorMaxAttempts: spec.evaluatorMaxAttempts,
          seed: spec.seed,
          workflowId: spec.workflowId ?? null,
          experimentName: text(experiment.name) || text(spec.name),
          experimentAllowedChanges: experiment.allowedChanges,
        },
        idempotencyKey(),
      ),
    );
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>测评流水线</h1>
          {electric ? <p>命中率按命中题数 / 有效题数计算。点击报告查看未命中问题和实际资料。</p> : <p>本项目的每次测评按类别分开，按创建时间排列。状态、进度和分数都来自后端，没打分的不会显示成 0。</p>}
        </div>
        <Button type="primary" onClick={() => setParams({ create: "1" })}>
          创建测评
        </Button>
      </div>
      <div className="run-stats">
        {STAT_GROUPS.map((group) => {
          const count =
            group.statuses.length === 0
              ? Object.values(statusCounts).reduce((sum, value) => sum + value, 0)
              : group.statuses.reduce((sum, key) => sum + (statusCounts[key] ?? 0), 0);
          const value = group.statuses.join(",");
          return (
            <button
              key={group.key}
              type="button"
              className={status === value ? "run-stat selected" : "run-stat"}
              onClick={() => {
                setStatus(value);
                setPage(1);
              }}
            >
              <span>{group.label}</span>
              <strong>{count}</strong>
            </button>
          );
        })}
      </div>
      {notice ? <Alert type="success" showIcon closable message={notice} style={{ marginBottom: 12 }} onClose={() => setNotice(null)} /> : null}
      {error ? <Alert type="error" showIcon closable message={error} style={{ marginBottom: 12 }} onClose={() => setError(null)} /> : null}
      <Tabs
        activeKey={lane}
        onChange={(key) => {
          setLane(key);
          setPage(1);
        }}
        items={LANES.filter((item) => item.key !== "OTHER" || (laneCounts.OTHER ?? 0) > 0).map((item) => ({
          key: item.key,
          label: `${item.label} ${item.key ? (laneCounts[item.key] ?? 0) : (laneCounts.ALL ?? 0)}`,
        }))}
        tabBarExtraContent={
          <div className="page-actions">
            <Input.Search
              allowClear
              style={{ width: 240 }}
              placeholder="搜索名称、数据集、被测系统"
              value={draft}
              onChange={(event) => {
                setDraft(event.target.value);
                if (!event.target.value) {
                  setQuery("");
                  setPage(1);
                }
              }}
              onSearch={(value) => {
                setQuery(value.trim());
                setPage(1);
              }}
            />
            <Segmented
              value={order}
              onChange={(value) => {
                setOrder(value as "desc" | "asc");
                setPage(1);
              }}
              options={[
                { value: "desc", label: "最新在前" },
                { value: "asc", label: "最早在前" },
              ]}
            />
          </div>
        }
      />
      <QueryState isLoading={board.isLoading} error={board.error} empty={false}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={board.data?.data ?? []}
          locale={{ emptyText: query || status || lane ? "没有符合条件的测评" : "还没有测评，点右上角「创建测评」开始" }}
          onRow={(row) => ({ onClick: () => navigate(`/runs/${text(row.id)}`) })}
          pagination={{
            current: page,
            pageSize: 20,
            total: board.data?.pagination.total,
            showSizeChanger: false,
            showTotal: (total) => `共 ${total} 次`,
            onChange: setPage,
          }}
          columns={[
            {
              title: "创建时间",
              width: 150,
              render: (_value, row) => <TimeCell value={text(row.createdAt)} />,
            },
            {
              title: "名称",
              render: (_value, row) => (
                <div className="run-name">
                  <strong>{text(row.name) || "未命名"}</strong>
                  <span>{text(row.id).slice(0, 8)}</span>
                </div>
              ),
            },
            {
              title: "类别",
              width: 90,
              render: (_value, row) => <Tag>{LANES.find((item) => item.key === (text(row.lane) || "OTHER"))?.label}</Tag>,
            },
            {
              title: "数据集",
              ellipsis: true,
              render: (_value, row) =>
                text(row.datasetName) ? `${text(row.datasetName)}${row.datasetVersion ? ` · v${text(row.datasetVersion)}` : ""}` : "未记录",
            },
            { title: "被测系统", ellipsis: true, render: (_value, row) => text(row.targetName) || "未记录" },
            {
              title: "状态",
              width: 110,
              render: (_value, row) => {
                const item = STATUS_LABEL[text(row.status)];
                return <Tag color={item?.color}>{item?.label ?? text(row.status)}</Tag>;
              },
            },
            {
              title: electric ? "Top 3 命中率" : "打分",
              width: 120,
              render: (_value, row) => electric && asRecord(row.spec)?.ragMode === "RETRIEVAL_ONLY" ? <RetrievalScore runId={text(row.id)} status={text(row.status)}/> : <ScoreCell row={row} />,
            },
            {
              title: <Tooltip title="从创建到结束，包含排队时间">用时</Tooltip>,
              width: 80,
              render: (_value, row) => formatDuration(numberOrNull(row.durationSeconds)),
            },
            {
              title: "操作",
              width: 200,
              render: (_value, row) => (
                <span className="table-actions" onClick={(event) => event.stopPropagation()}>
                  {isActiveRun(row.status) ? (
                    <Popconfirm title="取消这次测评？" description="还没跑完的用例不再执行。" onConfirm={() => act("已取消。", () => api.cancelRun(token, projectId, text(row.id)))}>
                      <Button size="small" danger>
                        取消
                      </Button>
                    </Popconfirm>
                  ) : (
                    <Popconfirm title="用同样的配置再跑一次？" description="会重新调用被测系统，生成一条新的测评。" onConfirm={() => rerun(row)}>
                      <Button size="small">再跑一次</Button>
                    </Popconfirm>
                  )}
                  {electric && asRecord(row.spec)?.ragMode === "RETRIEVAL_ONLY" ? <Button size="small" onClick={()=>navigate(`/runs/${text(row.id)}?tab=rag`)}>查看报告</Button> : !isActiveRun(row.status) ? (
                    <Button
                      size="small"
                      onClick={() =>
                        act("已提交重新打分，只读已有回答，旧分数保留。", () =>
                          api.judgeScoreRun(token, projectId, text(row.id), { standardId: null }, idempotencyKey()),
                        )
                      }
                    >
                      重新打分
                    </Button>
                  ) : null}
                </span>
              ),
            },
          ]}
        />
      </QueryState>
      <Modal title="创建测评" open={creating} width={720} footer={null} destroyOnClose onCancel={() => setParams({})}>
        <RunCreateForm
          initialDatasetId={params.get("datasetId") ?? ""}
          onCancel={() => setParams({})}
          onCreated={(runId) => navigate(`/runs/${runId}`)}
        />
      </Modal>
    </div>
  );
}

function TimeCell({ value }: { value: string }) {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) {
    return <span className="muted">未记录</span>;
  }
  const pad = (part: number) => String(part).padStart(2, "0");
  const day = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  return (
    <Tooltip title={date.toLocaleString()}>
      <div className="run-time">
        <strong>{`${pad(date.getHours())}:${pad(date.getMinutes())}`}</strong>
        <span>{day}</span>
      </div>
    </Tooltip>
  );
}

function ScoreCell({ row }: { row: JsonRecord }) {
  const average = numberOrNull(row.averageScore);
  const scored = numberOrNull(row.scoredCount) ?? 0;
  const total = numberOrNull(row.totalTrials) ?? 0;
  if (average !== null) {
    return (
      <span>
        <strong>{formatMetric(average)}</strong>
        <span className="muted">{` · ${scored}/${total}`}</span>
      </span>
    );
  }
  return <span className="muted">{row.judged ? (isActiveRun(row.status) ? "等待打分" : "没有分数") : "不打分"}</span>;
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "—";
  }
  if (seconds < 60) {
    return `${Math.round(seconds)} 秒`;
  }
  if (seconds < 3600) {
    return `${Math.round(seconds / 60)} 分`;
  }
  return `${(seconds / 3600).toFixed(1)} 时`;
}
