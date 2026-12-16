import { useQuery } from "@tanstack/react-query";
import { Table, Tag } from "antd";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import {
  describeMetric,
  groupMetrics,
  latestMetricVersions,
  metricNeeds,
  metricSource,
} from "../evaluators/catalog";
import { asRecord, text } from "../lib/display";
import { platformLabel, projectPlatform } from "../projects/platform";
import { useSession } from "../session";

type MetricVersion = {
  id: string;
  name: string;
  version: number;
  appliesTo: string[];
  config: Record<string, unknown> | null;
};

type MetricRow = MetricVersion & {
  history: MetricVersion[];
};

function appliesTo(row: JsonRecord): string[] {
  return Array.isArray(row.appliesTo) ? row.appliesTo.map(text) : [];
}

function versionNumber(value: unknown): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function EvaluatorsPage() {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const platformName = platformLabel(platform);
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const versions = (evaluators.data ?? []).map(
    (row): MetricVersion => ({
      id: text(row.id),
      name: text(row.name),
      version: versionNumber(row.version),
      appliesTo: appliesTo(row),
      config: asRecord(row.config),
    }),
  );
  const groups = groupMetrics(
    latestMetricVersions(versions).map(({ latest, history }): MetricRow => ({
      ...latest,
      history,
    })),
    platform,
  );

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测指标</h1>
          <p>
            {platform
              ? `当前项目只显示${platformName}可用指标。每个指标只显示最新版本，必要时可展开查看历史版本。`
              : "按知识库、Agent 和通用分开。每个指标只显示最新版本，必要时可展开查看历史版本。"}
          </p>
        </div>
      </div>
      <QueryState
        isLoading={evaluators.isLoading}
        error={evaluators.error}
        empty={groups.every((group) => group.rows.length === 0)}
        emptyText={platform ? `当前项目还没有可用的${platformName}指标` : "还没有可用指标"}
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
                tableLayout="fixed"
                pagination={false}
                scroll={{ x: 840 }}
                rowKey={(row) => row.id || row.name}
                dataSource={group.rows}
                expandable={{
                  rowExpandable: (row) => row.history.length > 0,
                  expandedRowRender: (row) => (
                    <div className="metric-history-list">
                      {row.history.map((version) => (
                        <div key={version.id || version.version} className="metric-history-row">
                          <strong>{`历史版本 v${version.version}`}</strong>
                          <span>{metricSource(version.config)}</span>
                          <span>{metricNeeds(version.config).join("、") || "无额外依赖"}</span>
                        </div>
                      ))}
                    </div>
                  ),
                }}
                columns={[
                  {
                    title: "名称",
                    width: 260,
                    render: (_value: unknown, row: MetricRow) => {
                      const copy = describeMetric(row.name);
                      return (
                        <div>
                          <div className="metric-title-line">
                            <span>{copy.title}</span>
                            <Tag className="metric-version-tag">{`v${row.version}`}</Tag>
                            {row.history.length > 0 ? (
                              <span className="muted">{`${row.history.length} 个历史版本`}</span>
                            ) : null}
                          </div>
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
