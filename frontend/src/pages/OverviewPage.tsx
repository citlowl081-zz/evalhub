import { useQuery } from "@tanstack/react-query";
import { Alert, Table, Tag } from "antd";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { MetricBars } from "../components/MetricBars";
import { QueryState } from "../components/States";
import { asRecord, isActiveRun, text } from "../lib/display";
import { useSession } from "../session";

export function OverviewPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const datasets = useQuery({
    queryKey: ["datasets", projectId],
    queryFn: ({ signal }) => api.listDatasets(token, projectId, 1, signal),
  });
  const targets = useQuery({
    queryKey: ["targets", projectId],
    queryFn: ({ signal }) => api.listTargets(token, projectId, signal),
  });
  const benchmarks = useQuery({
    queryKey: ["benchmarks", projectId],
    queryFn: ({ signal }) => api.listBenchmarks(token, projectId, signal),
  });
  const runs = useQuery({
    queryKey: ["runs", projectId, 1, ""],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 20 }, signal),
    refetchInterval: (query) =>
      query.state.data?.data.some((item) => isActiveRun(item.status)) ? 3000 : false,
  });
  const loading = datasets.isLoading || targets.isLoading || benchmarks.isLoading || runs.isLoading;
  const error = datasets.error ?? targets.error ?? benchmarks.error ?? runs.error;
  const rows = runs.data?.data ?? [];
  const statusCounts = new Map<string, number>();
  let ragRuns = 0;
  let otherRuns = 0;
  for (const row of rows) {
    const status = text(row.status) || "未知";
    statusCounts.set(status, (statusCounts.get(status) ?? 0) + 1);
    const spec = asRecord(row.spec);
    if (spec?.ragMode) {
      ragRuns += 1;
    } else {
      otherRuns += 1;
    }
  }

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>项目总览</h1>
          <p>计数来自当前项目接口。不同 Benchmark 的分数不会被汇总成一个全局能力分。</p>
        </div>
      </div>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message="真实模型验收仍以运行元数据为准"
        description="工作台不会根据模型名称猜测结果是否来自真实模型。确定性 Demo 会标记为测试替身；外部 Adapter 标记为尚未验收。"
      />
      <QueryState isLoading={loading} error={error}>
        <div className="stat-grid">
          <div className="stat"><b>{datasets.data?.pagination.total ?? "—"}</b><span>数据集</span></div>
          <div className="stat"><b>{targets.data?.length ?? "—"}</b><span>被测系统</span></div>
          <div className="stat"><b>{benchmarks.data?.length ?? "—"}</b><span>Benchmark</span></div>
          <div className="stat"><b>{runs.data?.pagination.total ?? "—"}</b><span>评测任务</span></div>
          <div className="stat"><b>{rows.filter((row) => isActiveRun(row.status)).length}</b><span>本页运行中</span></div>
        </div>
        <MetricBars
          items={[
            { name: "本页 RAG 模式任务", value: ragRuns },
            { name: "本页未声明 RAG 模式", value: otherRuns },
            ...[...statusCounts.entries()].map(([name, value]) => ({ name: `状态 ${name}`, value })),
          ]}
        />
        {runs.data?.pagination.hasMore ? <p>状态分布只覆盖已加载的第一页任务。</p> : null}
        <Table
          style={{ marginTop: 12 }}
          rowKey={(row) => text(row.id)}
          dataSource={rows}
          pagination={false}
          locale={{ emptyText: "还没有评测任务" }}
          onRow={(row) => ({ onClick: () => navigate(`/runs/${text(row.id)}`) })}
          columns={[
            { title: "名称", dataIndex: ["spec", "name"], render: (_value, row) => text(asRecord(row.spec)?.name) },
            { title: "状态", dataIndex: "status", render: (value) => <Tag>{text(value)}</Tag> },
            { title: "RAG 模式", render: (_value, row) => text(asRecord(row.spec)?.ragMode) || "未声明" },
            { title: "任务 ID", dataIndex: "id", render: (value) => text(value) },
          ]}
        />
      </QueryState>
    </div>
  );
}
