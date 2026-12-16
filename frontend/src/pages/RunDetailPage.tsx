import { useQuery } from "@tanstack/react-query";
import { Button, Select, Space, Tabs } from "antd";
import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { LaneReport, useRunTrials } from "../reports/LaneReport";
import { RunProgress } from "../reports/RunProgress";
import { CasesPanel, DiagnosePanel, RescoreButton } from "../reports/RunPanels";
import type { ReportLane } from "../reports/sections";
import { TraceExplorer } from "../components/TraceExplorer";
import { TraceRecordView } from "../traces/TraceRecordView";
import { chainSteps, evaluationTitle, sampleChoice, sampleLabel } from "../traces/runTrace";
import { asRecord, isActiveRun, numberOrNull, text } from "../lib/display";
import { useSession } from "../session";

const DETAIL_TABS = ["overview", "cases", "trace", "diagnose"];
const OLD_TABS: Record<string, string> = {
  report: "overview",
  rag: "overview",
  agent: "overview",
  judge: "cases",
  trials: "cases",
  stability: "diagnose",
  failures: "diagnose",
  rescore: "overview",
};

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab") ?? "";
  const requestedTab = OLD_TABS[requested] ?? requested;
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [pickedTrial, setPickedTrial] = useState("");
  const [staleBatches, setStaleBatches] = useState<Set<string> | null>(null);
  const [submittedAt, setSubmittedAt] = useState(0);
  const run = useQuery({
    queryKey: ["run", projectId, runId],
    queryFn: ({ signal }) => api.getRun(token, projectId, runId, signal),
  });
  const progress = useQuery({
    queryKey: ["progress", projectId, runId],
    queryFn: ({ signal }) => api.progress(token, projectId, runId, signal),
    refetchInterval: (query) => (isActiveRun(query.state.data?.status) ? 3000 : false),
  });
  const listed = useQuery({
    queryKey: ["run-board", projectId, "code", runId],
    queryFn: ({ signal }) => api.runBoard(token, projectId, { page: 1, pageSize: 20, q: runId }, signal),
  });
  const active = isActiveRun(progress.data?.status);
  const judges = useQuery({
    queryKey: ["judge-scores", projectId, runId],
    queryFn: ({ signal }) => api.listJudgeScores(token, projectId, runId, signal),
    refetchInterval: (query) => {
      if (active) return 3000;
      if (!staleBatches || Date.now() - submittedAt > 180000) return false;
      const rows = query.state.data?.data ?? [];
      return rows.some((row) => waitingForScore(row, staleBatches)) ? 3000 : false;
    },
  });
  const trials = useRunTrials(projectId, token, runId, active);
  const pipelineCode = text(
    (listed.data?.data ?? []).find((row) => text(row.id) === runId)?.pipelineCode,
  );
  const lane = reportLane(text(progress.data?.lane));
  const agent = lane === "AGENT";
  const explicitTab = DETAIL_TABS.includes(requestedTab) ? requestedTab : null;
  const tab = explicitTab ?? (agent ? "trace" : "overview");
  const title = run.isLoading ? "测评" : [pipelineCode, evaluationTitle(run.data)].filter(Boolean).join(" · ");
  const judgeRows = judges.data?.data ?? [];
  const rescoring = staleBatches !== null && judgeRows.some((row) => waitingForScore(row, staleBatches));
  const openTrace = (trialId: string) => {
    setPickedTrial(trialId);
    setParams({ tab: "trace" }, { replace: true });
  };
  const openCase = (caseKey: string) => {
    const trial = (trials.data?.data ?? []).find((row) => text(row.caseKey) === caseKey);
    if (trial) openTrace(text(trial.id));
  };

  return (
    <div className="page run-detail">
      <div className="page-heading">
        <div>
          <h1>{title}</h1>
          <p>
            {active
              ? "这条测评还在跑，页面会自己更新。"
              : agent
                ? "Agent 测评以 Trace 为主。概览里点任意一格，也能打开那个用例的全链路。"
                : "缺少数据、不适用和出错都不会画成 0 分。"}
          </p>
        </div>
        <Space>
          <RescoreButton
            projectId={projectId}
            token={token}
            runId={runId}
            lane={lane}
            disabled={active || rescoring}
            onSubmitted={() => {
              setStaleBatches(new Set(judgeRows.map((row) => text(row.batchId)).filter(Boolean)));
              setSubmittedAt(Date.now());
              void judges.refetch();
            }}
          />
          {active ? (
            <Button danger onClick={() => api.cancelRun(token, projectId, runId)}>
              取消未完成任务
            </Button>
          ) : null}
        </Space>
      </div>
      {rescoring ? <p className="muted">正在重新打分，分数出来后页面会自己更新。</p> : null}
      {progress.isSuccess || progress.isError ? (
        <Tabs
          activeKey={tab}
          onChange={(key) => setParams({ tab: key }, { replace: true })}
          items={[
            {
              key: "overview",
              label: "概览",
              children: lane ? (
                <LaneReport
                  projectId={projectId}
                  token={token}
                  runId={runId}
                  lane={lane}
                  active={active}
                  judges={judgeRows}
                  onOpenCase={openCase}
                />
              ) : (
                <p className="muted">这条运行没有归到 RAG、通用 LLM 或 Agent。</p>
              ),
            },
            {
              key: "cases",
              label: "用例",
              children: lane ? (
                <CasesPanel
                  projectId={projectId}
                  token={token}
                  runId={runId}
                  lane={lane}
                  active={active}
                  judges={judgeRows}
                  onOpenTrace={openTrace}
                />
              ) : null,
            },
            {
              key: "trace",
              label: "Trace",
              children: (
                <TracePanel
                  projectId={projectId}
                  token={token}
                  runId={runId}
                  agent={agent}
                  active={active}
                  progress={progress.data}
                  pickedId={pickedTrial}
                  onPick={setPickedTrial}
                />
              ),
            },
            {
              key: "diagnose",
              label: "诊断",
              children: <DiagnosePanel projectId={projectId} token={token} runId={runId} />,
            },
          ]}
        />
      ) : null}
    </div>
  );
}

function reportLane(value: string): ReportLane | null {
  return value === "AGENT" || value === "RAG" || value === "LLM" ? value : null;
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

function WaitingTrace({
  active,
  progress,
  sampleName,
}: {
  active: boolean;
  progress?: JsonRecord;
  sampleName: string;
}) {
  const count = (key: string) => {
    const numeric = numberOrNull(progress?.[key]);
    return numeric === null ? "—" : String(numeric);
  };
  return (
    <section className="trace-waiting">
      <h2>{active ? "这条测评还在跑" : "这个样本没有 Trace"}</h2>
      <p>
        {active
          ? `样本「${sampleName}」还没有执行结果。跑完后这里会打开保存下来的全链路，页面会自己更新。`
          : `样本「${sampleName}」没有执行结果，没有可展示的全链路。`}
      </p>
      <div className="trace-waiting-counts">
        <span>{`Trial ${count("totalTrials")}`}</span>
        <span>{`完成 ${count("completed")}`}</span>
        <span>{`运行中 ${count("running")}`}</span>
        <span>{`等待 ${count("pending")}`}</span>
        <span>{`失败 ${count("failed")}`}</span>
        <span>{`不完整 ${count("incomplete")}`}</span>
      </div>
    </section>
  );
}

function TracePanel({
  projectId,
  token,
  runId,
  agent,
  active,
  progress,
  pickedId,
  onPick,
}: {
  projectId: string;
  token: string;
  runId: string;
  agent: boolean;
  active: boolean;
  progress?: JsonRecord;
  pickedId: string;
  onPick: (trialId: string) => void;
}) {
  const trials = useRunTrials(projectId, token, runId, active);
  const samples = trials.data?.data ?? [];
  const selected = sampleChoice(samples, pickedId);
  const executionId = text(selected?.executionResultId);
  const catalog = useQuery({
    queryKey: ["trace-records", projectId, runId, "run"],
    enabled: agent,
    refetchInterval: active ? 3000 : false,
    queryFn: ({ signal }) =>
      api.listTraceRecords(token, projectId, { page: 1, pageSize: 100, q: runId }, signal),
  });
  const traceId = text(
    (catalog.data?.data ?? []).find(
      (item) => text(item.runId) === runId && text(item.executionResultId) === executionId,
    )?.id,
  );
  const record = useQuery({
    queryKey: ["trace-record", projectId, traceId],
    enabled: agent && Boolean(traceId),
    refetchInterval: active && traceId ? 3000 : false,
    queryFn: ({ signal }) => api.getTraceRecord(token, projectId, traceId, signal),
  });
  const [typeFilter, setTypeFilter] = useState("");
  const [errorsOnly, setErrorsOnly] = useState(false);
  const trace = useQuery({
    queryKey: ["agent-trace", projectId, runId, executionId],
    enabled: !agent && Boolean(executionId),
    queryFn: ({ signal }) => api.agentTrace(token, projectId, runId, executionId, signal),
  });
  const steps = chainSteps(record.data);
  const listed = samples.length;
  const total = trials.data?.pagination.total ?? listed;
  return (
    <div className="trace-panel">
      <div className="sample-bar">
        <label htmlFor="sample-choice">样本</label>
        <Select
          id="sample-choice"
          style={{ minWidth: 280 }}
          placeholder={trials.isLoading ? "正在读取样本" : "没有样本"}
          loading={trials.isLoading}
          value={text(selected?.id) || undefined}
          onChange={onPick}
          options={samples.map((item) => ({
            value: text(item.id),
            label: sampleLabel(item, samples),
          }))}
        />
        {total > listed ? <span className="muted">只列出前 {listed} 条</span> : null}
      </div>
      {agent ? (
        <QueryState
          isLoading={trials.isLoading || catalog.isLoading || record.isLoading}
          error={trials.error ?? catalog.error ?? record.error}
        >
          {!selected ? <p className="muted">这次测评还没有样本。</p> : null}
          {selected && !executionId ? (
            active ? (
              <RunProgress progress={progress} samples={samples} selectedId={text(selected.id)} onPick={onPick} />
            ) : (
              <WaitingTrace active={false} progress={progress} sampleName={sampleLabel(selected, samples)} />
            )
          ) : null}
          {selected && executionId && !catalog.isLoading && !traceId ? (
            <p className="muted">这个样本没有保存 Trace。页面不会根据回答补造轨迹。</p>
          ) : null}
          {steps.length > 0 ? (
            <div className="trace-chain" aria-label="全链路">
              {steps.map((step, index) => (
                <span key={`${step.id}-${index}`} className="trace-chain-item">
                  {index > 0 ? <span className="trace-chain-arrow">→</span> : null}
                  <span className={step.status === "ERROR" ? "trace-chain-step bad" : "trace-chain-step"}>
                    <em>{index + 1}</em>
                    {step.name}
                  </span>
                </span>
              ))}
            </div>
          ) : null}
          {record.data ? <TraceRecordView record={record.data} startExpanded /> : null}
        </QueryState>
      ) : (
        <>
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
          <QueryState isLoading={trace.isLoading || trials.isLoading} error={trace.error ?? trials.error}>
            {selected && !executionId ? <p className="muted">这个样本还没有执行结果。</p> : null}
            <TraceExplorer trace={filterTrace(trace.data ?? null, typeFilter, errorsOnly)} />
          </QueryState>
        </>
      )}
    </div>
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
