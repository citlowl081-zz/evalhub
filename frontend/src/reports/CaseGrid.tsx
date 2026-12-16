import { Segmented, Select } from "antd";
import { useMemo, useState } from "react";
import { scoreColor } from "../charts/theme";
import {
  caseRows,
  gridColumns,
  groupByKind,
  isFullScore,
  JUDGE_KEY,
  reasonText,
  type Cell,
  type CaseSort,
  type Matrix,
  type MetricSummary,
} from "./matrix";
import { STATUS_WORD } from "./ReportFigures";

const SORTS: { value: CaseSort; label: string }[] = [
  { value: "issues", label: "问题多的在前" },
  { value: "judge", label: "提示词评分低的在前" },
  { value: "name", label: "按用例名" },
];

const EMPTY_WORD: Record<string, string> = {
  NOT_APPLICABLE: "—",
  DATA_MISSING: "缺",
  JUDGE_ERROR: "错",
  EVALUATOR_ERROR: "错",
};

export function CaseGrid({
  matrix,
  summary,
  onPick,
}: {
  matrix: Matrix;
  summary: MetricSummary[];
  onPick?: (caseKey: string) => void;
}) {
  const [sort, setSort] = useState<CaseSort>("issues");
  const [onlyIssues, setOnlyIssues] = useState(false);
  const columns = useMemo(() => gridColumns(summary), [summary]);
  const rows = useMemo(() => caseRows(matrix, columns, sort), [matrix, columns, sort]);
  const withIssues = rows.filter((row) => row.issues.length > 0).length;
  const shown = onlyIssues ? rows.filter((row) => row.issues.length > 0) : rows;
  const heads = useMemo(() => {
    const judge = columns.filter((item) => item.key === JUDGE_KEY);
    const rest = groupByKind(
      columns.filter((item) => item.key !== JUDGE_KEY),
      (item) => item.kind,
    );
    return [...(judge.length ? [{ kind: "评分", items: judge }] : []), ...rest];
  }, [columns]);

  if (columns.length === 0) {
    return <p className="muted">还没有可以展示的得分。</p>;
  }
  return (
    <div className="case-grid">
      <div className="case-grid-tools">
        <Segmented
          size="small"
          value={onlyIssues ? "issues" : "all"}
          onChange={(value) => setOnlyIssues(value === "issues")}
          options={[
            { value: "all", label: `全部 ${rows.length}` },
            { value: "issues", label: `有问题 ${withIssues}` },
          ]}
        />
        <Select size="small" value={sort} onChange={setSort} options={SORTS} style={{ width: 168 }} />
        <span className="case-grid-legend">
          <i className="full" />满分
          <i className="low" />没满分
          <i className="none" />没有数值
        </span>
      </div>
      {shown.length === 0 ? (
        <p className="muted case-grid-clean">所有用例的指标都满分，提示词评分见第一列。</p>
      ) : (
        <div className="case-grid-scroll">
          <table>
            <thead>
              <tr>
                <th rowSpan={2} className="case-grid-case">
                  用例
                </th>
                {heads.map((group) => (
                  <th key={group.kind} colSpan={group.items.length} className="case-grid-kind">
                    {group.kind}
                  </th>
                ))}
                <th rowSpan={2} className="case-grid-issues">
                  没满分
                </th>
              </tr>
              <tr>
                {heads.flatMap((group) =>
                  group.items.map((item, index) => (
                    <th key={item.key} className={index === 0 ? "case-grid-metric first" : "case-grid-metric"}>
                      {item.title}
                    </th>
                  )),
                )}
              </tr>
            </thead>
            <tbody>
              {shown.map((row) => (
                <tr key={row.caseKey} onClick={() => onPick?.(row.caseKey)}>
                  <th className="case-grid-case" title={row.caseKey}>
                    {row.caseKey}
                  </th>
                  {heads.flatMap((group) =>
                    group.items.map((item, index) => (
                      <GridCell
                        key={item.key}
                        cell={row.cells.get(item.key)}
                        title={`${row.caseKey} · ${item.title}`}
                        first={index === 0}
                      />
                    )),
                  )}
                  <td className="case-grid-issues">{row.issues.length > 0 ? row.issues.length : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function GridCell({ cell, title, first }: { cell: Cell | undefined; title: string; first: boolean }) {
  const className = first ? "case-grid-cell first" : "case-grid-cell";
  if (!cell) {
    return <td className={className} />;
  }
  const reason = reasonText(cell.reason);
  if (cell.score === null) {
    const word = STATUS_WORD[cell.status] ?? "没有数值";
    return (
      <td className={className} title={`${title}\n${word}${reason ? `：${reason}` : ""}`}>
        <span className="none">{EMPTY_WORD[cell.status] ?? "—"}</span>
      </td>
    );
  }
  const full = isFullScore(cell);
  const failed = cell.status === "FAILED";
  return (
    <td className={className} title={`${title}\n${cell.score.toFixed(3)}${reason ? `\n${reason}` : ""}`}>
      {full && !failed ? (
        <span className="full" />
      ) : (
        <span className="low" style={{ background: scoreColor(cell.score) }}>
          {cell.score.toFixed(2)}
        </span>
      )}
    </td>
  );
}
