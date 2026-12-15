import {ElectricTrace} from '../components/ElectricTrace';

import { useQuery } from "@tanstack/react-query";
import { Select, Tag } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { TraceExplorer } from "../components/TraceExplorer";
import { QueryState } from "../components/States";
import { EVALUATION_FLOWS, flowById, readTaskFlowId, traceFromFlow, writeTaskFlowId, type EvaluationFlow } from "../flows/evaluationFlows";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";

export function TracePage() { const {session}=useSession(); return session?.category==='电气'?<ElectricTrace key={session.projectId}/>:<GeneralTrace/>; }
function GeneralTrace() {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [runId, setRunId] = useState("");
  const [executionId, setExecutionId] = useState("");
  const [flowId, setFlowId] = useState(readTaskFlowId);
  const flows = useQuery({
    queryKey: ["task-flows", projectId],
    queryFn: ({ signal }) => api.listTaskFlows(token, projectId, signal),
  });
  const runs = useQuery({
    queryKey: ["runs", projectId, 1, ""],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 50 }, signal),
  });
  const available = normalizeFlows(flows.data?.data);
  const selectedRun = (runs.data?.data ?? []).find((item) => text(item.id) === runId);
  const runFlowId = text(asRecord(selectedRun?.spec)?.workflowId);
  const activeFlow = flowById(available, runFlowId || flowId);
  const trials = useQuery({
    queryKey: ["trials", projectId, runId, 1],
    enabled: Boolean(runId),
    queryFn: ({ signal }) => api.listTrials(token, projectId, runId, 1, signal),
  });
  const trace = useQuery({
    queryKey: ["agent-trace", projectId, runId, executionId],
    enabled: Boolean(runId && executionId),
    queryFn: ({ signal }) => api.agentTrace(token, projectId, runId, executionId, signal),
  });

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>轨迹</h1>
          <p>流程来自评测任务的配置。没有真实执行时，轨迹按这套流程展开。</p>
        </div>
        {executionId ? <Tag>真实执行</Tag> : <Tag>{activeFlow.name}</Tag>}
      </div>
      <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
        <Select
          style={{ width: 220 }}
          value={activeFlow.id}
          disabled={Boolean(runFlowId)}
          onChange={(value) => {
            writeTaskFlowId(value);
            setFlowId(value);
          }}
          options={available.map((item) => ({ value: item.id, label: item.name }))}
        />
        <Select
          style={{ width: 280 }}
          placeholder="选择真实评测任务"
          value={runId || undefined}
          onChange={(value) => {
            setRunId(value);
            setExecutionId("");
          }}
          options={(runs.data?.data ?? []).map((item) => ({
            value: text(item.id),
            label: text(asRecord(item.spec)?.name) || text(item.id),
          }))}
        />
        <Select
          style={{ width: 280 }}
          placeholder="选择 ExecutionResult"
          value={executionId || undefined}
          onChange={setExecutionId}
          options={(trials.data?.data ?? [])
            .filter((item) => item.executionResultId)
            .map((item) => ({
              value: text(item.executionResultId),
              label: `${text(item.caseKey)} #${text(item.trialIndex)}`,
            }))}
        />
      </div>
      <FlowStrip flow={activeFlow} />
      <QueryState isLoading={trace.isLoading} error={trace.error}>
        <TraceExplorer trace={executionId ? trace.data ?? null : traceFromFlow(activeFlow)} example={!executionId} />
      </QueryState>
    </div>
  );
}

function FlowStrip({ flow }: { flow: EvaluationFlow }) {
  return (
    <div className="flow-strip">
      {flow.steps.map((step, index) => (
        <div key={step.id} className="flow-step">
          {step.confirmBefore ? <span className="flow-gate">确认</span> : null}
          <span>{index + 1}. {step.name}</span>
        </div>
      ))}
    </div>
  );
}

function normalizeFlows(value: unknown): EvaluationFlow[] {
  if (!Array.isArray(value) || value.length === 0) {
    return EVALUATION_FLOWS;
  }
  return value.map((item) => {
    const row = asRecord(item);
    const fallback = flowById(EVALUATION_FLOWS, text(row?.id));
    const steps = Array.isArray(row?.steps) ? row.steps : [];
    if (!row || steps.length === 0) {
      return fallback;
    }
    return {
      ...fallback,
      id: text(row.id) || fallback.id,
      name: text(row.name) || fallback.name,
      source: text(row.source) || fallback.source,
      summary: text(row.summary) || fallback.summary,
      steps: steps.map((step) => {
        const current = asRecord(step);
        const known = fallback.steps.find((item) => item.id === text(current?.id));
        return {
          id: text(current?.id),
          name: text(current?.name),
          skill: text(current?.skill),
          kind: text(current?.kind) === "llm" ? "llm" as const : "tool" as const,
          usesModel: Boolean(current?.usesModel),
          usesExternal: Boolean(current?.usesExternal),
          confirmBefore: Boolean(current?.confirmBefore),
          summary: known?.summary || text(current?.name),
        };
      }),
    };
  });
}
