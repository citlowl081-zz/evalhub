import { ElectricTrace } from '../components/ElectricTrace';
import { KnowledgeReview, type Review } from "../components/KnowledgeReview";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Descriptions, Select, Space, Table, Tabs, Tag } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { MetricBars } from "../components/MetricBars";
import { QueryState, SafeJson, SafeText } from "../components/States";
import { TraceExplorer } from "../components/TraceExplorer";
import {
  asRecord,
  errorPresentation,
  formatMetric,
  formatOptional,
  idempotencyKey,
  isActiveRun,
  numberOrNull,
  text,
} from "../lib/display";
import { useSession } from "../session";

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const progress = useQuery({
    queryKey: ["progress", projectId, runId],
    queryFn: ({ signal }) => api.progress(token, projectId, runId, signal),
    refetchInterval: (query) => (isActiveRun(query.state.data?.status) ? 3000 : false),
  });
  const status = text(progress.data?.status);
  const run = useQuery({
    queryKey: ["run", projectId, runId],
    queryFn: ({signal}) => api.getRun(token, projectId, runId, signal),
  });
  const cancel = useMutation({
    mutationFn: () => api.cancelRun(token, projectId, runId),
    onSuccess: () => progress.refetch(),
  });
  const active = isActiveRun(status);
  const reportsReady = status === "COMPLETED" || status === "COMPLETED_WITH_ERRORS";
  const electric = session?.category === "电气" && asRecord(run.data?.spec)?.ragMode === "RETRIEVAL_ONLY";
  const requestedTab = searchParams.get("tab") ?? "rag";
  const activeTab = DETAIL_TABS.has(requestedTab) && (!electric || ["rag", "trials", "trace", "failures"].includes(requestedTab)) ? requestedTab : "rag";
  const reportWaitingMessage = active
    ? "报告将在运行完成后生成"
    : "运行未完成，报告尚未生成";

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>{electric ? text(asRecord(run.data?.spec)?.name) || "知识库检索报告" : `测评详情 ${runId}`}</h1>
          {electric ? <p><Link to="/runs">测评流水线</Link> · <Link to="/datasets">数据集</Link> · <Link to="/targets">被测系统</Link> · <Link to="/reports">全部报告</Link> · <Link to={'/traces?runId='+runId}>本次 Trace 分析</Link></p> : <p>报告、Trace 和重新评分都读取真实接口。缺失指标保持为空，不会显示成 0 分。</p>}
        </div>
        <Button
          danger
          disabled={!active || cancel.isPending || cancel.isSuccess}
          loading={cancel.isPending}
          onClick={() => cancel.mutate()}
        >
          取消未完成任务
        </Button>
      </div>
      {cancel.isError && <Alert type="error" message={errorPresentation(cancel.error).detail} />}
      {cancel.isSuccess && <Alert type="success" message="取消请求已提交" />}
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
        activeKey={activeTab}
        onChange={(key) => {
          const next = new URLSearchParams(searchParams);
          next.set("tab", key);
          setSearchParams(next, { replace: true });
        }}
        items={[
          { key: "judge", label: "打分", children: <JudgeScorePanel projectId={projectId} token={token} runId={runId} active={active} /> },
          { key: "rag", label: "RAG 报告", children: <ReportPanel projectId={projectId} token={token} runId={runId} kind="rag" ready={reportsReady} waitingMessage={reportWaitingMessage} /> },
          { key: "agent", label: "Agent 报告", children: <ReportPanel projectId={projectId} token={token} runId={runId} kind="agent" ready={reportsReady} waitingMessage={reportWaitingMessage} /> },
          { key: "trials", label: "样本", children: <TrialsPanel projectId={projectId} token={token} runId={runId} runStatus={status} retrievalOnly={asRecord(run.data?.spec)?.ragMode === "RETRIEVAL_ONLY"} /> },
          { key: "trace", label: "Trace", children: electric ? <ElectricTrace fixedId={runId}/> : <TracePanel projectId={projectId} token={token} runId={runId} /> },
          { key: "stability", label: "稳定性", children: <StabilityPanel projectId={projectId} token={token} runId={runId} /> },
          { key: "failures", label: "失败归因", children: <FailurePanel projectId={projectId} token={token} runId={runId} /> },
          { key: "rescore", label: "重新评分", children: <RescorePanel projectId={projectId} token={token} runId={runId} /> },
        ].filter(item => !electric || ["rag", "trials", "trace", "failures"].includes(item.key))}
      />
    </div>
  );
}

const DETAIL_TABS = new Set(["judge", "rag", "agent", "trials", "trace", "stability", "failures", "rescore"]);

function ReportPanel({
  projectId,
  token,
  runId,
  kind,
  ready,
  waitingMessage,
}: PanelProps & {
  kind: "rag" | "agent";
  ready: boolean;
  waitingMessage: string;
}) {
  const report = useQuery({
    queryKey: ["report", projectId, runId, kind],
    enabled: ready,
    queryFn: ({ signal }) =>
      kind === "rag" ? api.report(token, projectId, runId, signal) : api.agentReport(token, projectId, runId, signal),
  });
  if (!ready) {
    return <Alert type="info" showIcon message={waitingMessage} />;
  }
  const metrics = asRecord(report.data?.metrics) ?? {};
  const items = Object.entries(metrics).map(([name, value]) => ({
    name,
    value: numberOrNull(asRecord(value)?.value),
  }));
  return (
    <QueryState isLoading={report.isLoading} error={report.error}>
      {report.data?.knowledgeReview ? <KnowledgeReview metrics={metrics} runId={runId} review={report.data.knowledgeReview as Review}/> : <Descriptions size="small" column={3} style={{ marginBottom: 12 }}>
        <Descriptions.Item label="目标执行成功">{formatMetric(report.data?.executionSuccessRate)}</Descriptions.Item>
        <Descriptions.Item label="任务成功">{formatMetric(report.data?.endToEndTaskSuccessRate)}</Descriptions.Item>
        <Descriptions.Item label="评测覆盖">{formatMetric(report.data?.evaluationCoverage)}</Descriptions.Item>
        <Descriptions.Item label="基础设施错误">{formatMetric(report.data?.infrastructureErrorRate)}</Descriptions.Item>
        <Descriptions.Item label="Judge 错误">{formatMetric(report.data?.judgeErrorRate)}</Descriptions.Item>
        <Descriptions.Item label="条件质量分">{formatMetric(report.data?.conditionalQualityScore)}</Descriptions.Item>
      </Descriptions>}
      {kind === "agent" && report.data && (
        <Descriptions size="small" column={2} style={{ marginBottom: 12 }}>
          <Descriptions.Item label="输入 Token 合计（已采集）">{formatOptional(numberOrNull(report.data.totalInputTokens))}</Descriptions.Item>
          <Descriptions.Item label="输出 Token 合计（已采集）">{formatOptional(numberOrNull(report.data.totalOutputTokens))}</Descriptions.Item>
          <Descriptions.Item label="平均目标延迟">{latencyLabel(report.data.averageTargetLatencyMs)}</Descriptions.Item>
          <Descriptions.Item label="P95 目标延迟">{latencyLabel(report.data.p95TargetLatencyMs)}</Descriptions.Item>
        </Descriptions>
      )}
      <MetricBars items={items} />
      <Table
        size="small"
        pagination={false}
        rowKey={(row) => row.name}
        dataSource={Object.entries(metrics).map(([name, value]) => ({ name, ...(asRecord(value) ?? {}) }))}
        columns={[
          { title: "指标", dataIndex: "name" },
          { title: "数值", dataIndex: "value", render: (value) => value == null ? "无分数" : formatMetric(value) },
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

function TrialsPanel({ projectId, token, runId, runStatus, retrievalOnly }: PanelProps & { runStatus: string; retrievalOnly: boolean }) {
  const [page, setPage] = useState(1);
  const [selectedTrialId, setSelectedTrialId] = useState("");
  const trials = useQuery({
    queryKey: ["trials", projectId, runId, page, runStatus],
    enabled: Boolean(runStatus),
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, page, signal),
  });
  const trial = trials.data?.data.find((row) => text(row.id) === selectedTrialId);
  const executionId = text(trial?.executionResultId);
  const execution = useQuery({
    queryKey: ["execution", projectId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({ signal }) => api.getExecution(token, projectId, executionId, signal),
  });
  const batches = useQuery({
    queryKey: ["batches", projectId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({signal}) => api.listBatches(token, projectId, executionId, signal),
  });
  const main = batches.data?.find(b => b.kind === "MAIN");
  const batch = useQuery({
    queryKey: ["batch", projectId, main?.id], enabled: !!main?.id,
    queryFn: ({signal}) => api.getBatch(token, projectId, text(main?.id), signal),
  });
  const retrieval = asRecord(execution.data?.retrieval);
  const traceId = text(asRecord(execution.data?.trace)?.traceId);
  const results: JsonRecord[] = Array.isArray(batch.data?.results) ? batch.data.results : [];
  const attempts: JsonRecord[] = Array.isArray(batch.data?.attempts) ? batch.data.attempts : [];
  return (
    <QueryState isLoading={trials.isLoading} error={trials.error}>
      <Table
        size="small"
        rowKey={(row) => text(row.id)}
        dataSource={trials.data?.data ?? []}
        onRow={(row) => ({ onClick: () => setSelectedTrialId(text(row.id)) })}
        pagination={{
          current: page,
          pageSize: 20,
          total: trials.data?.pagination.total,
          showSizeChanger: false,
          onChange: setPage,
        }}
        columns={[
          { title: "样本", dataIndex: "caseKey", render: (key,row) => <Button type="link" onClick={()=>setSelectedTrialId(text(row.id))}>{text(key)}</Button> },
          { title: "次序", dataIndex: "trialIndex" },
          { title: "状态", dataIndex: "status", render: (value) => <Tag>{text(value)}</Tag> },
          { title: "错误", render: (_value, row) => text(asRecord(row.error)?.code) || "—" },
        ]}
      />
      {trial && !executionId && <Alert type="info" message={text(asRecord(trial.error)?.message)||"尚无执行结果"}/>}
      <QueryState isLoading={execution.isLoading || batches.isLoading || batch.isLoading} error={execution.error || batches.error || batch.error}>
      {execution.data ? (
        <Space direction="vertical" style={{ width: "100%", marginTop: 12 }}>
          <h3>{text(trial?.caseKey)} · {text(execution.data.status)} {traceId && <Link to={`/trace-records/${encodeURIComponent(traceId)}`}>查看 Trace</Link>}</h3>
          <p>输入：{text(asRecord(execution.data.targetInput)?.query)||text(trial?.caseKey)}</p>
          {!retrievalOnly && <p>回答：{text(asRecord(execution.data.output)?.answer)||"未采集"}</p>}
          {!!execution.data.error && <Alert type="error" message={text(asRecord(execution.data.error)?.message)}/>}
          {!main && <Alert type="info" message="暂无 MAIN 评分批次"/>}
          <Table size="small" rowKey="id" pagination={false} dataSource={results} scroll={{x:760}} columns={[
            {title:"指标",render:(_,row)=>text(asRecord(row.score)?.metricKey)||text(asRecord(row.score)?.metricName)},
            {title:"状态",dataIndex:"status",render:value=><Tag>{text(value)}</Tag>},
            {title:"数值",render:(_,row)=>{const value=asRecord(asRecord(row.score)?.value);return text(value?.numeric??value?.boolean??value?.categorical)||"无分数"}},
            {title:"阈值",render:(_,row)=>text(asRecord(row.score)?.threshold)||"未设置"},
            {title:"原因与证据",render:(_,row)=>{const score=asRecord(row.score);return <>{text(asRecord(row.error)?.message)||text(score?.reason)||"未采集"}<details><summary>评分证据</summary>{Object.entries(asRecord(score?.evidence)??{}).map(([k,v])=><div key={k}>{k}: {text(v)||JSON.stringify(v)}</div>)}版本：{text(row.evaluatorVersionId)}</details></>}},
          ]}/>
          <strong>检索结果</strong>
          {Array.isArray(retrieval?.items)?retrieval.items.length?retrieval.items.map((item,index)=><div key={`${item.rank}-${index}`}>#{item.rank} · {text(asRecord(item.metadata)?.documentName) || text(item.documentId)} · 版本 {text(item.documentVersion)} · {text(item.chunkId)}{item.score != null && ` · 相似度 ${text(item.score)}`}{item.content && ` · ${text(item.content)}`}</div>):"检索为空":"未采集"}
          {retrievalOnly ? <span>仅检索，不评测生成上下文</span> : <>
          <strong>实际生成上下文</strong>
          {Array.isArray(retrieval?.actualGenerationContexts)?retrieval.actualGenerationContexts.join(" / ")||"已采集为空":"未采集"}</>}
          <details><summary>评分尝试（{attempts.length}）</summary>{attempts.map(a=><p key={text(a.id)}>{text(a.evaluatorVersionId)} · #{text(a.attemptNo)} · {text(a.status)} {text(asRecord(a.error)?.message)}</p>)}</details>
          <details><summary>原始记录</summary><SafeJson value={{execution:execution.data,batch:batch.data}}/></details>
        </Space>
      ) : null}
      </QueryState>
    </QueryState>
  );
}

function TracePanel({ projectId, token, runId }: PanelProps) {
  const trials = useQuery({
    queryKey: ["trials", projectId, runId, 1],
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, 1, signal),
  });
  const [executionId, setExecutionId] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [errorsOnly, setErrorsOnly] = useState(false);
  const trace = useQuery({
    queryKey: ["agent-trace", projectId, runId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({ signal }) => api.agentTrace(token, projectId, runId, executionId, signal),
  });
  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      <Select
        allowClear
        style={{ width: 180 }}
        placeholder="节点类型"
        value={typeFilter || undefined}
        onChange={(value) => setTypeFilter(value ?? "")}
        options={["LLM", "TOOL", "AGENT", "RETRIEVER"].map((value) => ({ value, label: value }))}
      />
      <Button type={errorsOnly ? "primary" : "default"} onClick={() => setErrorsOnly((value) => !value)}>
        只看错误
      </Button>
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
      <QueryState isLoading={trace.isLoading} error={trace.error}>
        <TraceExplorer trace={filterTrace(trace.data ?? null, typeFilter, errorsOnly)} />
      </QueryState>
    </Space>
  );
}

function filterTrace(trace: JsonRecord | null, typeFilter: string, errorsOnly: boolean): JsonRecord | null {
  if (!trace) {
    return null;
  }
  const body = asRecord(trace.trace);
  const timeline = Array.isArray(body?.timeline) ? body.timeline : [];
  return {
    ...trace,
    trace: {
      ...(body ?? {}),
      timeline: timeline.filter((item) => {
        const row = asRecord(item);
        if (typeFilter && text(row?.spanType) !== typeFilter) {
          return false;
        }
        if (errorsOnly && text(row?.status) !== "ERROR") {
          return false;
        }
        return true;
      }),
    },
  };
}

function latencyLabel(value: unknown) {
  return numberOrNull(value) === null ? "未采集" : `${value} ms`;
}

function distributionLabel(value: unknown) {
  return Object.entries(asRecord(value) ?? {})
    .filter(([, count]) => typeof count === "number" && count > 0)
    .map(([bucket, count]) => `${bucket} × ${count}`)
    .join("、") || "未采集";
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
      <p className="muted">分布：观测值 × 试验数，仅统计已采集的有效试验。</p>
      <Table
        size="small"
        scroll={{ x: 1050 }}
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
          { title: "工具调用（次）", dataIndex: "toolCallCountDistribution", render: distributionLabel },
          { title: "输入 Token", dataIndex: "inputTokenDistribution", render: distributionLabel },
          { title: "输出 Token", dataIndex: "outputTokenDistribution", render: distributionLabel },
          { title: "延迟（ms）", dataIndex: "latencyMsDistribution", render: distributionLabel },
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

const JUDGE_STATUS: Record<string, string> = {
  PASSED: "已评分",
  FAILED: "已评分",
  JUDGE_ERROR: "打分模型出错",
  EVALUATOR_ERROR: "评分器出错",
  DATA_MISSING: "缺少数据",
  NOT_APPLICABLE: "不适用",
  INCOMPLETE: "评分中",
};

function JudgeScorePanel({ projectId, token, runId, active }: PanelProps & { active: boolean }) {
  const [staleBatches, setStaleBatches] = useState<Set<string> | null>(null);
  const [submittedAt, setSubmittedAt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const scores = useQuery({
    queryKey: ["judge-scores", projectId, runId],
    queryFn: ({ signal }) => api.listJudgeScores(token, projectId, runId, signal),
    refetchInterval: (query) => {
      if (active) {
        return 3000;
      }
      if (!staleBatches || Date.now() - submittedAt > 180000) {
        return false;
      }
      const rows = query.state.data?.data ?? [];
      return rows.some((row) => waitingForScore(row, staleBatches)) ? 3000 : false;
    },
  });
  const rows = scores.data?.data ?? [];
  const waiting = staleBatches !== null && rows.some((row) => waitingForScore(row, staleBatches));
  const { refetch } = scores;
  useEffect(() => {
    if (!active) {
      void refetch();
    }
  }, [active, refetch]);

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="运行时会自动用本项目对应的提示词和正在使用的打分模型评分。这里可以再评一次。只读已有回答，不会重新调用被测系统，旧分数保留。"
      />
      {notice ? <Alert type="success" message={notice} /> : null}
      {error ? <Alert type="error" message={error} /> : null}
      <Space wrap>
        <Button
          type="primary"
          loading={busy || waiting}
          onClick={async () => {
            setError(null);
            setNotice(null);
            setBusy(true);
            try {
              const before = new Set(rows.map((row) => text(row.batchId)).filter(Boolean));
              const result = await api.judgeScoreRun(
                token,
                projectId,
                runId,
                { standardId: null },
                idempotencyKey(),
              );
              setStaleBatches(before);
              setSubmittedAt(Date.now());
              setNotice(
                `已提交 ${text(result.queued)} 条，用 ${text(result.modelName)}（${text(result.model)}）按「${text(result.standard)}」打分。`,
              );
              await scores.refetch();
            } catch (caught) {
              setError(errorPresentation(caught).detail);
            } finally {
              setBusy(false);
            }
          }}
        >
          {waiting ? "评分中" : "用打分模型评分"}
        </Button>
      </Space>
      <QueryState isLoading={scores.isLoading} error={scores.error}>
        <Table
          size="small"
          rowKey={(row) => text(row.trialId)}
          dataSource={rows}
          pagination={false}
          columns={[
            { title: "用例", dataIndex: "caseKey", width: 180 },
            {
              title: "状态",
              width: 120,
              render: (_value, row) => {
                if (!row.executionResultId) {
                  return <Tag>没有回答</Tag>;
                }
                if (!row.batchId || (staleBatches && waitingForScore(row, staleBatches))) {
                  return <Tag>{staleBatches ? "评分中" : "未评分"}</Tag>;
                }
                const status = text(row.status);
                return <Tag color={status === "PASSED" || status === "FAILED" ? "green" : "orange"}>{JUDGE_STATUS[status] ?? status}</Tag>;
              },
            },
            {
              title: "分数",
              dataIndex: "score",
              width: 90,
              render: (value) => (numberOrNull(value) === null ? "—" : formatMetric(numberOrNull(value))),
            },
            {
              title: "理由",
              render: (_value, row) => <SafeText value={row.reason ?? row.error ?? ""} />,
            },
          ]}
        />
      </QueryState>
    </Space>
  );
}

function waitingForScore(row: JsonRecord, staleBatches: Set<string>): boolean {
  if (!row.executionResultId) {
    return false;
  }
  const batchId = text(row.batchId);
  if (!batchId || staleBatches.has(batchId)) {
    return true;
  }
  return text(row.status) === "INCOMPLETE" && !row.reason && !row.error;
}

function RescorePanel({ projectId, token, runId }: PanelProps) {
  const queryClient = useQueryClient();
  const keyRef = useRef(idempotencyKey());
  const [executionId, setExecutionId] = useState("");
  const [evaluatorIds, setEvaluatorIds] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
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
        disabled={submitting || !executionId || evaluatorIds.length === 0}
        loading={submitting}
        onClick={async () => {
          setSubmitting(true);
          setError(null);
          try {
            const result = await api.rescore(token, projectId, runId, {
              executionResultId: executionId,
              evaluatorVersionIds: evaluatorIds,
            }, keyRef.current);
            setNotice(`已提交重新评分事件 ${text(result.eventId)}。刷新批次可看到新的 RESCORE 批次。`);
            await queryClient.invalidateQueries({ queryKey: ["batches", projectId, executionId] });
            keyRef.current = idempotencyKey();
          } catch (caught) {
            setError(errorPresentation(caught).detail);
          } finally {
            setSubmitting(false);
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
