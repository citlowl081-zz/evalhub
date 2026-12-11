import { useQuery } from "@tanstack/react-query";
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
  const runs = useQuery({
    queryKey: ["runs", projectId, 1, ""],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 20 }, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测报告</h1>
          <p>打开任务后查看 RAG 指标、Agent 终态、样本证据和重新评分。不同指标不会合成一个总分。</p>
        </div>
      </div>
      <QueryState isLoading={runs.isLoading} error={runs.error} empty={(runs.data?.data.length ?? 0) === 0}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={runs.data?.data ?? []}
          pagination={false}
          columns={[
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
