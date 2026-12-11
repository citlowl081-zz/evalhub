import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Descriptions, Select, Space, Table, Tabs, Tag } from "antd";
import { useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { MetricBars } from "../components/MetricBars";
import { QueryState, SafeJson, SafeText } from "../components/States";
import {
  asRecord,
  collectionLabel,
  errorPresentation,
  formatMetric,
  idempotencyKey,
  isActiveRun,
  numberOrNull,
  text,
} from "../lib/display";
import { useSession } from "../session";

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const progress = useQuery({
    queryKey: ["progress", projectId, runId],
    queryFn: ({ signal }) => api.progress(token, projectId, runId, signal),
    refetchInterval: (query) => (isActiveRun(query.state.data?.status) ? 3000 : false),
  });
  const active = isActiveRun(progress.data?.status);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>评测任务 {runId}</h1>
          <p>报告、Trace 和重新评分都读取真实接口。缺失指标保持为空，不会显示成 0 分。</p>
        </div>
        <Button
          danger
          disabled={!active}
          onClick={() => api.cancelRun(token, projectId, runId)}
        >
          取消未完成任务
        </Button>
      </div>
      <QueryState isLoading={progress.isLoading} error={progress.error}>
        <Descriptions size="small" bordered column={4} style={{ marginBottom: 12 }}>
          <Descriptions.Item label="状态">{text(progress.data?.status)}</Descriptions.Item>
          <Descriptions.Item label="Trial">{text(progress.data?.totalTrials)}</Descriptions.Item>
          <Descriptions.Item label="完成">{text(progress.data?.completed)}</Descriptions.Item>
          <Descriptions.Item label="失败">{text(progress.data?.failed)}</Descriptions.Item>
          <Descriptions.Item label="运行中">{text(progress.data?.running)}</Descriptions.Item>
          <Descriptions.Item label="等待">{text(progress.data?.pending)}</Descriptions.Item>
          <Descriptions.Item label="不完整">{text(progress.data?.incomplete)}</Descriptions.Item>
          <Descriptions.Item label="已取消">{text(progress.data?.cancelled)}</Descriptions.Item>
        </Descriptions>
      </QueryState>
      <Tabs
        items={[
          { key: "rag", label: "RAG 报告", children: <ReportPanel projectId={projectId} token={token} runId={runId} kind="rag" /> },
          { key: "agent", label: "Agent 报告", children: <ReportPanel projectId={projectId} token={token} runId={runId} kind="agent" /> },
          { key: "trials", label: "样本", children: <TrialsPanel projectId={projectId} token={token} runId={runId} /> },
          { key: "trace", label: "Trace", children: <TracePanel projectId={projectId} token={token} runId={runId} /> },
          { key: "stability", label: "稳定性", children: <StabilityPanel projectId={projectId} token={token} runId={runId} /> },
          { key: "failures", label: "失败归因", children: <FailurePanel projectId={projectId} token={token} runId={runId} /> },
          { key: "rescore", label: "重新评分", children: <RescorePanel projectId={projectId} token={token} runId={runId} /> },
        ]}
      />
    </div>
  );
}

function ReportPanel({ projectId, token, runId, kind }: PanelProps & { kind: "rag" | "agent" }) {
  const report = useQuery({
    queryKey: ["report", projectId, runId, kind],
    queryFn: ({ signal }) =>
      kind === "rag" ? api.report(token, projectId, runId, signal) : api.agentReport(token, projectId, runId, signal),
  });
  const metrics = asRecord(report.data?.metrics) ?? {};
  const items = Object.entries(metrics).map(([name, value]) => ({
    name,
    value: numberOrNull(asRecord(value)?.value),
  }));
  return (
    <QueryState isLoading={report.isLoading} error={report.error}>
      <Descriptions size="small" column={3} style={{ marginBottom: 12 }}>
        <Descriptions.Item label="目标执行成功">{formatMetric(report.data?.executionSuccessRate)}</Descriptions.Item>
        <Descriptions.Item label="任务成功">{formatMetric(report.data?.endToEndTaskSuccessRate)}</Descriptions.Item>
        <Descriptions.Item label="评测覆盖">{formatMetric(report.data?.evaluationCoverage)}</Descriptions.Item>
        <Descriptions.Item label="基础设施错误">{formatMetric(report.data?.infrastructureErrorRate)}</Descriptions.Item>
        <Descriptions.Item label="Judge 错误">{formatMetric(report.data?.judgeErrorRate)}</Descriptions.Item>
        <Descriptions.Item label="条件质量分">{formatMetric(report.data?.conditionalQualityScore)}</Descriptions.Item>
      </Descriptions>
      <MetricBars items={items} />
      <Table
        size="small"
        pagination={false}
        rowKey={(row) => row.name}
        dataSource={Object.entries(metrics).map(([name, value]) => ({ name, ...(asRecord(value) ?? {}) }))}
        columns={[
          { title: "指标", dataIndex: "name" },
          { title: "数值", dataIndex: "value", render: (value) => formatMetric(value) },
          { title: "有效", dataIndex: "validCount" },
          { title: "通过", dataIndex: "passedCount" },
          { title: "失败", dataIndex: "failedCount" },
          { title: "不适用", dataIndex: "notApplicableCount" },
          { title: "缺失", dataIndex: "dataMissingCount" },
          { title: "评分错误", dataIndex: "evaluatorErrorCount" },
          { title: "Judge 错误", dataIndex: "judgeErrorCount" },
        ]}
      />
    </QueryState>
  );
}

function TrialsPanel({ projectId, token, runId }: PanelProps) {
  const [page, setPage] = useState(1);
  const [trial, setTrial] = useState<JsonRecord | null>(null);
  const trials = useQuery({
    queryKey: ["trials", projectId, runId, page],
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, page, signal),
  });
  const executionId = text(trial?.executionResultId);
  const execution = useQuery({
    queryKey: ["execution", projectId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({ signal }) => api.getExecution(token, projectId, executionId, signal),
  });
  return (
    <QueryState isLoading={trials.isLoading} error={trials.error}>
      <Table
        size="small"
        rowKey={(row) => text(row.id)}
        dataSource={trials.data?.data ?? []}
        onRow={(row) => ({ onClick: () => setTrial(row) })}
        pagination={{
          current: page,
          pageSize: 20,
          total: trials.data?.pagination.total,
          showSizeChanger: false,
          onChange: setPage,
        }}
        columns={[
          { title: "样本", dataIndex: "caseKey" },
          { title: "次序", dataIndex: "trialIndex" },
          { title: "状态", dataIndex: "status", render: (value) => <Tag>{text(value)}</Tag> },
          { title: "错误", render: (_value, row) => text(asRecord(row.error)?.code) || "—" },
        ]}
      />
      {execution.data ? (
        <Space direction="vertical" style={{ width: "100%", marginTop: 12 }}>
          <Alert type="info" showIcon message={`执行状态 ${text(execution.data.status)}`} description="检索证据来自 ExecutionResult。没有检索字段时不展示虚构的检索指标。" />
          <SafeJson value={{ output: execution.data.output, retrieval: execution.data.retrieval, error: execution.data.error }} />
        </Space>
      ) : null}
    </QueryState>
  );
}

type TraceNode = JsonRecord & { children?: TraceNode[] };

function TracePanel({ projectId, token, runId }: PanelProps) {
  const trials = useQuery({
    queryKey: ["trials", projectId, runId, 1],
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, 1, signal),
  });
  const [executionId, setExecutionId] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [errorsOnly, setErrorsOnly] = useState(false);
  const trace = useQuery({
    queryKey: ["agent-trace", projectId, runId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({ signal }) => api.agentTrace(token, projectId, runId, executionId, signal),
  });
  const roots = (asRecord(trace.data?.trace)?.roots ?? []) as TraceNode[];
  const timeline = (asRecord(trace.data?.trace)?.timeline ?? []) as JsonRecord[];
  const visibleTimeline = timeline.filter((item) => {
    if (typeFilter && text(item.spanType) !== typeFilter) {
      return false;
    }
    if (errorsOnly && text(item.status) !== "ERROR") {
      return false;
    }
    return true;
  });
  const selected = timeline.find((item) => text(item.spanId) === selectedId) ?? null;
  const toolCalls = Array.isArray(trace.data?.toolCalls) ? trace.data.toolCalls : [];
  const environment = asRecord(trace.data?.environment);
  const collection = asRecord(trace.data?.collection);

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      <Select
        style={{ width: 420 }}
        placeholder="选择一条已有 ExecutionResult"
        value={executionId || undefined}
        onChange={setExecutionId}
        options={(trials.data?.data ?? [])
          .filter((item) => item.executionResultId)
          .map((item) => ({
            value: text(item.executionResultId),
            label: `${text(item.caseKey)} #${text(item.trialIndex)}`,
          }))}
      />
      <Space>
        <Select
          allowClear
          placeholder="节点类型"
          style={{ width: 180 }}
          value={typeFilter || undefined}
          onChange={(value) => setTypeFilter(value ?? "")}
          options={[...new Set(timeline.map((item) => text(item.spanType)).filter(Boolean))].map((value) => ({ value, label: value }))}
        />
        <Button type={errorsOnly ? "primary" : "default"} onClick={() => setErrorsOnly((value) => !value)}>
          只看错误
        </Button>
      </Space>
      <QueryState isLoading={trace.isLoading} error={trace.error}>
        {executionId && roots.length === 0 && !trace.isLoading ? (
          <Alert type="warning" showIcon message="这条执行没有 Trace。页面不会根据最终回答补造轨迹。" />
        ) : null}
        <div className="trace-layout">
          <div className="trace-pane">
            {roots.map((node) => (
              <TraceTree key={text(node.spanId)} node={node} depth={0} selectedId={selectedId} onSelect={setSelectedId} />
            ))}
          </div>
          <div className="trace-pane">
            {visibleTimeline.map((item) => (
              <button
                key={text(item.spanId)}
                className={`trace-node${text(item.spanId) === selectedId ? " selected" : ""}${text(item.status) === "ERROR" ? " error" : ""}`}
                onClick={() => setSelectedId(text(item.spanId))}
              >
                {text(item.spanType) || "SPAN"} · {text(item.name)} · {item.durationMs == null ? "耗时未采集" : `${text(item.durationMs)} ms`}
              </button>
            ))}
          </div>
          <div className="trace-pane">
            {selected ? <SafeJson value={selected} /> : <p>选择一个节点查看参数、结果和耗时。</p>}
            <p>工具调用 {collectionLabel(collection?.toolCalls, toolCalls.length)}</p>
            <SafeJson value={toolCalls} />
          </div>
        </div>
        <h3>环境状态</h3>
        <p>终态和预期断言来自执行记录。未采集的快照保持为空。</p>
        <SafeJson value={environment} />
      </QueryState>
    </Space>
  );
}

function TraceTree({
  node,
  depth,
  selectedId,
  onSelect,
}: {
  node: TraceNode;
  depth: number;
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  const children = Array.isArray(node.children) ? node.children : [];
  return (
    <div style={{ marginLeft: depth * 12 }}>
      <button
        className={`trace-node${text(node.spanId) === selectedId ? " selected" : ""}${text(node.status) === "ERROR" ? " error" : ""}`}
        onClick={() => onSelect(text(node.spanId))}
      >
        {text(node.spanType) || "SPAN"} {text(node.name)}
      </button>
      {children.map((child) => (
        <TraceTree key={text(child.spanId)} node={child} depth={depth + 1} selectedId={selectedId} onSelect={onSelect} />
      ))}
    </div>
  );
}

function StabilityPanel({ projectId, token, runId }: PanelProps) {
  const stability = useQuery({
    queryKey: ["stability", projectId, runId],
    queryFn: ({ signal }) => api.stability(token, projectId, runId, signal),
  });
  const cases = Array.isArray(stability.data?.cases) ? stability.data.cases : [];
  return (
    <QueryState isLoading={stability.isLoading} error={stability.error}>
      <Alert
        type={stability.data?.evidenceSufficient ? "info" : "warning"}
        showIcon
        message={stability.data?.evidenceSufficient ? "有效试验足以计算当前 k" : "证据不足，pass@k / pass^k 不适用"}
        description={`k=${text(stability.data?.k) || "未返回"} · 有效 ${text(stability.data?.validTrials)} · 排除 ${text(stability.data?.excludedTrials)}`}
      />
      <Descriptions size="small" column={3} style={{ margin: "12px 0" }}>
        <Descriptions.Item label="pass@k">{formatMetric(stability.data?.passAtK)}</Descriptions.Item>
        <Descriptions.Item label="pass^k">{formatMetric(stability.data?.passHatK)}</Descriptions.Item>
        <Descriptions.Item label="平均任务完成">{formatMetric(stability.data?.averageTaskCompletion)}</Descriptions.Item>
      </Descriptions>
      <Table
        size="small"
        pagination={false}
        rowKey={(row) => text(asRecord(row)?.caseKey)}
        dataSource={cases}
        columns={[
          { title: "样本", render: (_value, row) => text(asRecord(row)?.caseKey) },
          { title: "计划", render: (_value, row) => text(asRecord(row)?.totalTrials) },
          { title: "有效", render: (_value, row) => text(asRecord(row)?.validTrials) },
          { title: "排除", render: (_value, row) => text(asRecord(row)?.excludedTrials) },
          { title: "成功", render: (_value, row) => text(asRecord(row)?.successes) },
          { title: "pass@k", render: (_value, row) => formatMetric(asRecord(row)?.passAtK) },
          { title: "pass^k", render: (_value, row) => formatMetric(asRecord(row)?.passHatK) },
        ]}
      />
      <h3>排除原因</h3>
      <SafeJson value={stability.data?.errorBreakdown} />
    </QueryState>
  );
}

function FailurePanel({ projectId, token, runId }: PanelProps) {
  const failures = useQuery({
    queryKey: ["failures", projectId, runId],
    queryFn: ({ signal }) => api.failures(token, projectId, runId, signal),
  });
  const attributions = useQuery({
    queryKey: ["attributions", projectId, runId],
    queryFn: ({ signal }) => api.attributions(token, projectId, runId, signal),
  });
  const rows = useMemo(() => [...(failures.data ?? []), ...(attributions.data ?? [])], [failures.data, attributions.data]);
  return (
    <QueryState isLoading={failures.isLoading || attributions.isLoading} error={failures.error ?? attributions.error} empty={rows.length === 0}>
      <Table
        size="small"
        rowKey={(row) => `${text(row.trialId)}-${text(row.category)}-${text(row.reason)}`}
        dataSource={rows}
        expandable={{ expandedRowRender: (row) => <SafeJson value={row.evidence} /> }}
        columns={[
          { title: "样本", dataIndex: "caseKey" },
          { title: "类别", dataIndex: "category" },
          { title: "严重级别", dataIndex: "severity", render: (value) => text(value) || "未声明" },
          { title: "证据", dataIndex: "evidenceSufficiency", render: (value) => text(value) || "未声明" },
          { title: "不确定性", dataIndex: "uncertainty", render: (value) => text(value) || "未声明" },
          { title: "说明", dataIndex: "reason", render: (value) => <SafeText value={value} /> },
          { title: "规则", dataIndex: "ruleVersion" },
          { title: "Span", render: (_value, row) => Array.isArray(row.relatedSpanIds) ? row.relatedSpanIds.join(", ") : "—" },
        ]}
      />
    </QueryState>
  );
}

function RescorePanel({ projectId, token, runId }: PanelProps) {
  const queryClient = useQueryClient();
  const keyRef = useRef(idempotencyKey());
  const [executionId, setExecutionId] = useState("");
  const [evaluatorIds, setEvaluatorIds] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const trials = useQuery({
    queryKey: ["trials", projectId, runId, 1],
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, 1, signal),
  });
  const evaluators = useQuery({
    queryKey: ["evaluators", projectId],
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const batches = useQuery({
    queryKey: ["batches", projectId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({ signal }) => api.listBatches(token, projectId, executionId, signal),
  });

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      <Alert type="info" showIcon message="重新评分提交 RESCORE 事件，绑定原 ExecutionResult，不重新调用 Target，也不覆盖旧 Score。" />
      {notice ? <Alert type="success" message={notice} /> : null}
      {error ? <Alert type="error" message={error} /> : null}
      <Select
        style={{ width: 420 }}
        placeholder="ExecutionResult"
        value={executionId || undefined}
        onChange={setExecutionId}
        options={(trials.data?.data ?? []).filter((item) => item.executionResultId).map((item) => ({
          value: text(item.executionResultId),
          label: text(item.caseKey),
        }))}
      />
      <Select
        mode="multiple"
        style={{ width: "100%" }}
        placeholder="EvaluatorVersion"
        value={evaluatorIds}
        onChange={setEvaluatorIds}
        options={(evaluators.data ?? []).map((item) => ({ value: text(item.id), label: text(item.name) }))}
      />
      <Button
        type="primary"
        disabled={!executionId || evaluatorIds.length === 0}
        onClick={async () => {
          setError(null);
          try {
            const result = await api.rescore(token, projectId, runId, {
              executionResultId: executionId,
              evaluatorVersionIds: evaluatorIds,
            }, keyRef.current);
            setNotice(`已提交重新评分事件 ${text(result.eventId)}。刷新批次可看到新的 RESCORE 批次。`);
            await queryClient.invalidateQueries({ queryKey: ["batches", projectId, executionId] });
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          }
        }}
      >
        提交重新评分
      </Button>
      <Table
        size="small"
        rowKey={(row) => text(row.id)}
        dataSource={batches.data ?? []}
        pagination={false}
        columns={[
          { title: "批次", dataIndex: "id", render: (value) => <SafeText value={value} /> },
          { title: "类型", dataIndex: "kind" },
          { title: "状态", dataIndex: "status" },
          { title: "同一执行结果", dataIndex: "executionResultId", render: (value) => text(value) === executionId ? "是" : "否" },
        ]}
      />
    </Space>
  );
}

type PanelProps = {
  projectId: string;
  token: string;
  runId: string;
};
