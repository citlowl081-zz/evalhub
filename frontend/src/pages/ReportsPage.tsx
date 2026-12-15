import { RetrievalScore } from "../components/RetrievalScore";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Table, Tag } from "antd";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";

export function ReportsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [page,setPage]=useState(1);
  const electric=session?.category==="电气";
  const runs = useQuery<Awaited<ReturnType<typeof api.listRuns>>>({
    queryKey: ["report-list", projectId, page],
    refetchInterval: q => q.state.data?.data.some(row => ["PENDING","QUEUED","RUNNING"].includes(text(row.status))) ? 4000 : false,
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page, pageSize: 20 }, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测报告</h1>
          {electric && <p><Button type="link" onClick={()=>navigate("/targets")}>被测系统</Button><Button type="link" onClick={()=>navigate("/datasets")}>数据集</Button><Button type="primary" onClick={()=>navigate("/runs?create=1")}>创建检索测评</Button></p>}
          {electric?<p>按任务查看命中率、标准证据和原始检索记录。</p>:<p>打开任务后查看 RAG 指标、Agent 终态、样本证据和重新评分。不同指标不会合成一个总分。</p>}
        </div>
      </div>
      <QueryState isLoading={runs.isLoading} error={runs.error} empty={(runs.data?.data.length ?? 0) === 0}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={runs.data?.data ?? []}
          pagination={{current:page,pageSize:20,total:runs.data?.pagination.total,onChange:setPage,showSizeChanger:false,hideOnSinglePage:true}}
          columns={[
            ...(electric ? [{title:'检索记录',render:(_:unknown,row:Record<string,unknown>)=>asRecord(row.spec)?.ragMode==='RETRIEVAL_ONLY'?<Button type="link" onClick={()=>navigate('/traces?runId='+text(row.id))}>Trace 分析</Button>:'—'}] : []),
            ...(electric ? [{title:"创建时间",render:(_:unknown,row:Record<string,unknown>)=>row.createdAt ? new Date(text(row.createdAt)).toLocaleString("zh-CN") : "—"}] : []),
            ...(electric ? [{title:"Top 3 命中率",render:(_:unknown,row:Record<string,unknown>)=>asRecord(row.spec)?.ragMode==="RETRIEVAL_ONLY"?<RetrievalScore runId={text(row.id)} status={text(row.status)}/> : "—"}] : []),
            { title: "任务名称", render: (_value, row) => text(asRecord(row.spec)?.name) || "未命名任务" },
            { title: "类型", render: (_value, row) => (asRecord(row.spec)?.ragMode ? "RAG" : "Agent / 通用") },
            { title: "状态", dataIndex: "status", render: (value) => <Tag>{text(value)}</Tag> },
            {
              title: "报告",
              render: (_value, row) => (
                <Button type="link" onClick={() => navigate(`/runs/${text(row.id)}`)}>
                  查看
                </Button>
              ),
            },
          ]}
        />
      </QueryState>
    </div>
  );
}
