import {reportIO} from '../traces/reportIO';
import { useQuery } from "@tanstack/react-query";
import { Button, Input, Table } from "antd";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { numberOrNull, text } from "../lib/display";
import { linkedSample } from '../traces/retrievalRecord';
import { Sources, reason, type Review } from '../components/KnowledgeReview';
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
          <p>{session?.category==='电气'?'选择样本查看问题、召回资料与执行耗时。':'选择记录查看执行步骤和观测详情。'}</p>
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
          className="lf-table" scroll={{x:860}}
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
            ...(session?.category==='电气' ? [{title:'样本',render:(_:unknown,row:Record<string,unknown>)=><Link onClick={e=>e.stopPropagation()} to={'/trace-records/'+encodeURIComponent(text(row.id))}>{text(row.caseKey)||'查看详情'}</Link>}] : []),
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

  const runId = session?.category === '电气' ? text(record.data?.runId) : '';
  const report = useQuery({
    queryKey: ['report', projectId, runId, 'rag'],
    enabled: session?.category === '电气' && !!runId && /^[a-f0-9-]{36}$/i.test(runId),
    queryFn: ({signal}) => api.report(token, projectId, runId, signal),
  });
  const sample = linkedSample((report.data?.knowledgeReview as Review | undefined)?.rows, traceId);
  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>轨迹详情</h1>
          <p>{runId?'依据执行记录关联本次评测，点击原始轨迹查看采集详情。':'选择时间轴上的步骤查看输入、输出和元数据。'}</p>
        </div>
        {session?.category==='电气' && runId && /^[a-f0-9-]{36}$/i.test(runId) ? <p><Link to={'/traces?runId='+runId}>返回本次 Trace 分析</Link> · <Link to={'/runs/'+runId+'?tab=rag'}>返回评测报告</Link></p> : <Button onClick={() => navigate("/trace-records")}>返回记录</Button>}
      </div>
      <QueryState isLoading={record.isLoading} error={record.error} empty={!record.data}>
        {report.error ? <p role="alert">评测报告暂时无法读取，可查看原始轨迹。</p> : null}
        {record.data && (sample ? <>
          <section className="retrieval-summary">
            <div className="retrieval-meta"><strong>{text(record.data.caseKey)} · {sample.status}</strong><span>{numberOrNull(record.data.latencyMs)===null?'耗时未采集':text(record.data.latencyMs)+' ms'}</span></div>
            <h2>{sample.question}</h2><p>{reason(sample)}</p>
            <div className="retrieval-panes"><div><h3>标准证据</h3>{sample.gold.length?<Sources items={sample.gold}/>:<p>无标准证据</p>}</div>
            <div><h3>实际召回 · Top 3</h3>{sample.items.length?<Sources items={sample.items}/>:<p>{sample.status==='未命中'?'检索成功，返回空列表':sample.status+' · 无可展示资料'}</p>}</div></div>
            <p className="muted">问题和资料来自关联的评测报告。未保留的原文无法回看。</p>
          </section>
          <details className="retrieval-raw"><summary>原始轨迹 · {text(record.data.name)} · {text(record.data.observationCount)} 个观测</summary><TraceRecordView record={record.data} linked={reportIO(sample)}/></details>
        </> : <TraceRecordView record={record.data}/> )}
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
