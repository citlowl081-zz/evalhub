import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Input, Segmented, Switch, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { DeleteButton } from "../components/DeleteButton";
import { QueryState } from "../components/States";
import { errorPresentation, numberOrNull, text } from "../lib/display";
import { toast } from "../lib/toast";
import { useFitPageSize } from "../lib/pageSize";
import { TracePage } from "./TracePage";
import { TraceRecordView } from "../traces/TraceRecordView";
import { OBSERVATION_LABEL, formatDuration, observationKind } from "../traces/observations";
import { projectPlatform } from "../projects/platform";
import { useSession } from "../session";

export function TraceRecordsPage() {
  return (
    <TraceSection page="records">
      <TraceRecordList />
    </TraceSection>
  );
}

export function TraceAnalysisPage() {
  return (
    <TraceSection page="analysis">
      <TracePage />
    </TraceSection>
  );
}

function TraceSection({ page, children }: { page: "records" | "analysis"; children: ReactNode }) {
  const navigate = useNavigate();
  const { session } = useSession();
  const rag = projectPlatform(session?.category) === "RAG";
  return (
    <div className="page trace-section">
      {rag ? null : (
        <Segmented
          className="trace-section-switch"
          value={page}
          options={[
            { value: "records", label: "记录" },
            { value: "analysis", label: "分析" },
          ]}
          onChange={(value) => navigate(value === "analysis" ? "/trace-records/analysis" : "/trace-records")}
        />
      )}
      {children}
    </div>
  );
}

function TraceRecordList() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [grouped, setGrouped] = useState(true);
  const [hideLegacy, setHideLegacy] = useState(true);
  const pageSize = useFitPageSize(400);
  const records = useQuery({
    queryKey: ["trace-records", projectId, page, pageSize, query, grouped, hideLegacy],
    queryFn: ({ signal }) =>
      api.listTraceRecords(
        token,
        projectId,
        {
          page,
          pageSize,
          q: query || undefined,
          groupBy: grouped ? "run" : undefined,
          hideLegacy: hideLegacy || undefined,
        },
        signal,
      ),
  });
  const total = records.data?.pagination.total;
  useEffect(() => {
    if (total == null) return;
    const last = Math.max(1, Math.ceil(total / pageSize));
    if (page > last) setPage(last);
  }, [page, pageSize, total]);
  async function removeRun(runId: string, label: string) {
    try {
      await api.deleteRun(token, projectId, runId);
      toast(`已删除 ${label}`);
      await queryClient.invalidateQueries({ queryKey: ["trace-records", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["run-board", projectId] });
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    }
  }
  const openTrace = (row: JsonRecord) => navigate(`/trace-records/${text(row.id)}`);
  const openGroup = (row: JsonRecord) => {
    const traces = Array.isArray(row.traces) ? (row.traces as JsonRecord[]) : [];
    const id = text(row.defaultTraceId) || text(traces[0]?.id);
    if (id) navigate(`/trace-records/${id}`);
  };
  const pagination = {
    current: page,
    pageSize,
    total,
    showSizeChanger: false,
    showTotal: (count: number) => `共 ${count} 条`,
    onChange: setPage,
  };

  return (
    <>
      <div className="page-heading lf-heading">
        <div>
          <h1>Trace 记录</h1>
          <p>这里列出当前项目已经保存的执行轨迹。输入、输出、耗时和观测都来自后端，未采集的 Token 不会显示成 0。</p>
        </div>
        <Input.Search
          allowClear
          className="lf-search"
          placeholder="搜索流水号、名称、输入或 ID"
          value={draft}
          onChange={(event) => {
            const next = event.target.value;
            setDraft(next);
            if (!next) {
              setQuery("");
              setPage(1);
            }
          }}
          onSearch={(value) => {
            setQuery(value.trim());
            setPage(1);
          }}
        />
      </div>
      <div className="trace-list-toolbar">
        <Segmented
          value={grouped ? "run" : "flat"}
          options={[
            { value: "run", label: "按评测运行分组" },
            { value: "flat", label: "全部轨迹" },
          ]}
          onChange={(value) => {
            setGrouped(value === "run");
            setPage(1);
          }}
        />
        <label className="trace-legacy-toggle">
          <Switch
            size="small"
            checked={hideLegacy}
            onChange={(checked) => {
              setHideLegacy(checked);
              setPage(1);
            }}
          />
          隐藏旧版轨迹
        </label>
        {grouped ? <span className="muted">查看打开该运行的第一条轨迹。旧版指没有分类的早期轨迹</span> : null}
      </div>
      <QueryState
        isLoading={records.isLoading}
        error={records.error}
        empty={(records.data?.data.length ?? 0) === 0}
      >
        {grouped ? (
          <Table
            className="lf-table trace-run-table"
            rowKey={(row) => text(row.runId)}
            dataSource={records.data?.data ?? []}
            pagination={pagination}
            onRow={(row) => ({ onClick: () => openGroup(row) })}
            columns={runColumns(openGroup, removeRun)}
          />
        ) : (
          <Table
            className="lf-table"
            rowKey={(row) => text(row.id)}
            dataSource={records.data?.data ?? []}
            pagination={pagination}
            onRow={(row) => ({ onClick: () => openTrace(row) })}
            columns={traceColumns(openTrace, removeRun)}
          />
        )}
      </QueryState>
    </>
  );
}

export function TraceRecordPage() {
  const { traceId = "" } = useParams();
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const record = useQuery({
    queryKey: ["trace-record", projectId, traceId],
    enabled: Boolean(traceId),
    queryFn: ({ signal }) => api.getTraceRecord(token, projectId, traceId, signal),
  });

  return (
    <div className="page trace-fit">
      <div className="page-heading">
        <div>
          <h1>{text(record.data?.pipelineCode) ? `${text(record.data?.pipelineCode)} · 轨迹详情` : "轨迹详情"}</h1>
          <p>左侧是观测时间轴，右侧是选中步骤的输入、输出和元数据。</p>
        </div>
        <Button onClick={() => navigate("/trace-records")}>返回记录</Button>
      </div>
      <QueryState isLoading={record.isLoading} error={record.error} empty={!record.data}>
        {record.data ? <TraceRecordView record={record.data} /> : null}
      </QueryState>
    </div>
  );
}

const RUN_STATUS: Record<string, { label: string; tone: string }> = {
  QUEUED: { label: "排队中", tone: "" },
  RUNNING: { label: "运行中", tone: "" },
  COMPLETED: { label: "已完成", tone: "" },
  COMPLETED_WITH_ERRORS: { label: "评测不完整", tone: "warn" },
  INCOMPLETE: { label: "未完成", tone: "warn" },
  FAILED: { label: "失败", tone: "bad" },
  CANCELLED: { label: "已取消", tone: "" },
};

function timestamp(row: JsonRecord) {
  return text(row.timestamp).replace("T", " ").replace("+00:00", "Z");
}

function viewColumn(
  onOpen: (row: JsonRecord) => void,
  onDelete: (runId: string, label: string) => Promise<void>,
): ColumnsType<JsonRecord>[number] {
  return {
    title: "操作",
    width: 120,
    render: (_value, row) => {
      const runId = text(row.runId);
      const label = text(row.pipelineCode) || text(row.runName) || text(row.name) || "这条记录";
      return (
        <span className="row-actions" onClick={(event) => event.stopPropagation()}>
          <Button type="link" size="small" onClick={() => onOpen(row)}>
            查看
          </Button>
          {runId ? (
            <DeleteButton
              title={`删除 ${label}？`}
              description="确认后会删掉这次测评的报告和全部 Trace，不能恢复。正在进行的测评请先取消。"
              onConfirm={() => onDelete(runId, label)}
            />
          ) : null}
        </span>
      );
    },
  };
}

const codeColumn: ColumnsType<JsonRecord>[number] = {
  title: "流水号",
  width: 110,
  render: (_value, row) => <span className="pipeline-code">{text(row.pipelineCode) || "—"}</span>,
};

function traceColumns(
  onOpen: (row: JsonRecord) => void,
  onDelete: (runId: string, label: string) => Promise<void>,
): ColumnsType<JsonRecord> {
  return [
  codeColumn,
  { title: "时间", width: 180, render: (_value, row) => timestamp(row) },
  { title: "名称", dataIndex: "name", ellipsis: true },
  { title: "输入", ellipsis: true, render: (_value, row) => text(row.inputPreview) || "未采集" },
  { title: "输出", ellipsis: true, render: (_value, row) => text(row.outputPreview) || "未采集" },
  {
    title: "观测",
    width: 260,
    render: (_value, row) => <ObservationCounts counts={row.observationCounts} total={row.observationCount} />,
  },
  { title: "延迟", width: 100, render: (_value, row) => formatDuration(numberOrNull(row.latencyMs)) },
  {
    title: "状态",
    width: 90,
    render: (_value, row) => (
      <span className={text(row.status) === "ERROR" ? "trace-status bad" : "trace-status"}>
        {text(row.status) === "ERROR" ? "失败" : text(row.status) === "CANCELLED" ? "已取消" : "完成"}
      </span>
    ),
  },
  viewColumn(onOpen, onDelete),
  ];
}

function runColumns(
  onOpen: (row: JsonRecord) => void,
  onDelete: (runId: string, label: string) => Promise<void>,
): ColumnsType<JsonRecord> {
  return [
  codeColumn,
  { title: "最近时间", width: 180, render: (_value, row) => timestamp(row) },
  {
    title: "评测运行",
    ellipsis: true,
    render: (_value, row) => (
      <span className="trace-run-name">
        <strong>{text(row.runName) || "未命名运行"}</strong>
        <code>{text(row.runId).slice(0, 8)}</code>
        {row.legacy ? <span className="level-tag">旧版</span> : null}
      </span>
    ),
  },
  {
    title: "会话",
    width: 110,
    render: (_value, row) => (
      <span>
        {text(row.traceCount)} 条
        {numberOrNull(row.failedCount) ? <span className="trace-status bad"> 失败 {text(row.failedCount)}</span> : null}
      </span>
    ),
  },
  { title: "观测合计", width: 280, render: (_value, row) => <ObservationCounts counts={row.observationCounts} total="" /> },
  { title: "平均延迟", width: 100, render: (_value, row) => formatDuration(numberOrNull(row.avgLatencyMs)) },
  {
    title: "运行状态",
    width: 110,
    render: (_value, row) => {
      const status = RUN_STATUS[text(row.runStatus)];
      return status ? <span className={`trace-status ${status.tone}`}>{status.label}</span> : <span className="muted">未知</span>;
    },
  },
  viewColumn(onOpen, onDelete),
  ];
}

function ObservationCounts({ counts, total }: { counts: unknown; total: unknown }) {
  const entries = counts && typeof counts === "object" ? Object.entries(counts) : [];
  if (entries.length === 0) {
    return <span className="muted">{text(total) || "0"}</span>;
  }
  return (
    <span className="lf-count-pills">
      {entries.map(([type, count]) => (
        <span key={type}>
          <i className={`dot ${observationKind(type)}`} />
          {OBSERVATION_LABEL[type] || type} {text(count)}
        </span>
      ))}
    </span>
  );
}
