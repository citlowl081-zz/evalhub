import { useQuery } from "@tanstack/react-query";
import { Button, Tag } from "antd";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { CapabilityCharts } from "../components/CapabilityCharts";
import { EVALUATION_FLOWS, flowById, readTaskFlowId } from "../flows/evaluationFlows";
import { formatMetric, isActiveRun, numberOrNull, text } from "../lib/display";
import { overviewPulse } from "../overview/boardCharts";
import { projectPlatform } from "../projects/platform";
import { useSession } from "../session";

const STATUS_LABEL: Record<string, { label: string; color: string }> = {
  QUEUED: { label: "排队中", color: "default" },
  RUNNING: { label: "运行中", color: "processing" },
  COMPLETED: { label: "已完成", color: "success" },
  COMPLETED_WITH_ERRORS: { label: "评测不完整", color: "warning" },
  INCOMPLETE: { label: "未完成", color: "warning" },
  FAILED: { label: "失败", color: "error" },
  CANCELLED: { label: "已取消", color: "default" },
};

export function OverviewPage() {
  const { session } = useSession();
  const navigate = useNavigate();
  const token = session?.token ?? "";
  const projectId = session?.projectId ?? "";
  const platform = projectPlatform(session?.category);
  const board = useQuery({
    queryKey: ["run-board", projectId, "overview", platform],
    queryFn: ({ signal }) =>
      api.runBoard(token, projectId, { page: 1, pageSize: 30, order: "desc", lane: platform ?? undefined }, signal),
    refetchInterval: (state) =>
      (state.state.data?.data ?? []).some((row) => isActiveRun(row.status)) ? 5000 : false,
  });
  const rows = board.data?.data ?? [];
  const pulse = overviewPulse(board.data?.statusCounts, rows);
  const flow = flowById(EVALUATION_FLOWS, readTaskFlowId());
  const openRun = (runId: string) => {
    const row = rows.find((item) => text(item.id) === runId);
    navigate(row && !isActiveRun(row.status) ? `/reports/${runId}?tab=overview` : `/runs/${runId}`);
  };

  return (
    <div className="page overview-page">
      <div className="page-heading overview-heading">
        <div>
          <h1>项目总览</h1>
          <p>已保存的测评。没有分数的不画进图里，也不写成 0。</p>
        </div>
      </div>
      <div className="overview-board">
        <section className="panel overview-panel">
          <div className="panel-head">
            <h2>结果</h2>
            <Button type="link" onClick={() => navigate("/reports")}>
              报告
            </Button>
          </div>
          <div className="overview-pulse">
            <PulseTile label="测评" value={String(pulse.total)} />
            <PulseTile label="已完成" value={String(pulse.completed)} tone="good" />
            <PulseTile label="需要关注" value={String(pulse.attention)} tone={pulse.attention > 0 ? "warn" : undefined} />
            <PulseTile label="最近分数" value={pulse.latestScore === null ? "未评分" : formatMetric(pulse.latestScore)} tone={pulse.latestScore === null ? "empty" : undefined} />
          </div>
          {board.isLoading ? <p className="muted">正在读取</p> : null}
          {board.error ? <p className="trace-status bad">测评没有读到</p> : null}
          {board.isSuccess ? (
            <CapabilityCharts
              rows={rows}
              statusCounts={board.data?.statusCounts}
              laneCounts={board.data?.laneCounts}
              hideLanes={Boolean(platform)}
              onOpen={openRun}
            />
          ) : null}
        </section>
        <div className="overview-lower">
          <section className="panel overview-panel">
            <div className="panel-head">
              <h2>最近测评</h2>
              <Button type="link" onClick={() => navigate("/runs")}>
                全部
              </Button>
            </div>
            {board.isLoading ? <p className="muted">正在读取</p> : null}
            {board.error ? <p className="trace-status bad">测评没有读到</p> : null}
            {board.isSuccess && rows.length === 0 ? <p className="muted">还没有测评。</p> : null}
            {rows.length > 0 ? (
              <div className="overview-runs">
                {rows.slice(0, 8).map((row) => {
                  const status = STATUS_LABEL[text(row.status)];
                  const score = numberOrNull(row.averageScore);
                  return (
                    <button key={text(row.id)} type="button" className="overview-run" onClick={() => openRun(text(row.id))}>
                      <span className="pipeline-code">{text(row.pipelineCode) || "—"}</span>
                      <span className="overview-run-name">{text(row.name) || "未命名"}</span>
                      <Tag color={status?.color}>{status?.label ?? text(row.status)}</Tag>
                      <strong className={score === null ? "is-empty" : undefined}>{score === null ? "未评分" : formatMetric(score)}</strong>
                    </button>
                  );
                })}
              </div>
            ) : null}
          </section>
          <section className="panel overview-panel">
            <div className="panel-head">
              <h2>{platform === "AGENT" ? "测评流程" : "评测方式"}</h2>
              {platform === "AGENT" ? (
                <Button type="link" onClick={() => navigate("/traces")}>
                  完整轨迹
                </Button>
              ) : null}
            </div>
            {platform === "RAG" ? (
              <>
                <p className="overview-kicker">创建测评时选一种。没有公司测试集时，可以载入仓库里的未审核候选集，它不是黄金集。</p>
                <ol className="process-map">
                  <li>
                    <span>1</span>
                    <div>
                      <strong>只评检索</strong>
                      <small>看召回、精确率、MRR 和 nDCG。不评生成的回答。</small>
                    </div>
                  </li>
                  <li>
                    <span>2</span>
                    <div>
                      <strong>只评生成</strong>
                      <small>问题里已经带上上下文，只看回答。</small>
                    </div>
                  </li>
                  <li>
                    <span>3</span>
                    <div>
                      <strong>检索加生成</strong>
                      <small>先检索，再根据检索到的内容生成回答，两边都评。</small>
                    </div>
                  </li>
                </ol>
              </>
            ) : platform === "LLM" ? (
              <>
                <p className="overview-kicker">只看最终回答。没有检索指标，也没有工具轨迹。</p>
                <ol className="process-map">
                  <li>
                    <span>1</span>
                    <div>
                      <strong>准备问答</strong>
                      <small>数据集里是问题和参考答案。参考答案不会发给被测系统。</small>
                    </div>
                  </li>
                  <li>
                    <span>2</span>
                    <div>
                      <strong>调用被测模型</strong>
                      <small>记录实际回答。失败和没采集到的字段分开写。</small>
                    </div>
                  </li>
                  <li>
                    <span>3</span>
                    <div>
                      <strong>对照打分</strong>
                      <small>用这个项目正在使用的提示词和打分模型。没有分数不写成 0。</small>
                    </div>
                  </li>
                </ol>
              </>
            ) : (
              <>
                <p className="overview-kicker">{flow.name} · 流程示例，不是模型结果</p>
                <ol className="process-map">
                  {flow.steps.map((step, index) => (
                    <li key={step.id}>
                      <span>{index + 1}</span>
                      <div>
                        <strong>{step.name}</strong>
                        <small>{step.summary}</small>
                      </div>
                      {step.confirmBefore ? <em className="flow-gate">确认</em> : null}
                    </li>
                  ))}
                </ol>
              </>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

function PulseTile({ label, value, tone }: { label: string; value: string; tone?: "good" | "warn" | "empty" }) {
  return (
    <article className={tone ? `overview-tile ${tone}` : "overview-tile"}>
      <span>{label}</span>
      <strong>{value}</strong>
    </article>
  );
}
