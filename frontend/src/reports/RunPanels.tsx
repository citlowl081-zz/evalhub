import { useQuery } from "@tanstack/react-query";
import { Button, Modal, Table, Tag } from "antd";
import { useMemo, useState } from "react";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { asRecord, errorPresentation, formatMetric, idempotencyKey, numberOrNull, text } from "../lib/display";
import { describeMetric } from "../evaluators/catalog";
import { toast } from "../lib/toast";
import { PayloadView } from "../traces/PayloadView";
import { RetrievalView } from "../traces/RetrievalView";
import { judgeInputs, metricInputs, useRunReport, useRunTrials } from "./LaneReport";
import { buildMatrix, groupByKind, JUDGE_KEY, reasonText, type Cell } from "./matrix";
import { STATUS_WORD } from "./ReportFigures";
import { reasonPoints } from "./scoreView";
import type { ReportLane } from "./sections";

export const TRIAL_STATUS: Record<string, string> = {
  PENDING: "等待",
  RUNNING: "运行中",
  EXECUTED: "已执行",
  EVALUATING: "评分中",
  COMPLETED: "完成",
  COMPLETED_WITH_ERRORS: "有指标出错",
  INCOMPLETE: "评测不完整",
  TARGET_FAILED: "被测系统失败",
  PLATFORM_FAILED: "平台失败",
  CANCELLED: "已取消",
  TIMED_OUT: "超时",
};

const TRIAL_TONE: Record<string, string> = {
  COMPLETED: "green",
  INCOMPLETE: "orange",
  COMPLETED_WITH_ERRORS: "orange",
  TARGET_FAILED: "red",
  PLATFORM_FAILED: "red",
  TIMED_OUT: "red",
};

function statusTag(status: string) {
  if (!status) return <Tag>未评分</Tag>;
  const color = status === "PASSED" ? "green" : status === "FAILED" ? "red" : status.endsWith("ERROR") ? "orange" : "default";
  return <Tag color={color}>{STATUS_WORD[status] ?? status}</Tag>;
}

export function CasesPanel({
  projectId,
  token,
  runId,
  lane,
  active,
  judges,
  onOpenTrace,
}: {
  projectId: string;
  token: string;
  runId: string;
  lane: ReportLane;
  active: boolean;
  judges: JsonRecord[];
  onOpenTrace: (trialId: string) => void;
}) {
  const trials = useRunTrials(projectId, token, runId, active);
  const report = useRunReport(projectId, token, runId, lane, active);
  const matrix = useMemo(
    () => buildMatrix(lane, metricInputs(report.data), judgeInputs(judges)),
    [lane, report.data, judges],
  );
  const titles = useMemo(() => new Map(matrix.columns.map((item) => [item.key, item.title])), [matrix]);
  const samples = trials.data?.data ?? [];
  const cellsOf = (caseKey: string) => matrix.cells.filter((cell) => cell.caseKey === caseKey);

  return (
    <QueryState isLoading={trials.isLoading} error={trials.error} empty={samples.length === 0}>
      <Table
        size="middle"
        rowKey={(row) => text(row.id)}
        dataSource={samples}
        pagination={false}
        expandable={{
          expandRowByClick: true,
          expandedRowRender: (row) => (
            <CaseDetail
              projectId={projectId}
              token={token}
              cells={cellsOf(text(row.caseKey))}
              titles={titles}
              executionId={text(row.executionResultId)}
            />
          ),
        }}
        columns={[
          { title: "用例", dataIndex: "caseKey", render: (value) => <b>{text(value)}</b> },
          {
            title: "执行",
            dataIndex: "status",
            width: 130,
            render: (value) => <Tag color={TRIAL_TONE[text(value)]}>{TRIAL_STATUS[text(value)] ?? text(value)}</Tag>,
          },
          {
            title: "提示词评分",
            width: 120,
            render: (_value, row) => {
              const judge = cellsOf(text(row.caseKey)).find((cell) => cell.metricKey === JUDGE_KEY);
              if (!judge) return <span className="muted">未评分</span>;
              return judge.score === null ? statusTag(judge.status) : <b>{judge.score.toFixed(3)}</b>;
            },
          },
          {
            title: "指标",
            render: (_value, row) => {
              const cells = cellsOf(text(row.caseKey)).filter((cell) => cell.metricKey !== JUDGE_KEY);
              if (cells.length === 0) return <span className="muted">没有算出指标</span>;
              const passed = cells.filter((cell) => cell.status === "PASSED").length;
              const failed = cells.filter((cell) => cell.status === "FAILED").length;
              const empty = cells.filter((cell) => cell.score === null && cell.raw === null).length;
              return (
                <span className="case-counts">
                  <Tag color="green">通过 {passed}</Tag>
                  {failed > 0 ? <Tag color="red">未通过 {failed}</Tag> : null}
                  {empty > 0 ? <Tag>没有数值 {empty}</Tag> : null}
                </span>
              );
            },
          },
          {
            title: "",
            width: 100,
            render: (_value, row) => (
              <Button
                type="link"
                disabled={!row.executionResultId}
                onClick={(event) => {
                  event.stopPropagation();
                  onOpenTrace(text(row.id));
                }}
              >
                看 Trace
              </Button>
            ),
          },
        ]}
      />
    </QueryState>
  );
}

function CaseDetail({
  projectId,
  token,
  cells,
  titles,
  executionId,
}: {
  projectId: string;
  token: string;
  cells: Cell[];
  titles: Map<string, string>;
  executionId: string;
}) {
  const execution = useQuery({
    queryKey: ["execution", projectId, executionId],
    enabled: Boolean(executionId),
    queryFn: ({ signal }) => api.getExecution(token, projectId, executionId, signal),
  });
  const judge = cells.find((cell) => cell.metricKey === JUDGE_KEY);
  const metrics = cells.filter((cell) => cell.metricKey !== JUDGE_KEY);
  const groups = groupByKind(metrics, (cell) => describeMetric(cell.metricKey).kind);
  return (
    <div className="case-detail">
      {judge ? (
        <div className="case-judge">
          <span>提示词评分 {judge.score === null ? statusTag(judge.status) : <b>{judge.score.toFixed(3)}</b>}</span>
          <ol className="score-points">
            {reasonPoints(reasonText(judge.reason)).map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ol>
        </div>
      ) : null}
      {groups.map((group) => {
        const scored = group.items.filter((cell) => cell.score !== null || cell.raw !== null);
        const emptyGroups = new Map<string, string[]>();
        for (const cell of group.items) {
          if (cell.score !== null || cell.raw !== null) continue;
          const key = `${STATUS_WORD[cell.status] ?? "没有数值"}：${reasonText(cell.reason) || "没有返回原因"}`;
          emptyGroups.set(key, [...(emptyGroups.get(key) ?? []), titles.get(cell.metricKey) ?? cell.metricKey]);
        }
        return (
          <section key={group.kind} className="case-metric-group">
            <h3>{group.kind}</h3>
            {scored.length > 0 ? (
              <div className="case-metrics">
                {scored.map((cell) => (
                  <div key={cell.metricKey} className="case-metric">
                    <span>{titles.get(cell.metricKey) ?? cell.metricKey}</span>
                    <b>{cell.score !== null ? cell.score.toFixed(3) : cell.raw}</b>
                    {statusTag(cell.status)}
                    {cell.reason ? <small>{reasonText(cell.reason)}</small> : null}
                  </div>
                ))}
              </div>
            ) : null}
            {[...emptyGroups.entries()].map(([reason, names]) => (
              <p key={reason} className="muted">
                {names.join("、")} — {reason}
              </p>
            ))}
          </section>
        );
      })}
      {executionId ? (
        <div className="case-execution">
          <QueryState isLoading={execution.isLoading} error={execution.error}>
            <div className="case-io-grid">
              <PayloadView title="输入" tone="input" value={execution.data?.targetInput} />
              <PayloadView title="输出" tone="output" value={execution.data?.output} />
            </div>
            {Array.isArray(execution.data?.messages) && execution.data.messages.length > 0 ? (
              <PayloadView title="消息" tone="meta" value={execution.data.messages} />
            ) : null}
            {execution.data?.retrieval ? <RetrievalView retrieval={execution.data.retrieval} /> : null}
            {execution.data?.toolCallsCollected === true ||
            (Array.isArray(execution.data?.toolCalls) && execution.data.toolCalls.length > 0) ? (
              <PayloadView
                title="工具 / Skill 调用"
                tone="meta"
                value={Array.isArray(execution.data?.toolCalls) ? execution.data.toolCalls : []}
              />
            ) : null}
            {execution.data?.error ? (
              <PayloadView title="执行错误" tone="meta" value={execution.data.error} />
            ) : null}
          </QueryState>
        </div>
      ) : (
        <p className="muted">这个用例没有执行结果。</p>
      )}
    </div>
  );
}

export { DiagnosePanel } from "./DiagnosisReport";

export function RescoreButton({
  projectId,
  token,
  runId,
  lane,
  disabled,
  onSubmitted,
}: {
  projectId: string;
  token: string;
  runId: string;
  lane: ReportLane | null;
  disabled: boolean;
  onSubmitted: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const report = useRunReport(projectId, token, runId, lane ?? "AGENT");
  const standards = useQuery({
    queryKey: ["evaluation-standards", projectId],
    enabled: open,
    queryFn: ({ signal }) => api.listEvaluationStandards(token, projectId, signal),
  });
  const assistant = asRecord(report.data?.assistant);
  const model = text(assistant?.modelName);
  const standard = (standards.data ?? []).find((row) => text(row.caseType) === lane);
  const ready = assistant?.available === true && Boolean(standard);

  return (
    <>
      <Button disabled={disabled || !lane} onClick={() => setOpen(true)}>
        重新打分
      </Button>
      <Modal
        open={open}
        title="重新打分"
        okText="开始打分"
        cancelText="取消"
        confirmLoading={busy}
        okButtonProps={{ disabled: !ready }}
        onCancel={() => {
          setOpen(false);
        }}
        onOk={async () => {
          setBusy(true);
          try {
            await api.judgeScoreRun(token, projectId, runId, { standardId: null }, idempotencyKey());
            setOpen(false);
            onSubmitted();
          } catch (caught) {
            toast(errorPresentation(caught).detail, "bad");
          } finally {
            setBusy(false);
          }
        }}
      >
        <QueryState isLoading={standards.isLoading} error={standards.error}>
          <dl className="rescore-facts">
            <dt>打分模型</dt>
            <dd>{model || "这一类没有使用中的打分模型"}</dd>
            <dt>提示词</dt>
            <dd>{standard ? text(standard.name) : "提示词管理里没有这一类的提示词"}</dd>
          </dl>
          <p className="muted">
            给这次每个有回答的用例重新打分，并重算工具、终态和规则这些指标。只读已经保存的回答，不调用被测系统；旧分数保留，页面显示最新一次。
          </p>
          {numberOrNull(report.data?.judgeErrorRate) ? (
            <p className="muted">上一次打分出错率 {formatMetric(report.data?.judgeErrorRate)}。</p>
          ) : null}
        </QueryState>
      </Modal>
    </>
  );
}
