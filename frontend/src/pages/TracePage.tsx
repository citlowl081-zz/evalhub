import { useQuery } from "@tanstack/react-query";
import { Select, Tag } from "antd";
import { useState } from "react";
import { api } from "../api/client";
import { TraceExplorer } from "../components/TraceExplorer";
import { QueryState } from "../components/States";
import { asRecord, text } from "../lib/display";
import { useSession } from "../session";

export function TracePage() {
  const { session } = useSession();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const [runId, setRunId] = useState("");
  const [executionId, setExecutionId] = useState("");
  const runs = useQuery({
    queryKey: ["runs", projectId, 1, ""],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 50 }, signal),
  });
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
          <h1>Agent Trace Explorer</h1>
          <p>左侧是执行树，中间是时间轴，下方是当前节点和状态差异。</p>
        </div>
        {executionId ? <Tag>真实执行</Tag> : <Tag>示例轨迹</Tag>}
      </div>
      <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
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
      <QueryState isLoading={trace.isLoading} error={trace.error}>
        <TraceExplorer trace={executionId ? trace.data ?? null : null} sampleWhenEmpty={!executionId} />
      </QueryState>
    </div>
  );
}
