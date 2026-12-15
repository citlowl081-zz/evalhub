import { useQuery } from "@tanstack/react-query";
import { Button, Input, Table } from "antd";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { numberOrNull, text } from "../lib/display";
import { TraceRecordView } from "../traces/TraceRecordView";
import { OBSERVATION_LABEL, formatDuration, observationKind } from "../traces/observations";
import { useSession } from "../session";

export function TraceRecordsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const records = useQuery({
    queryKey: ["trace-records", projectId, page, query],
    queryFn: ({ signal }) => api.listTraceRecords(token, projectId, { page, pageSize: 20, q: query || undefined }, signal),
  });

  return (
    <div className="page">
      <div className="page-heading lf-heading">
        <div>
          <h1>Trace 记录</h1>
          <p>这里列出当前项目已经保存的执行轨迹。输入、输出、耗时和观测都来自后端，未采集的 Token 不会显示成 0。</p>
        </div>
        <Input.Search
          allowClear
          className="lf-search"
          placeholder="搜索名称、输入、样本或 ID"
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
      <QueryState
        isLoading={records.isLoading}
        error={records.error}
        empty={(records.data?.data.length ?? 0) === 0}
      >
        <Table
          className="lf-table"
          rowKey={(row) => text(row.id)}
          dataSource={records.data?.data ?? []}
          pagination={{
            current: page,
            pageSize: 20,
            total: records.data?.pagination.total,
            showSizeChanger: false,
            onChange: setPage,
          }}
          onRow={(row) => ({
            onClick: () => navigate(`/trace-records/${text(row.id)}`),
          })}
          columns={[
            {
              title: "时间",
              width: 180,
              render: (_value, row) => text(row.timestamp).replace("T", " ").replace("+00:00", "Z"),
            },
            { title: "名称", dataIndex: "name", ellipsis: true },
            {
              title: "输入",
              ellipsis: true,
              render: (_value, row) => text(row.inputPreview) || "未采集",
            },
            {
              title: "输出",
              ellipsis: true,
              render: (_value, row) => text(row.outputPreview) || "未采集",
            },
            {
              title: "观测",
              width: 180,
              render: (_value, row) => <ObservationCounts counts={row.observationCounts} total={row.observationCount} />,
            },
            {
              title: "延迟",
              width: 100,
              render: (_value, row) => formatDuration(numberOrNull(row.latencyMs)),
            },
            {
              title: "状态",
              width: 90,
              render: (_value, row) => (
                <span className={text(row.status) === "ERROR" ? "trace-status bad" : "trace-status"}>
                  {text(row.status) === "ERROR" ? "失败" : text(row.status) === "CANCELLED" ? "已取消" : row.status === "OK" ? "完成" : "未知"}
                </span>
              ),
            },
          ]}
        />
      </QueryState>
    </div>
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
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>轨迹详情</h1>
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

function ObservationCounts({ counts, total }: { counts: unknown; total: unknown }) {
  const entries = counts && typeof counts === "object" ? Object.entries(counts) : [];
  if (entries.length === 0) {
    return <span className="muted">{text(total) || "未采集"}</span>;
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
