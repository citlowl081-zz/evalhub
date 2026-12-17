import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Input, Modal, Popconfirm, Segmented, Table, Tabs, Tag, Tooltip } from "antd";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { DeleteButton } from "../components/DeleteButton";
import { QueryState } from "../components/States";
import { asRecord, errorPresentation, formatMetric, idempotencyKey, isActiveRun, numberOrNull, text } from "../lib/display";
import { toast } from "../lib/toast";
import { useFitPageSize } from "../lib/pageSize";
import { platformCreateLabel, platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";
import type { EvalModule } from "../flows/runModules";
import { RunCreateForm } from "./RunCreatePage";

const LANES = [
  { key: "", label: "全部" },
  { key: "AGENT", label: "Agent" },
  { key: "RAG", label: "知识库" },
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

export const RUN_TABLE_COLUMNS = {
  code: 82,
  time: 102,
  summary: 240,
  category: 66,
  dataset: 160,
  progress: 170,
  status: 88,
  score: 94,
  duration: 60,
  actions: 232,
} as const;

export function runTableScrollX(hasCategory: boolean): number {
  return (
    RUN_TABLE_COLUMNS.code +
    RUN_TABLE_COLUMNS.time +
    RUN_TABLE_COLUMNS.summary +
    RUN_TABLE_COLUMNS.dataset +
    RUN_TABLE_COLUMNS.progress +
    RUN_TABLE_COLUMNS.status +
    RUN_TABLE_COLUMNS.score +
    RUN_TABLE_COLUMNS.duration +
    RUN_TABLE_COLUMNS.actions +
    (hasCategory ? RUN_TABLE_COLUMNS.category : 0)
  );
}

export function RunsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const [page, setPage] = useState(1);
  const [lane, setLane] = useState(platform ?? "");
  const [status, setStatus] = useState("");
  const [order, setOrder] = useState<"desc" | "asc">("desc");
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const creating = params.get("create") === "1";
  const pageSize = useFitPageSize(460, 77);
  const board = useQuery({
    queryKey: ["run-board", projectId, page, pageSize, lane, status, order, query],
    queryFn: ({ signal }) =>
      api.runBoard(
        token,
        projectId,
        { page, pageSize, lane: lane || undefined, status: status || undefined, order, q: query || undefined },
        signal,
      ),
    refetchInterval: (state) => ((state.state.data?.data ?? []).some((row) => isActiveRun(row.status)) ? 5000 : false),
  });
  const laneCounts = board.data?.laneCounts ?? {};
  const statusCounts = board.data?.statusCounts ?? {};
  const total = board.data?.pagination.total;
  useEffect(() => {
    if (total == null) return;
    const last = Math.max(1, Math.ceil(total / pageSize));
    if (page > last) setPage(last);
  }, [page, pageSize, total]);
  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["run-board", projectId] });
    await queryClient.invalidateQueries({ queryKey: ["trace-records", projectId] });
  }

  async function act(label: string, action: () => Promise<unknown>) {
    try {
      await action();
      toast(label);
      await refresh();
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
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

  const runToolbar = (
    <>
      <Input.Search
        allowClear
        className="run-search"
        placeholder="搜索流水号、名称、数据集"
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
    </>
  );

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>测评流水线</h1>
          <p>
            {platform
              ? `这个项目只做${platformLabel(platform)}测评。状态、进度和分数都来自后端，没打分的不会显示成 0。`
              : "本项目的每次测评按类别分开，按创建时间排列。状态、进度和分数都来自后端，没打分的不会显示成 0。"}
          </p>
        </div>
        <Button type="primary" onClick={() => setParams({ create: "1", ...(platform ? { module: platform } : {}) })}>
          {platformCreateLabel(platform)}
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
      {platform ? null : (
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
        />
      )}
      <div className="page-actions run-toolbar">{runToolbar}</div>
      <QueryState isLoading={board.isLoading} error={board.error} empty={false}>
        <Table
          rowKey={(row) => text(row.id)}
          size="small"
          tableLayout="fixed"
          scroll={{ x: runTableScrollX(!platform) }}
          dataSource={board.data?.data ?? []}
          locale={{ emptyText: query || status || lane ? "没有符合条件的测评" : `还没有测评，点右上角「${platformCreateLabel(platform)}」开始` }}
          onRow={(row) => ({ onClick: () => navigate(`/runs/${text(row.id)}`) })}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: false,
            showTotal: (count) => `共 ${count} 次`,
            onChange: setPage,
          }}
          columns={[
            {
              title: "流水号",
              width: RUN_TABLE_COLUMNS.code,
              render: (_value, row) => <span className="pipeline-code">{text(row.pipelineCode) || "—"}</span>,
            },
            {
              title: "创建时间",
              width: RUN_TABLE_COLUMNS.time,
              render: (_value, row) => <TimeCell value={text(row.createdAt)} />,
            },
            {
              title: "测评",
              width: RUN_TABLE_COLUMNS.summary,
              render: (_value, row) => {
                const title =
                  text(row.canonicalName) || text(row.displayName) || text(row.name) || "未命名";
                const target =
                  text(row.targetDisplayName) || text(row.targetName) || "未记录";
                return (
                  <div className="run-table-summary">
                    <Tooltip title={title}>
                      <strong className="run-table-ellipsis">{title}</strong>
                    </Tooltip>
                    <Tooltip title={`被测系统：${target}`}>
                      <span className="muted run-table-ellipsis">{`被测系统：${target}`}</span>
                    </Tooltip>
                  </div>
                );
              },
            },
            ...(platform
              ? []
              : [
                  {
                    title: "类别",
                    width: RUN_TABLE_COLUMNS.category,
                    render: (_value: unknown, row: JsonRecord) => (
                      <Tag>{LANES.find((item) => item.key === (text(row.lane) || "OTHER"))?.label}</Tag>
                    ),
                  },
                ]),
            {
              title: "数据集",
              width: RUN_TABLE_COLUMNS.dataset,
              render: (_value, row) => {
                const value = text(row.datasetName)
                  ? `${text(row.datasetName)}${row.datasetVersion ? ` · v${text(row.datasetVersion)}` : ""}`
                  : "未记录";
                return (
                  <Tooltip title={value}>
                    <span className="run-table-ellipsis">{value}</span>
                  </Tooltip>
                );
              },
            },
            {
              title: "进度",
              width: RUN_TABLE_COLUMNS.progress,
              render: (_value, row) => <ProgressCell row={row} />,
            },
            {
              title: "状态",
              width: RUN_TABLE_COLUMNS.status,
              render: (_value, row) => {
                const item = STATUS_LABEL[text(row.status)];
                return <Tag color={item?.color}>{item?.label ?? text(row.status)}</Tag>;
              },
            },
            {
              title: "打分",
              width: RUN_TABLE_COLUMNS.score,
              render: (_value, row) => <ScoreCell row={row} />,
            },
            {
              title: <Tooltip title="从创建到结束，包含排队时间">用时</Tooltip>,
              width: RUN_TABLE_COLUMNS.duration,
              render: (_value, row) => formatDuration(numberOrNull(row.durationSeconds)),
            },
            {
              title: "操作",
              width: RUN_TABLE_COLUMNS.actions,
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
                  <DeleteButton
                    title={`删除 ${text(row.pipelineCode) || text(row.name) || "这次测评"}？`}
                    description="确认后会删掉这次测评的报告和 Trace 记录，不能恢复。正在进行的测评请先取消。"
                    onConfirm={() => act(`已删除 ${text(row.pipelineCode) || "这次测评"}`, () => api.deleteRun(token, projectId, text(row.id)))}
                  />
                  {!isActiveRun(row.status) ? (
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
      <Modal title={platformCreateLabel(platform)} open={creating} width={720} footer={null} destroyOnClose onCancel={() => setParams({})}>
        <RunCreateForm
          initialDatasetId={params.get("datasetId") ?? ""}
          initialModule={platform ?? moduleFromQuery(params.get("module"))}
          onCancel={() => setParams({})}
          onCreated={(runId) => navigate(`/runs/${runId}`)}
        />
      </Modal>
    </div>
  );
}

function moduleFromQuery(value: string | null): EvalModule {
  return value === "RAG" || value === "LLM" ? value : "AGENT";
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

function ProgressCell({ row }: { row: JsonRecord }) {
  const count = (value: unknown) => {
    const numeric = numberOrNull(value);
    return numeric === null ? "—" : String(numeric);
  };
  return (
    <div className="run-progress">
      <span>{`Trial ${count(row.totalTrials)} · 完成 ${count(row.completedTrials)} · 失败 ${count(row.failedTrials)}`}</span>
      <span className="muted">{`运行中 ${count(row.runningTrials)} · 等待 ${count(row.pendingTrials)} · 不完整 ${count(row.incompleteTrials)} · 已取消 ${count(row.cancelledTrials)}`}</span>
    </div>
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
