import { useState, type ReactNode } from "react";
import { SafeJson } from "../components/States";

const LONG_TEXT = 160;
const TEXT_PREVIEW = 12000;
const LIST_PREVIEW = 50;

export function PayloadView({
  title,
  tone,
  value,
  emptyHint,
}: {
  title: string;
  tone: "input" | "output" | "meta";
  value: unknown;
  emptyHint?: string;
}) {
  const [raw, setRaw] = useState(false);
  const [copied, setCopied] = useState(false);
  const missing = value === null || value === undefined;
  const copy = async () => {
    const content = typeof value === "string" ? value : JSON.stringify(value, null, 2);
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      setCopied(false);
    }
  };
  return (
    <section className={`payload-card ${tone}`}>
      <header className="payload-head">
        <span className="payload-title">{title}</span>
        {missing ? null : (
          <span className="payload-tools">
            <span className="payload-size">{describe(value)}</span>
            {typeof value === "object" ? (
              <button onClick={() => setRaw((current) => !current)}>{raw ? "可读视图" : "原始 JSON"}</button>
            ) : null}
            <button onClick={() => void copy()}>{copied ? "已复制" : "复制"}</button>
          </span>
        )}
      </header>
      <div className="payload-body">
        {missing ? (
          <p className="payload-missing">
            未采集{emptyHint ? <span>{emptyHint}</span> : null}
          </p>
        ) : raw ? (
          <SafeJson value={value} />
        ) : (
          <Value value={value} depth={0} />
        )}
      </div>
    </section>
  );
}

// PostgreSQL JSONB re-sorts object keys, so the reading order has to be restored here.
const KEY_ORDER = [
  "上游",
  "阶段",
  "结论",
  "要点",
  "计划 Skill",
  "预期 MCP 工具",
  "调用的工具",
  "参数",
  "结构化结果",
  "明细",
  "answer",
  "report",
  "reportPdf",
  "pipeline",
];

function keyRank(key: string): number {
  const rank = KEY_ORDER.indexOf(key);
  return rank === -1 ? KEY_ORDER.length : rank;
}

function Value({ value, depth }: { value: unknown; depth: number }): ReactNode {
  if (value === null || value === undefined) {
    return <span className="payload-null">空</span>;
  }
  if (typeof value === "string") {
    return <TextBlock value={value} />;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return <span className="payload-scalar">{String(value)}</span>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="payload-null">空列表</span>;
    }
    if (value.every(isShortScalar)) {
      return (
        <span className="payload-chips">
          {value.map((item, index) => (
            <span key={index}>{String(item)}</span>
          ))}
        </span>
      );
    }
    if (depth >= 2) {
      return <Folded value={value} />;
    }
    return <LongList items={value} depth={depth} />;
  }
  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>).sort(
      ([a], [b]) => keyRank(a) - keyRank(b),
    );
    if (entries.length === 0) {
      return <span className="payload-null">空对象</span>;
    }
    if (depth >= 2) {
      return <Folded value={value} />;
    }
    return (
      <dl className="payload-fields">
        {entries.map(([key, item]) => (
          <div key={key} className={isShortScalar(item) ? "inline" : "block"}>
            <dt>{key}</dt>
            <dd>
              <Value value={item} depth={depth + 1} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return <span className="payload-scalar">{String(value)}</span>;
}

function Folded({ value }: { value: unknown }) {
  return (
    <details className="payload-fold">
      <summary>{describe(value)}</summary>
      <SafeJson value={value} />
    </details>
  );
}

function TextBlock({ value }: { value: string }) {
  const [full, setFull] = useState(false);
  if (value.length <= LONG_TEXT && !value.includes("\n")) {
    return <span className="payload-text">{value}</span>;
  }
  const clipped = !full && value.length > TEXT_PREVIEW;
  return (
    <div className="payload-markdown">
      {renderMarkdown(clipped ? value.slice(0, TEXT_PREVIEW) : value)}
      {clipped ? (
        <button className="payload-more" onClick={() => setFull(true)}>
          只显示了前 {TEXT_PREVIEW} 字，显示全部 {value.length} 字
        </button>
      ) : null}
    </div>
  );
}

function LongList({ items, depth }: { items: unknown[]; depth: number }) {
  const [full, setFull] = useState(false);
  const shown = full ? items : items.slice(0, LIST_PREVIEW);
  return (
    <>
      <ol className="payload-list">
        {shown.map((item, index) => (
          <li key={index}>
            <Value value={item} depth={depth + 1} />
          </li>
        ))}
      </ol>
      {shown.length < items.length ? (
        <button className="payload-more" onClick={() => setFull(true)}>
          只显示了前 {LIST_PREVIEW} 项，显示全部 {items.length} 项
        </button>
      ) : null}
    </>
  );
}

function renderMarkdown(source: string): ReactNode[] {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  let table: string[] = [];
  const flushList = () => {
    if (list.length > 0) {
      blocks.push(
        <ul key={`l${blocks.length}`}>
          {list.map((item, index) => (
            <li key={index}>{inline(item)}</li>
          ))}
        </ul>,
      );
      list = [];
    }
  };
  const flushTable = () => {
    if (table.length > 0) {
      blocks.push(<MarkdownTable key={`t${blocks.length}`} lines={table} />);
      table = [];
    }
  };
  const flush = () => {
    flushList();
    flushTable();
  };
  for (const line of source.split("\n")) {
    const trimmed = line.trim();
    const heading = /^(#{1,6})\s+(.*)$/.exec(trimmed);
    const bullet = /^([-*+]|\d+[.)])\s+(.*)$/.exec(trimmed);
    if (trimmed.startsWith("|")) {
      flushList();
      table.push(trimmed);
      continue;
    }
    if (bullet) {
      flushTable();
      list.push(bullet[2]);
      continue;
    }
    flush();
    if (heading) {
      blocks.push(
        <h5 key={blocks.length} className={`md-h${heading[1].length}`}>
          {inline(heading[2])}
        </h5>,
      );
    } else if (trimmed) {
      blocks.push(<p key={blocks.length}>{inline(trimmed)}</p>);
    }
  }
  flush();
  return blocks;
}

function MarkdownTable({ lines }: { lines: string[] }) {
  const rows = lines
    .filter((line) => !/^\|(\s*:?-+:?\s*\|)+\s*$/.test(line))
    .map((line) =>
      line
        .replace(/^\|/, "")
        .replace(/\|$/, "")
        .split("|")
        .map((cell) => cell.trim()),
    );
  if (rows.length === 0) {
    return null;
  }
  const [head, ...body] = rows;
  return (
    <div className="md-table">
      <table>
        <thead>
          <tr>
            {head.map((cell, index) => (
              <th key={index}>{inline(cell)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, index) => (
                <td key={index}>{inline(cell)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return <code key={index}>{part.slice(1, -1)}</code>;
    }
    return part;
  });
}

function isShortScalar(value: unknown): boolean {
  return (
    typeof value === "number" ||
    typeof value === "boolean" ||
    (typeof value === "string" && value.length <= 40 && !value.includes("\n"))
  );
}

function describe(value: unknown): string {
  if (typeof value === "string") {
    return `${value.length} 字`;
  }
  if (Array.isArray(value)) {
    return `${value.length} 项`;
  }
  if (value && typeof value === "object") {
    return `${Object.keys(value).length} 个字段`;
  }
  return "";
}
