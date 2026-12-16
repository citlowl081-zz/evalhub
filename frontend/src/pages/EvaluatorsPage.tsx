import { useQuery } from "@tanstack/react-query";
import { Table, Tag } from "antd";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { describeMetric, groupMetrics, metricNeeds, metricSource } from "../evaluators/catalog";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";

type MetricRow = {
  id: string;
  name: string;
  appliesTo: string[];
  config: Record<string, unknown> | null;
};

function appliesTo(row: JsonRecord): string[] {
  return Array.isArray(row.appliesTo) ? row.appliesTo.map(text) : [];
}

export function EvaluatorsPage() {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const groups = groupMetrics(
    (evaluators.data ?? []).map((row): MetricRow => ({
      id: text(row.id),
      name: text(row.name),
      appliesTo: appliesTo(row),
      config: asRecord(row.config),
    })),
  );

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测指标</h1>
          <p>按 RAG、Agent 和通用分开。每条都有中文名称和说明。列表来自当前项目已注册的指标。</p>
        </div>
      </div>
      <QueryState
        isLoading={evaluators.isLoading}
        error={evaluators.error}
        empty={(evaluators.data?.length ?? 0) === 0}
      >
        <div className="model-tables">
          {groups.map((group) => (
            <section key={group.id} className="manage-block">
              <div className="panel-head">
                <div>
                  <h2>{group.label}</h2>
                  <p className="muted">{group.detail}</p>
                </div>
              </div>
              <Table
                size="small"
                pagination={false}
                scroll={{ x: 760 }}
                rowKey={(row) => row.id || row.name}
                dataSource={group.rows}
                columns={[
                  {
                    title: "名称",
                    width: 220,
                    render: (_value: unknown, row: MetricRow) => {
                      const copy = describeMetric(row.name);
                      return (
                        <div>
                          <div>{copy.title}</div>
                          <div className="muted">{row.name}</div>
                        </div>
                      );
                    },
                  },
                  {
                    title: "分类",
                    width: 90,
                    render: (_value: unknown, row: MetricRow) => describeMetric(row.name).kind,
                  },
                  {
                    title: "说明",
                    render: (_value: unknown, row: MetricRow) => describeMetric(row.name).summary,
                  },
                  {
                    title: "来源",
                    width: 110,
                    render: (_value: unknown, row: MetricRow) => metricSource(row.config),
                  },
                  {
                    title: "依赖",
                    width: 180,
                    render: (_value: unknown, row: MetricRow) => {
                      const needs = metricNeeds(row.config);
                      if (!needs.length) {
                        return "无";
                      }
                      return (
                        <span>
                          {needs.map((need) => (
                            <Tag key={need}>{need}</Tag>
                          ))}
                        </span>
                      );
                    },
                  },
                ]}
              />
            </section>
          ))}
        </div>
      </QueryState>
    </div>
  );
}
