import { PlayCircleOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Button, Tag } from "antd";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { CapabilityCharts } from "../components/CapabilityCharts";
import {
  errorPresentation,
  formatMetric,
  idempotencyKey,
  isActiveRun,
  numberOrNull,
  text,
} from "../lib/display";
import { overviewPulse } from "../overview/boardCharts";
import { platformCreateLabel, projectPlatform } from "../projects/platform";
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
  const createPath = platform ? `/runs?create=1&module=${platform}` : "/runs?create=1";
  const createLabel = platformCreateLabel(platform);
  const board = useQuery({
    queryKey: ["run-board", projectId, "overview", platform],
    queryFn: ({ signal }) =>
      api.runBoard(token, projectId, { page: 1, pageSize: 30, order: "desc", lane: platform ?? undefined }, signal),
    refetchInterval: (state) =>
      (state.state.data?.data ?? []).some((row) => isActiveRun(row.status)) ? 5000 : false,
  });
  const runs = useQuery({
    queryKey: ["overview-runs", projectId],
    queryFn: ({ signal }) => api.listRuns(token, projectId, { page: 1, pageSize: 1 }, signal),
  });
  const [goldenPathBusy, setGoldenPathBusy] = useState(false);
  const [goldenPathError, setGoldenPathError] = useState<string | null>(null);
  const goldenPathLock = useRef(false);
  const activeProjectId = useRef(projectId);
  const mounted = useRef(true);
  const pendingGoldenPath = useRef<{
    benchmarkVersionId: string;
    targetVersionId: string;
    idempotencyKey: string;
  } | null>(null);
  activeProjectId.current = projectId;
  useEffect(() => {
    goldenPathLock.current = false;
    pendingGoldenPath.current = null;
    setGoldenPathBusy(false);
    setGoldenPathError(null);
  }, [projectId]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const showGoldenPath =
    platform !== "RAG" &&
    platform !== "LLM" &&
    runs.isSuccess &&
    runs.data.pagination.total === 0;
  const rows = board.data?.data ?? [];
  const pulse = overviewPulse(board.data?.statusCounts, rows);
  const openRun = (runId: string) => navigate(`/runs/${runId}`);

  return (
    <div className="page overview-page">
      <div className="page-heading overview-heading">
        <div>
          <h1>项目总览</h1>
          <p>已保存的测评。没有分数的不画进图里，也不写成 0。</p>
        </div>
        <div className="overview-actions">
          <Button type="primary" size="large" onClick={() => navigate(createPath)}>
            {createLabel}
          </Button>
          {showGoldenPath ? (
            <div className="golden-path-entry" aria-busy={goldenPathBusy}>
              <Button
                size="large"
                icon={<PlayCircleOutlined />}
                loading={goldenPathBusy}
                disabled={goldenPathBusy}
                onClick={async () => {
                  if (goldenPathLock.current) {
                    return;
                  }
                  const requestProjectId = projectId;
                  const currentProject = () =>
                    mounted.current && activeProjectId.current === requestProjectId;
                  goldenPathLock.current = true;
                  setGoldenPathBusy(true);
                  setGoldenPathError(null);
                  try {
                    let pending = pendingGoldenPath.current;
                    if (!pending) {
                      const bootstrap = await api.bootstrap(token, projectId, "agent_demo");
                      const benchmarkVersionId = text(bootstrap.benchmarkVersionId);
                      const targetVersionId = text(bootstrap.targetVersionId);
                      if (!benchmarkVersionId || !targetVersionId) {
                        throw new Error("确定性 Agent 示例缺少冻结版本标识");
                      }
                      if (!currentProject()) {
                        return;
                      }
                      pending = {
                        benchmarkVersionId,
                        targetVersionId,
                        idempotencyKey: idempotencyKey(),
                      };
                      pendingGoldenPath.current = pending;
                    }
                    if (!currentProject()) {
                      return;
                    }
                    const created = await api.createRun(
                      token,
                      projectId,
                      {
                        name: "确定性 Agent Golden Path",
                        benchmarkVersionId: pending.benchmarkVersionId,
                        targetVersionId: pending.targetVersionId,
                        maxConcurrency: 2,
                        timeoutSeconds: 30,
                        maxAttempts: 1,
                        evaluatorMaxAttempts: 1,
                        seed: 42,
                      },
                      pending.idempotencyKey,
                    );
                    if (!currentProject()) {
                      return;
                    }
                    pendingGoldenPath.current = null;
                    navigate(`/runs/${text(created.id)}?tab=agent`);
                  } catch (caught) {
                    if (!currentProject()) {
                      return;
                    }
                    const presentation = errorPresentation(caught);
                    setGoldenPathError(
                      presentation.title === "请求失败"
                        ? presentation.detail
                        : `${presentation.title}：${presentation.detail}`,
                    );
                  } finally {
                    if (currentProject()) {
                      goldenPathLock.current = false;
                      setGoldenPathBusy(false);
                    }
                  }
                }}
              >
                运行确定性 Agent 示例
              </Button>
              <span className="golden-path-note">
                DEMO / DETERMINISTIC_TEST_DOUBLE · 非真实模型 · 非公司黄金集
              </span>
              {goldenPathError ? (
                <span className="golden-path-error" role="alert">
                  {goldenPathError}
                </span>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
      <div className="overview-board">
        <section className="panel overview-panel">
          <div className="panel-head">
            <h2>结果</h2>
            <Button type="link" onClick={() => navigate("/runs")}>
              全部测评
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
                      <span className="overview-run-name">
                        {text(row.canonicalName) || text(row.displayName) || text(row.name) || "未命名"}
                      </span>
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
                <Button type="link" onClick={() => navigate("/trace-records")}>
                  Trace 记录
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
                <p className="overview-kicker">
                  {platform === "AGENT"
                    ? "样本、隔离执行和终态验证分开看，不把一段文字当成全部结果。"
                    : "这个项目还没有设置评测类型。可从右上角切换已分类项目，或新建项目。"}
                </p>
                {platform === "AGENT" ? (
                  <ol className="process-map">
                    <li>
                      <span>1</span>
                      <div>
                        <strong>准备样本</strong>
                        <small>保存用户目标、初始环境、预期终态、工具和约束；参考轨迹只作补充。</small>
                      </div>
                    </li>
                    <li>
                      <span>2</span>
                      <div>
                        <strong>隔离执行</strong>
                        <small>在隔离的 Mock 或测试环境里运行，记录回答、工具调用和步骤。</small>
                      </div>
                    </li>
                    <li>
                      <span>3</span>
                      <div>
                        <strong>验证终态</strong>
                        <small>按业务终态、关键规则和必要目标评分；缺失证据不写成 0 分。</small>
                      </div>
                    </li>
                  </ol>
                ) : null}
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
