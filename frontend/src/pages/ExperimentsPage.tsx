import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Empty, Select, Space, Table } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { QueryState, SafeJson, SafeText } from "../components/States";
import { asRecord, formatMetric, numberOrNull, text } from "../lib/display";
import { useSession } from "../session";

export function ExperimentsPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [leftRunId, setLeftRunId] = useState("");
  const [rightRunId, setRightRunId] = useState("");
  const [leftBatchId, setLeftBatchId] = useState("");
  const [rightBatchId, setRightBatchId] = useState("");
  const runs = useQuery({
    queryKey: ["runs", projectId, 1, ""],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 100 }, signal),
  });
  const comparison = useQuery({
    queryKey: ["compare-runs", projectId, leftRunId, rightRunId],
    enabled: Boolean(leftRunId && rightRunId && leftRunId !== rightRunId),
    queryFn: ({ signal }) => api.compareRuns(token, projectId, leftRunId, rightRunId, signal),
  });
  const leftTrials = useQuery({
    queryKey: ["trials", projectId, leftRunId, 1],
    enabled: Boolean(leftRunId),
    queryFn: ({ signal }) => api.listTrials(token, projectId, leftRunId, 1, signal),
  });
  const rightTrials = useQuery({
    queryKey: ["trials", projectId, rightRunId, 1],
    enabled: Boolean(rightRunId),
    queryFn: ({ signal }) => api.listTrials(token, projectId, rightRunId, 1, signal),
  });
  const diff = useQuery({
    queryKey: ["sample-diff", projectId, leftBatchId, rightBatchId],
    enabled: Boolean(comparison.data?.comparable && leftBatchId && rightBatchId),
    queryFn: ({ signal }) => api.sampleDiff(token, projectId, leftBatchId, rightBatchId, signal),
  });
  const options = (runs.data?.data ?? []).map((item) => ({
    value: text(item.id),
    label: runLabel(item),
  }));
  const leftOptions = options.filter((item) => item.value !== rightRunId);
  const rightOptions = options.filter((item) => item.value !== leftRunId);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>实验对比</h1>
          <p>先判断两次运行是否可比。不可比时只说明原因，不展示性能提升结论。</p>
        </div>
      </div>
      <QueryState isLoading={runs.isLoading} error={runs.error}>
        {options.length === 0 ? (
          <Empty
            className="experiment-empty"
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description="当前项目还没有评测任务"
          >
            <Button type="primary" onClick={() => navigate("/runs/new")}>
              创建评测
            </Button>
          </Empty>
        ) : (
          <>
            <Space className="experiment-run-picker" wrap>
              <Select
                aria-label="左侧 Run"
                optionFilterProp="label"
                placeholder="左侧 Run"
                options={leftOptions}
                value={leftRunId || undefined}
                onChange={(value) => {
                  setLeftRunId(value);
                  setLeftBatchId("");
                }}
              />
              <Select
                aria-label="右侧 Run"
                optionFilterProp="label"
                placeholder="右侧 Run"
                options={rightOptions}
                value={rightRunId || undefined}
                onChange={(value) => {
                  setRightRunId(value);
                  setRightBatchId("");
                }}
              />
            </Space>
            <QueryState isLoading={comparison.isLoading} error={comparison.error}>
              {comparison.data ? (
                <>
                  <Alert
                    type={comparison.data.comparable ? "success" : "warning"}
                    showIcon
                    message={comparison.data.comparable ? "两次运行可比" : "两次运行不可比"}
                    description={<SafeText value={comparison.data.reason} />}
                  />
                  <DescriptionsLike value={comparison.data} />
                  {comparison.data.comparable ? (
                    <Space direction="vertical" style={{ width: "100%", marginTop: 12 }}>
                      <BatchSelect
                        label="左侧批次"
                        trials={leftTrials.data?.data ?? []}
                        value={leftBatchId}
                        onChange={setLeftBatchId}
                      />
                      <BatchSelect
                        label="右侧批次"
                        trials={rightTrials.data?.data ?? []}
                        value={rightBatchId}
                        onChange={setRightBatchId}
                      />
                      <QueryState isLoading={diff.isLoading} error={diff.error}>
                        <Table
                          size="small"
                          pagination={false}
                          rowKey={(row) => text(row.metricKey)}
                          dataSource={diff.data ?? []}
                          columns={[
                            { title: "指标", dataIndex: "metricKey" },
                            {
                              title: "左侧",
                              render: (_value, row) =>
                                formatMetric(asRecord(row.left)?.numeric ?? scoreNumber(row.left)),
                            },
                            {
                              title: "右侧",
                              render: (_value, row) =>
                                formatMetric(asRecord(row.right)?.numeric ?? scoreNumber(row.right)),
                            },
                            {
                              title: "变化",
                              render: (_value, row) => {
                                const left = scoreNumber(row.left);
                                const right = scoreNumber(row.right);
                                if (left === null || right === null) {
                                  return "不适用";
                                }
                                return formatMetric(right - left);
                              },
                            },
                          ]}
                        />
                      </QueryState>
                    </Space>
                  ) : null}
                </>
              ) : (
                <p>选择两次不同的运行后显示可比性。</p>
              )}
            </QueryState>
          </>
        )}
      </QueryState>
    </div>
  );
}

function runLabel(value: unknown): string {
  const run = asRecord(value);
  const spec = asRecord(run?.spec);
  const experiment = asRecord(spec?.experiment);
  const name = text(experiment?.name) || text(spec?.name) || text(run?.id).slice(0, 8) || "未命名运行";
  return `${name} · ${text(run?.status) || "UNKNOWN"}`;
}

function scoreNumber(value: unknown): number | null {
  const score = asRecord(value);
  const scoreValue = asRecord(score?.value);
  return numberOrNull(scoreValue?.numeric);
}

function DescriptionsLike({ value }: { value: unknown }) {
  return <SafeJson value={value} />;
}

function BatchSelect({
  label,
  trials,
  value,
  onChange,
}: {
  label: string;
  trials: { caseKey?: unknown; trialIndex?: unknown; evaluationBatchId?: unknown }[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Select
      className="experiment-batch-picker"
      placeholder={label}
      value={value || undefined}
      onChange={onChange}
      options={trials.filter((item) => item.evaluationBatchId).map((item) => ({
        value: text(item.evaluationBatchId),
        label: `${label} ${text(item.caseKey)} #${text(item.trialIndex)}`,
      }))}
    />
  );
}
