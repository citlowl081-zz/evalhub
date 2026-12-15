import { useQuery } from "@tanstack/react-query";
import { Alert, Select, Table } from "antd";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";
import type { Review } from "./KnowledgeReview";
export function ElectricTrace({ fixedId }: { fixedId?: string }) {
  const { session } = useSession();
  const project = session?.projectId ?? "",
    token = session?.token ?? "";
  const [params, setParams] = useSearchParams();
  const runs = useQuery({
    enabled: !fixedId,
    queryKey: ["trace-runs", project],
    queryFn: ({ signal }) =>
      api.listRuns(token, project, { page: 1, pageSize: 100 }, signal),
  });
  const list =
    runs.data?.data.filter(
      (r) =>
        asRecord(r.spec)?.ragMode === "RETRIEVAL_ONLY" &&
        ["COMPLETED", "COMPLETED_WITH_ERRORS"].includes(text(r.status)),
    ) ?? [];
  const id = fixedId || params.get("runId") || text(list[0]?.id);
  const report = useQuery({
    queryKey: ["report", project, id, "rag"],
    enabled: !!id,
    queryFn: ({ signal }) => api.report(token, project, id, signal),
  });
  const review = report.data?.knowledgeReview as Review | undefined;
  return (
    <div className="page">
      <h1>检索 Trace 分析</h1>
      <p>选择测评后，逐题查看原始检索顺序和采集记录。</p>
      {!fixedId && (
        <Select
          style={{ width: "100%" }}
          aria-label="选择检索任务"
          placeholder="选择检索任务"
          loading={runs.isLoading}
          value={id || undefined}
          options={list.map((r) => ({
            value: text(r.id),
            label:
              text(asRecord(r.spec)?.name) +
              " · " +
              new Date(text(r.createdAt)).toLocaleString("zh-CN"),
          }))}
          onChange={(runId) => setParams({ runId })}
        />
      )}
      {id && (
        <p>
          <Link to={"/runs/" + id + "?tab=rag"}>返回本次评测报告</Link>
        </p>
      )}
      {runs.error || report.error ? (
        <Alert type="error" message="读取失败，请核对当前项目与任务" />
      ) : !review && !runs.isLoading && !report.isLoading ? (
        <Alert message="暂无可分析的检索记录" />
      ) : null}
      <Table
        loading={report.isLoading}
        rowKey="key"
        dataSource={review?.rows.map((r, key) => ({ ...r, key })) ?? []}
        columns={[
          { title: "问题", dataIndex: "question" },
          {
            title: "检索结果",
            render: (_, r) =>
              r.items.map((i) => (
                <div key={i.rank}>
                  {i.rank}. {i.documentName || i.documentId}
                  {i.hit ? " · 命中" : ""}
                </div>
              )),
          },
          {
            title: "状态",
            dataIndex: "status",
            filters: [
              { text: "未命中", value: "未命中" },
              { text: "命中", value: "命中" },
            ],
            onFilter: (value, row) => row.status === value,
          },
          {
            title: "原始记录",
            render: (_, r) =>
              r.traceId ? (
                <Link
                  to={
                    "/trace-records/" +
                    encodeURIComponent(r.traceId) +
                    "?runId=" +
                    encodeURIComponent(id)
                  }
                >
                  查看 Trace
                </Link>
              ) : (
                "未采集"
              ),
          },
        ]}
      />
    </div>
  );
}
