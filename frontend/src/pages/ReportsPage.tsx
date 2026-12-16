import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Table, Tabs, Tag } from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { DeleteButton } from "../components/DeleteButton";
import { QueryState } from "../components/States";
import { errorPresentation, formatMetric, numberOrNull, text } from "../lib/display";
import { toast } from "../lib/toast";
import { useFitPageSize } from "../lib/pageSize";
import { platformLabel, projectPlatform } from "../projects/platform";
import { REPORT_LANES, type ReportLane } from "../reports/sections";
import { useSession } from "../session";

const STATUS_LABEL: Record<string, string> = {
  QUEUED: "排队中",
  RUNNING: "运行中",
  COMPLETED: "已完成",
  COMPLETED_WITH_ERRORS: "评测不完整",
  INCOMPLETE: "未完成",
  FAILED: "失败",
  CANCELLED: "已取消",
};

export function ReportsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const navigate = useNavigate();
  const [lane, setLane] = useState<ReportLane>(platform ?? "AGENT");
  const [page, setPage] = useState(1);
  const pageSize = useFitPageSize(440);
  const board = useQuery({
    queryKey: ["run-board", projectId, "reports", lane, page, pageSize],
    queryFn: ({ signal }) =>
      api.runBoard(token, projectId, { page, pageSize, lane, order: "desc" }, signal),
  });
  const total = board.data?.pagination.total;
  useEffect(() => {
    if (total == null) return;
    const last = Math.max(1, Math.ceil(total / pageSize));
    if (page > last) setPage(last);
  }, [page, pageSize, total]);
  const counts = board.data?.laneCounts ?? {};
  const openReport = (runId: string) => navigate(`/reports/${runId}?tab=overview`);
  async function removeReport(runId: string, label: string) {
    try {
      await api.deleteRun(token, projectId, runId);
      toast(`已删除 ${label}`);
      await queryClient.invalidateQueries({ queryKey: ["run-board", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["trace-records", projectId] });
    } catch (caught) {
      toast(errorPresentation(caught).detail, "bad");
    }
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测报告</h1>
          <p>
            {platform
              ? `这个项目的${platformLabel(platform)}报告。图只画已经算出的数值，缺失和不适用不会画成 0。不同指标不会合成一个总分。`
              : "按 Agent、RAG 和通用 LLM 分开。图只画已经算出的数值，缺失和不适用不会画成 0。不同指标不会合成一个总分。"}
          </p>
        </div>
      </div>
      <Tabs
        activeKey={lane}
        onChange={(key) => {
          setLane(key as ReportLane);
          setPage(1);
        }}
        renderTabBar={platform ? () => <span /> : undefined}
        items={(platform ? REPORT_LANES.filter((item) => item.key === platform) : REPORT_LANES).map((item) => ({
          key: item.key,
          label: `${item.label} ${counts[item.key] ?? 0}`,
          children: (
            <QueryState isLoading={board.isLoading} error={board.error} empty={(board.data?.data.length ?? 0) === 0}>
              <p className="muted">{item.detail}</p>
              <Table
                rowKey={(row) => text(row.id)}
                dataSource={board.data?.data ?? []}
                pagination={{
                  current: page,
                  pageSize,
                  total,
                  showSizeChanger: false,
                  showTotal: (count) => `共 ${count} 次`,
                  onChange: setPage,
                }}
                onRow={(row) => ({ onClick: () => openReport(text(row.id)) })}
                columns={[
                  {
                    title: "流水号",
                    width: 110,
                    render: (_value, row) => <span className="pipeline-code">{text(row.pipelineCode) || "—"}</span>,
                  },
                  { title: "任务名称", dataIndex: "name", render: (value) => text(value) || "未命名任务" },
                  { title: "被测系统", dataIndex: "targetName", render: (value) => text(value) || "—" },
                  {
                    title: "状态",
                    dataIndex: "status",
                    render: (value) => <Tag>{STATUS_LABEL[text(value)] ?? text(value)}</Tag>,
                  },
                  {
                    title: "提示词均分",
                    dataIndex: "averageScore",
                    render: (value) => (numberOrNull(value) === null ? "—" : formatMetric(value)),
                  },
                  {
                    title: "报告",
                    width: 120,
                    render: (_value, row) => (
                      <span className="row-actions" onClick={(event) => event.stopPropagation()}>
                        <Button type="link" size="small" onClick={() => openReport(text(row.id))}>
                          查看
                        </Button>
                        <DeleteButton
                          title={`删除 ${text(row.pipelineCode) || text(row.name) || "这份报告"}？`}
                          description="确认后会删掉这份报告，以及对应的测评和 Trace 记录，不能恢复。正在进行的测评请先取消。"
                          onConfirm={() => removeReport(text(row.id), text(row.pipelineCode) || "这份报告")}
                        />
                      </span>
                    ),
                  },
                ]}
              />
            </QueryState>
          ),
        }))}
      />
    </div>
  );
}
