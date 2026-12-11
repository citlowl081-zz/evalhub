import {
  ApartmentOutlined,
  BarChartOutlined,
  DatabaseOutlined,
  FileSearchOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Button, Table, Tag } from "antd";
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState } from "../components/States";
import { asRecord, text } from "../lib/display";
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
  const runs = useQuery({
    queryKey: ["runs", projectId, 1, ""],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 8 }, signal),
  });
  const loading = datasets.isLoading || targets.isLoading || runs.isLoading;
  const error = datasets.error ?? targets.error ?? runs.error;
  const rows = runs.data?.data ?? [];
  const experimentCount = new Set(
    rows.map((row) => text(asRecord(row.spec)?.experimentName) || text(asRecord(asRecord(row.spec)?.experiment)?.name)),
  ).size;

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>项目评测总览</h1>
          <p>Evaluation Workspace</p>
        </div>
        <Button type="primary" onClick={() => navigate("/runs/new")}>
          + 创建评测
        </Button>
      </div>
      <QueryState isLoading={false} error={error}>
        <div className="overview-grid">
          <StatCard
            title="评测数据集"
            icon={<DatabaseOutlined />}
            value={datasets.isLoading ? null : datasets.data?.pagination.total}
            waiting={datasets.isLoading}
          />
          <StatCard
            title="被测系统"
            icon={<ApartmentOutlined />}
            value={targets.isLoading ? null : targets.data?.length}
            waiting={targets.isLoading}
          />
          <StatCard
            title="评测任务"
            icon={<ThunderboltOutlined />}
            value={runs.isLoading ? null : runs.data?.pagination.total}
            waiting={runs.isLoading}
          />
          <StatCard
            title="实验对比"
            icon={<BarChartOutlined />}
            value={runs.isLoading ? null : experimentCount}
            waiting={runs.isLoading}
            hint={runs.data?.pagination.hasMore ? "仅统计已加载任务" : "按已加载任务的实验名"}
          />
        </div>
        <section className="panel">
          <h2>评测能力</h2>
          <Capability
            icon="RAG"
            title="RAG Evaluation"
            detail="检索 · 生成 · 端到端"
            onClick={() => navigate("/reports")}
          />
          <Capability
            icon="Ag"
            title="Agent Evaluation"
            detail="工具 · 终态 · 稳定性"
            onClick={() => navigate("/traces")}
          />
          <Capability
            icon="Ex"
            title="Experiment Analysis"
            detail="对比 · 归因 · 重评分"
            onClick={() => navigate("/experiments")}
          />
        </section>
        <section className="panel">
          <h2>最近评测任务</h2>
          {loading ? <p className="muted">等待 API 数据</p> : null}
          {!loading && rows.length === 0 ? (
            <div className="empty-block">
              <div>
                <FileSearchOutlined />
                <div>等待接入真实评测任务</div>
              </div>
            </div>
          ) : null}
          {rows.length > 0 ? (
            <Table
              rowKey={(row) => text(row.id)}
              dataSource={rows}
              pagination={false}
              onRow={(row) => ({ onClick: () => navigate(`/runs/${text(row.id)}`) })}
              columns={[
                { title: "任务名称", render: (_value, row) => text(asRecord(row.spec)?.name) || "未命名任务" },
                {
                  title: "类型",
                  render: (_value, row) => (asRecord(row.spec)?.ragMode ? "RAG" : "Agent / 通用"),
                },
                { title: "状态", dataIndex: "status", render: (value) => <Tag>{text(value) || "未知"}</Tag> },
              ]}
            />
          ) : null}
        </section>
      </QueryState>
    </div>
  );
}

function StatCard({
  title,
  icon,
  value,
  waiting,
  hint,
}: {
  title: string;
  icon: ReactNode;
  value: number | null | undefined;
  waiting: boolean;
  hint?: string;
}) {
  return (
    <article className="stat-card">
      <header>
        {title}
        {icon}
      </header>
      <b>{waiting || value === null || value === undefined ? "—" : value}</b>
      <span>{waiting ? "等待 API 数据" : hint ?? "当前项目"}</span>
    </article>
  );
}

function Capability({
  icon,
  title,
  detail,
  onClick,
}: {
  icon: string;
  title: string;
  detail: string;
  onClick: () => void;
}) {
  return (
    <button className="capability" onClick={onClick}>
      <i>{icon}</i>
      <span>
        <strong>{title}</strong>
        <small>{detail}</small>
      </span>
      <em>›</em>
    </button>
  );
}
