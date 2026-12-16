import { DownloadOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Space, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { api, type JsonRecord } from "../api/client";
import { QueryState } from "../components/States";
import { asRecord, formatMetric, numberOrNull, text } from "../lib/display";

const VERDICT_TONE: Record<string, "success" | "info" | "warning" | "error"> = {
  HEALTHY: "success",
  IMPROVED: "success",
  UNCHANGED: "info",
  RUNNING: "info",
  ATTENTION: "warning",
  MIXED: "warning",
  INSUFFICIENT_EVIDENCE: "warning",
  INCOMPLETE: "warning",
  INCOMPARABLE: "warning",
  REGRESSED: "error",
};

const METRIC_STATUS: Record<string, { label: string; color: string }> = {
  SCORED: { label: "有效", color: "success" },
  PARTIAL: { label: "部分有效", color: "warning" },
  NOT_APPLICABLE: { label: "不适用", color: "default" },
  DATA_MISSING: { label: "缺少数据", color: "warning" },
  ERROR: { label: "出错", color: "error" },
  NO_RESULT: { label: "没有结果", color: "default" },
};

const CHANGE: Record<string, { label: string; color: string }> = {
  IMPROVED: { label: "改善", color: "success" },
  REGRESSED: { label: "回归", color: "error" },
  UNCHANGED: { label: "不变", color: "default" },
  MISSING: { label: "缺数据", color: "warning" },
  NOT_COMPARABLE: { label: "不可比", color: "warning" },
};

const PRIORITY_COLOR: Record<string, string> = {
  HIGH: "red",
  MEDIUM: "orange",
  LOW: "blue",
  INFO: "default",
};

export function DiagnosePanel({
  projectId,
  token,
  runId,
  active = false,
  baselineRunId = "",
}: {
  projectId: string;
  token: string;
  runId: string;
  active?: boolean;
  baselineRunId?: string;
}) {
  const diagnosis = useQuery({
    queryKey: ["diagnosis", projectId, runId, baselineRunId],
    queryFn: ({ signal }) =>
      api.runDiagnosis(token, projectId, runId, baselineRunId || undefined, signal),
    refetchInterval: active ? 3000 : false,
  });
  return (
    <QueryState isLoading={diagnosis.isLoading} error={diagnosis.error}>
      {diagnosis.data ? <DiagnosisBody data={diagnosis.data} runId={runId} /> : null}
    </QueryState>
  );
}

function DiagnosisBody({ data, runId }: { data: JsonRecord; runId: string }) {
  const run = asRecord(data.run) ?? {};
  const verdict = asRecord(data.verdict) ?? {};
  const comparison = asRecord(data.comparison);
  const completeness = asRecord(data.completeness) ?? {};
  const stability = asRecord(data.stability) ?? {};
  const metrics = rowsOf(data.metrics);
  const findings = rowsOf(data.findings);
  const failureGroups = rowsOf(data.failureGroups);
  const resources = rowsOf(data.resources);
  const recommendations = rowsOf(data.recommendations);
  const limitations = Array.isArray(data.limitations) ? data.limitations.map(text).filter(Boolean) : [];
  const status = text(verdict.status);
  const tone = VERDICT_TONE[status] ?? "info";
  const traceCoverage = numberOrNull(completeness.traceCoverage);

  return (
    <div className="diagnosis-report">
      <section className="report-card diagnosis-summary">
        <header className="diagnosis-head">
          <div>
            <h2>完整诊断</h2>
            <p className="muted">
              {text(run.displayName) || text(run.canonicalName) || runId}
              {comparison ? " · 已与基线运行对比" : " · 单运行诊断"}
            </p>
          </div>
          <Space wrap>
            <Button
              icon={<DownloadOutlined />}
              onClick={() =>
                downloadText(
                  `${fileName(run, runId)}-diagnosis.json`,
                  JSON.stringify(data, null, 2),
                  "application/json",
                )
              }
            >
              导出 JSON
            </Button>
            <Button
              icon={<DownloadOutlined />}
              onClick={() =>
                downloadText(
                  `${fileName(run, runId)}-diagnosis.md`,
                  text(data.markdown),
                  "text/markdown",
                )
              }
            >
              导出 Markdown
            </Button>
          </Space>
        </header>
        <Alert
          type={tone}
          showIcon
          message={text(verdict.label) || "诊断结果"}
          description={text(verdict.summary) || "当前没有诊断结论。"}
        />
        {Array.isArray(verdict.reasons) && verdict.reasons.length > 0 ? (
          <div className="diagnosis-tags">
            {verdict.reasons.map(text).map((reason) => (
              <Tag key={reason} color="warning">
                {reason}
              </Tag>
            ))}
          </div>
        ) : null}
        <div className="diagnosis-facts">
          <Fact label="完成用例" value={`${text(completeness.completedTrials) || "0"}/${text(completeness.totalTrials) || "0"}`} />
          <Fact label="执行结果" value={text(completeness.withExecution) || "0"} />
          <Fact
            label="Trace"
            value={`${text(completeness.withTrace) || "0"}${
              traceCoverage === null ? "" : ` · ${(traceCoverage * 100).toFixed(0)}%`
            }`}
          />
          <Fact label="Span" value={text(completeness.spanCount) || "0"} />
          <Fact label="评测覆盖" value={formatMetric(completeness.evaluationCoverage)} />
        </div>
        {Array.isArray(completeness.issues) && completeness.issues.length > 0 ? (
          <div className="diagnosis-tags">
            {completeness.issues.map(text).map((issue) => (
              <Tag key={issue} color="warning">
                {issue}
              </Tag>
            ))}
          </div>
        ) : null}
      </section>

      <section className="report-card">
        <header>
          <h2>主要发现</h2>
        </header>
        {findings.length === 0 ? (
          <p className="muted">没有需要列出的发现。</p>
        ) : (
          <div className="diagnosis-findings">
            {findings.map((finding) => (
              <div key={`${text(finding.title)}-${text(finding.detail)}`} className="diagnosis-finding">
                <Tag color={PRIORITY_COLOR[text(finding.priority)] ?? "default"}>
                  {text(finding.priority) || "INFO"}
                </Tag>
                <div>
                  <strong>{text(finding.title)}</strong>
                  <p>{text(finding.detail)}</p>
                  {Array.isArray(finding.evidence) && finding.evidence.length > 0 ? (
                    <small className="muted">{finding.evidence.map(text).join(" · ")}</small>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <DiagnosisMetrics rows={metrics} />
      <DiagnosisFailures groups={failureGroups} />

      <div className="diagnosis-two-column">
        <section className="report-card">
          <header>
            <h2>稳定性</h2>
          </header>
          {stability.evidenceSufficient === true ? (
            <div className="kpi-grid diagnosis-kpis">
              <Fact label="pass@k" value={formatMetric(stability.passAtK)} />
              <Fact label="pass^k" value={formatMetric(stability.passHatK)} />
              <Fact label="有效试验" value={text(stability.validTrials) || "0"} />
            </div>
          ) : (
            <p>{text(stability.reason) || "目前没有足够的稳定性数据。"}</p>
          )}
        </section>
        <section className="report-card">
          <header>
            <h2>性能与资源</h2>
          </header>
          <dl className="diagnosis-resources">
            {resources.map((resource) => (
              <div key={text(resource.key)}>
                <dt>{text(resource.title)}</dt>
                <dd>
                  {resource.collected === true
                    ? formatResource(resource.value, resource.unit)
                    : "未采集"}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      </div>

      <section className="report-card">
        <header>
          <h2>建议</h2>
        </header>
        <ol className="diagnosis-actions">
          {recommendations.map((item) => (
            <li key={`${text(item.action)}-${text(item.reason)}`}>
              <Tag color={PRIORITY_COLOR[text(item.priority)] ?? "default"}>
                {text(item.priority) || "LOW"}
              </Tag>
              <span>
                <strong>{text(item.action)}</strong>
                <small>{text(item.reason)}</small>
              </span>
            </li>
          ))}
        </ol>
      </section>

      <section className="report-card">
        <header>
          <h2>限制与未验证项</h2>
        </header>
        <ul className="diagnosis-limitations">
          {limitations.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function DiagnosisMetrics({ rows }: { rows: JsonRecord[] }) {
  const columns: ColumnsType<JsonRecord> = [
    {
      title: "指标",
      render: (_value, row) => (
        <div>
          <strong>{text(row.title)}</strong>
          <div className="muted">
            {text(row.metricKey)} · {text(row.direction) === "LOWER_IS_BETTER" ? "越低越好" : "越高越好"}
          </div>
        </div>
      ),
    },
    {
      title: "数值",
      width: 120,
      render: (_value, row) => formatMetricValue(row.value, row.unit, row.status),
    },
    {
      title: "状态",
      width: 110,
      render: (_value, row) => {
        const item = METRIC_STATUS[text(row.status)];
        return <Tag color={item?.color}>{item?.label ?? text(row.status)}</Tag>;
      },
    },
    {
      title: "样本计数",
      width: 190,
      render: (_value, row) =>
        row.scope === "DOMAIN"
          ? `有效 ${text(row.validCount) || "0"} · 不适用 ${text(row.notApplicableCount) || "0"} · 缺失 ${text(row.dataMissingCount) || "0"}`
          : "运行级指标",
    },
    {
      title: "相对基线",
      width: 120,
      render: (_value, row) => {
        const change = CHANGE[text(row.baselineChange)];
        if (!change) {
          return <span className="muted">—</span>;
        }
        return (
          <span>
            <Tag color={change.color}>{change.label}</Tag>
            {numberOrNull(row.baselineDelta) !== null ? (
              <small>{numberOrNull(row.baselineDelta)! >= 0 ? "+" : ""}{numberOrNull(row.baselineDelta)!.toFixed(3)}</small>
            ) : null}
          </span>
        );
      },
    },
  ];
  return (
    <section className="report-card">
      <header>
        <h2>指标诊断</h2>
      </header>
      {rows.length === 0 ? (
        <p className="muted">这次还没有指标结果。</p>
      ) : (
        <Table
          size="small"
          rowKey={(row) => text(row.metricKey)}
          pagination={false}
          scroll={{ x: 760 }}
          dataSource={rows}
          columns={columns}
        />
      )}
    </section>
  );
}

function DiagnosisFailures({ groups }: { groups: JsonRecord[] }) {
  return (
    <section className="report-card">
      <header>
        <h2>失败与证据</h2>
      </header>
      {groups.length === 0 ? (
        <p>没有需要归因的失败。</p>
      ) : (
        <div className="diagnosis-failures">
          {groups.map((group) => {
            const cases = Array.isArray(group.caseKeys) ? group.caseKeys.map(text) : [];
            const recommendations = Array.isArray(group.recommendations)
              ? group.recommendations.map(text)
              : [];
            return (
              <div key={text(group.category)} className="diagnosis-failure">
                <div className="diagnosis-failure-head">
                  <strong>{text(group.label) || text(group.category)}</strong>
                  <Tag color={group.severity === "WARNING" ? "orange" : "red"}>
                    {text(group.count)} 个用例
                  </Tag>
                  <Tag>{group.evidenceSufficiency === "SUFFICIENT" ? "证据充分" : "证据不足"}</Tag>
                </div>
                <p>{text(group.reason) || "已保存可复核证据。"}</p>
                {cases.length > 0 ? (
                  <small className="muted">用例：{cases.join("、")}</small>
                ) : null}
                {recommendations.map((item) => (
                  <p key={item} className="diagnosis-failure-action">{item}</p>
                ))}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="report-fact">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function rowsOf(value: unknown): JsonRecord[] {
  return (Array.isArray(value) ? value : [])
    .map(asRecord)
    .filter((item): item is JsonRecord => item !== null);
}

function formatResource(value: unknown, unit: unknown): string {
  const number = numberOrNull(value);
  if (number === null) {
    return "未采集";
  }
  const suffix = text(unit);
  if (suffix === "ms" || suffix === "Token") {
    return `${Math.round(number)} ${suffix}`;
  }
  if (suffix === "秒") {
    return `${number.toFixed(1)} 秒`;
  }
  return formatMetric(number);
}

function formatMetricValue(value: unknown, unit: unknown, status: unknown): string {
  const number = numberOrNull(value);
  if (number === null) {
    return text(status) === "NOT_APPLICABLE" ? "不适用" : "—";
  }
  const suffix = text(unit);
  if (suffix === "ms") {
    return `${Math.round(number)} ms`;
  }
  if (suffix === "Token" || suffix === "次" || suffix === "步") {
    return `${Math.round(number)} ${suffix}`;
  }
  return formatMetric(number);
}

function fileName(run: JsonRecord, runId: string): string {
  return text(run.pipelineCode) || runId.slice(0, 8) || "run";
}

function downloadText(name: string, content: string, type: string): void {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}
