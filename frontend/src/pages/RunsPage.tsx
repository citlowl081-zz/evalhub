import { useQuery } from "@tanstack/react-query";
import { Select, Table, Tag } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";

const STATUSES = ["", "QUEUED", "RUNNING", "COMPLETED", "COMPLETED_WITH_ERRORS", "INCOMPLETE", "CANCELLED", "FAILED"];

export function RunsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const runs = useQuery({
    queryKey: ["runs", projectId, page, status],
    queryFn: ({ signal }) =>
      api.listRuns(token, projectId, { page, pageSize: 20, status: status || undefined }, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测任务</h1>
          <p>状态、进度和结果都来自后端。页面不能把已完成任务改成成功。</p>
        </div>
        <Select
          value={status}
          style={{ width: 220 }}
          onChange={(value) => {
            setStatus(value);
            setPage(1);
          }}
          options={STATUSES.map((value) => ({ value, label: value || "全部状态" }))}
        />
      </div>
      <QueryState isLoading={runs.isLoading} error={runs.error} empty={(runs.data?.data.length ?? 0) === 0}>
        <Table
          rowKey={(row) => text(row.id)}
          dataSource={runs.data?.data ?? []}
          onRow={(row) => ({ onClick: () => navigate(`/runs/${text(row.id)}`) })}
          pagination={{
            current: page,
            pageSize: 20,
            total: runs.data?.pagination.total,
            showSizeChanger: false,
            onChange: setPage,
          }}
          columns={[
            { title: "名称", render: (_value, row) => text(asRecord(row.spec)?.name) },
            { title: "状态", dataIndex: "status", render: (value) => <Tag>{text(value)}</Tag> },
            { title: "模式", render: (_value, row) => text(asRecord(row.spec)?.ragMode) || "未声明" },
            { title: "ID", dataIndex: "id" },
          ]}
        />
      </QueryState>
    </div>
  );
}
