import { scenarioSummary } from "../lib/scenarioSummary";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../session";
import { copyRank } from "../lib/evidenceMatch";
import { kbConclusion } from "../lib/kbConclusion";
import {
  Alert,
  Button,
  Card,
  Col,
  Input,
  Row,
  Statistic,
  Select,
  Table,
  Tag,
} from "antd";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { errorPresentation } from "../lib/display";

type Source = {
  documentName?: string;
  documentId: string;
  documentVersion: string;
  chunkId?: string;
  rank?: number;
  hit?: boolean;
  content?: string;
  quote?: string;
};
type Question = {
  caseKey: string;
  trialId: string;
  executionResultId?: string | null;
  scenario?: string;
  copy?: number;
  question: string;
  status: string;
  rank?: number;
  items: Source[];
  gold: Source[];
  traceId?: string;
};
export type Review = { topK?: number; questionCount?: number; mode: string; rows: Question[] };
const name = (s: Source) => s.documentName || s.documentId;
export function Sources({ items }: { items: Source[] }) {
  return (
    <>
      {items.map((s, i) => (
        <Card
          key={i}
          size="small"
          style={{
            marginBottom: 8,
            overflowWrap: "anywhere",
            background: s.hit ? "#effbf3" : undefined,
          }}
        >
          {s.rank && (
            <Tag color={s.hit ? "green" : "default"}>
              第 {s.rank} 名{s.hit ? " · 命中" : ""}
            </Tag>
          )}
          <strong>{name(s)}</strong>
          <div>
            版本 {s.documentVersion} · 切片 {s.chunkId || "未提供"}
          </div>
          {(s.content || s.quote || "未提供摘录").replace(
            /<\/?(?:table|thead|tbody|td|th|tr)\b[^>]*>/gi,
            " ",
          )}
        </Card>
      ))}
    </>
  );
}
export function KnowledgePreview({
  token,
  projectId,
  version,
}: {
  token: string;
  projectId: string;
  version: string;
}) {
  const [items, setItems] = useState<Source[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <section>
      <h3>试检索 · 前三条资料</h3>
      <Input.Search
        aria-label="检索问题"
        placeholder="输入一个业务问题"
        maxLength={2000}
        disabled={busy}
        loading={busy}
        enterButton="试检索"
        onChange={() => {
          setItems(undefined);
          setError("");
        }}
        onSearch={async (q) => {
          if (!q.trim() || busy) return;
          setBusy(true);
          setError("");
          setItems(undefined);
          try {
            const data = await api.previewKnowledge(
              token,
              projectId,
              version,
              q,
            );
            setItems(data.items as Source[]);
          } catch (e) {
            setError(errorPresentation(e).detail);
          } finally {
            setBusy(false);
          }
        }}
      />
      {error && <Alert type="error" message={error} />}
      {items &&
        (items.length ? (
          <Sources items={items} />
        ) : (
          <Alert message="检索成功，未返回资料" />
        ))}
    </section>
  );
}
export function reason(q: Question) {
  if (q.copy && !q.rank)
    return (
      "第 " + q.copy + " 名为相同摘录的已知副本，原始切片未命中，待业务复核。"
    );
  if (q.rank) return `第 ${q.rank} 名首次匹配标准证据`;
  if (q.status !== "未命中") return `${q.status}，不计入有效问题`;
  if (!q.items.length) return "接口返回空列表，未找到资料";
  if (!q.gold.some((g) => q.items.some((i) => i.documentId === g.documentId)))
    return "前三条未召回标准文档";
  return q.gold.some((g) =>
    q.items.some(
      (i) =>
        i.documentId === g.documentId &&
        i.documentVersion === g.documentVersion,
    ),
  )
    ? "找到同版本文档，但切片或内容未匹配"
    : "找到相同编号的文档，但版本不一致";
}
export function KnowledgeReview({
  metrics = {},
  review,
  runId,
}: {
  metrics?: Record<string,unknown>;
  review: Review;
  runId: string;
}) {
  const { session } = useSession();
  const project = session?.projectId ?? "",
    token = session?.token ?? "";
  const run = useQuery({
    queryKey: ["run", project, runId],
    queryFn: ({ signal }) => api.getRun(token, project, runId, signal),
  });
  const version = String(
    (run.data?.spec as { datasetVersionId?: string })?.datasetVersionId ?? "",
  );
  const labels = useQuery({
    queryKey: ["knowledge-labels", project, version],
    enabled: !!version,
    queryFn: ({ signal }) =>
      api.evaluationView(token, project, version, signal),
  });
  const data = labels.data?.cases;
  const mode = review.mode;
  const topK = review.topK ?? 3;
  const byCase = new Map((Array.isArray(data) ? data : []).map(c => [c.caseKey, c.metadata]));
  const rows = review.rows.map((q) => {
    const metadata = byCase.get(q.caseKey);
    const copies = q.gold.flatMap(g => copyRank(q.items, metadata?.otherSources, g.quote) ?? []);
    return {
      ...q,
      scenario:
        typeof metadata?.scenario === "string" ? metadata.scenario : undefined,
      gold: q.gold.map((i) =>
        q.gold.length === 1 && typeof metadata?.documentName === "string"
          ? { ...i, documentName: metadata.documentName }
          : i,
      ),
      copy:
        q.status === "未命中" && copies.length
          ? Math.min(...copies)
          : undefined,
    };
  });
  const [selected, setSelected] = useState<string>();
  const groups = scenarioSummary(
    rows.map((q) => ({ scenario: q.scenario || "未分类", status: q.status })),
  );
  const active = groups.find((g) => g.name === selected);
  const causes = new Map<string,number>();
  for(const q of rows.filter(r=>r.status==='未命中')){
    const cause=q.copy?'同摘录副本待核对':reason(q);
    causes.set(cause,(causes.get(cause)??0)+1);
  }
  const weakest=groups.filter(g=>g.valid>g.hits).sort((a,b)=>(b.valid-b.hits)-(a.valid-a.hits))[0];
  const metric=(key:string,missing:string)=>{
    const item=metrics[key] as {value?:number;validCount?:number}|undefined;
    return typeof item?.value==='number'?item.value.toFixed(3)+' · 有效 '+(item.validCount??'—')+' 次':item?'无有效分数':missing;
  };
  const copies = rows.filter((q) => q.copy).length;
  const count = (status: string) =>
    rows.filter((q) => q.status === status).length;
  const hits = count("命中"),
    misses = count("未命中"),
    valid = hits + misses;
  const [onlyMisses, setOnlyMisses] = useState(false);
  const [open, setOpen] = useState<string[]>([]);
  return (
    <section>
      {(labels.isError || run.isError || (labels.isSuccess && rows.some(q => !byCase.has(q.caseKey)))) &&
        <Alert type="warning" message="部分题目标注未加载，场景和副本信息可能不完整。" />}
      <h2>
        知识库检索 <Tag color="blue">{mode} · Top {topK}</Tag>
      </h2>
      <Alert
        showIcon
        type={!valid || misses || valid < rows.length ? "warning" : "info"}
        message={kbConclusion(rows, topK)}
        description="检索诊断 · 只统计有标准证据且成功采集的问题，空列表计未命中。结果仅代表本次样本，不作全库验收判定。"
        style={{ marginBottom: 16 }}
      />
      <Card size="small" title="评测发现与改进建议" style={{marginBottom:16}}>
        {valid ? <p>{valid} 次有效执行中，{misses} 次在前 {topK} 条中没有匹配标准证据。{hits>0 && <>命中的 {hits} 次里有 {rows.filter(q=>q.rank===1).length} 次排在第一位。</>}</p>:<p>有效样本不足，请先检查接口和证据采集。</p>}
        {Array.from(causes).sort((a,b)=>b[1]-a[1]).map(([label,n])=><p key={label}><b>{label} · {n} 次</b> · {label.includes('副本')?'核对重复导入和来源映射。':label.includes('版本不一致')?'核对索引与标准资料版本。':label.includes('切片')?'检查表头、分段与上下文是否完整。':label.includes('空列表')?'检查检索范围和相关性阈值。':'核对文档是否入库，再检查业务词与检索排序。'}</p>)}
        {weakest&&weakest.name!=='未分类'&&<Button onClick={()=>{setSelected(weakest.name);setOnlyMisses(true);setOpen([])}}>筛选未命中最多的场景：{weakest.name}（{weakest.valid-weakest.hits} 次）</Button>}
      </Card>
      <Row gutter={[12, 12]}>
        {Object.entries({
          问题总数: review.questionCount ?? (rows.every(q => q.caseKey) ? new Set(rows.map(q => q.caseKey)).size : "—"),
          执行次数: rows.length,
          有效执行: valid,
          命中: hits,
          未命中: misses,
          [`Top ${topK} 命中率`]: valid ? `${((100 * hits) / valid).toFixed(1)}%` : "—",
        }).map(([title, value]) => (
          <Col flex="auto" key={title}>
            <Card size="small">
              <Statistic title={title} value={value} />
            </Card>
          </Col>
        ))}
      </Row>
      <p>
        首次命中：
        {Array.from({length: topK}, (_, i) => i + 1)
          .map(
            (n) => `第 ${n} 名 ${rows.filter((q) => q.rank === n).length} 次`,
          )
          .join(" ")}
        · 任一标准证据匹配即命中
      </p>
      <Card title="检索指标与 Ragas" size="small" style={{marginBottom:16}}>
        <p>召回率 Recall@{topK}：{metric('recall_at_k','未运行')} · 精确率 Precision@{topK}：{metric('precision_at_k','未运行')}</p>
        <p>首条命中排名 MRR：{metric('mrr','未运行')} · 排序质量 NDCG@{topK}：{metric('ndcg_at_k','未运行')}</p>
        <p className="muted">以上为平台冻结评分。精确率分母为 {topK}，召回率分母为去重的正相关标准证据数。正常空检索计零分，未采集、执行失败及证据不足不计入有效次数。旧版评分待复核。</p>
        <p>任务评分记录 · Ragas 上下文精确率：{metric('ragas_context_precision','本次未运行')} · 上下文召回率：{metric('ragas_context_recall','本次未运行')}</p>
        <p className="muted">忠实度 Faithfulness、回答相关性 Answer Relevancy：仅检索任务没有生成回答，不适用。</p>
      </Card>
      {copies > 0 && (
        <Alert
          type="info"
          message={
            "未命中中有 " +
            copies +
            " 次返回了已知的同摘录副本，待复核，未计入严格命中率。"
          }
        />
      )}
      <p>
        <Link to={`/runs/${encodeURIComponent(runId)}?tab=trace`}>查看本次检索 Trace</Link>
      </p>
      {valid < rows.length && (
        <Alert
          type="warning"
          message={
            "不计入命中率：" +
            [...new Set(rows.map((q) => q.status))]
              .filter((s) => !["命中", "未命中"].includes(s))
              .map((s) => `${s} ${count(s)} 次`)
              .join("、")
          }
        />
      )}
      {groups.length > 1 && (
        <div style={{ marginBottom: 12 }}>
          <h3>业务场景 · 命中 / 有效</h3>
          <Select
            aria-label="按业务场景筛选问题"
            style={{ width: "100%", maxWidth: 420 }}
            allowClear
            placeholder="全部场景"
            value={active?.name}
            options={groups.map((g) => ({
              value: g.name,
              label:
                g.name +
                " · " +
                (g.valid ? g.hits + "/" + g.valid : "无有效结果") +
                " · 共 " +
                g.total +
                " 次",
            }))}
            onChange={(value) => {
              setSelected(value);
              setOpen([]);
              setOnlyMisses(false);
            }}
          />
          {active && (
            <p>
              当前场景：{active.name}，有效 {active.valid} 次，未命中{" "}
              {active.valid - active.hits} 次。上方统计为整次评测。
            </p>
          )}
        </div>
      )}
      <Button
        style={{ marginBottom: 12 }}
        disabled={!misses && !onlyMisses}
        aria-pressed={onlyMisses}
        onClick={() => setOnlyMisses(!onlyMisses)}
      >
        {onlyMisses
          ? "查看全部问题"
          : "只看未命中（" +
            (active ? active.valid - active.hits : misses) +
            "）"}
      </Button>
      <Table
        size="small"
        rowKey="key"
        dataSource={rows
          .map((q, index) => ({ ...q, key: q.trialId ?? String(index) }))
          .filter(
            (q) =>
              (!active || (q.scenario || "未分类") === active.name) &&
              (!onlyMisses || q.status === "未命中"),
          )}
        pagination={{ hideOnSinglePage: true }}
        expandable={{
          expandedRowKeys: open,
          showExpandColumn: false,
          expandedRowRender: (q) => (
            <>
              <p>
                <strong>{reason(q)}</strong>
                {q.traceId && (
                  <Link
                    to={`/trace-records/${encodeURIComponent(q.traceId)}?runId=${runId}`}
                  >
                    查看 Trace
                  </Link>
                )}
              </p>
              <Row gutter={16}>
                <Col xs={24} md={10}>
                  <h4>标准证据</h4>
                  <Sources items={q.gold} />
                </Col>
                <Col xs={24} md={14}>
                  <h4>实际返回 · Top {topK}</h4>
                  <Sources items={q.items} />
                </Col>
              </Row>
            </>
          ),
        }}
        columns={[
          {
            title: "问题",
            render: (_, q) => (
              <Button
                type="link"
                style={{
                  whiteSpace: "normal",
                  height: "auto",
                  textAlign: "left",
                  padding: 0,
                }}
                aria-expanded={open.includes(q.key)}
                onClick={() => setOpen(open.includes(q.key) ? [] : [q.key])}
              >
                {q.question}
              </Button>
            ),
          },
          {
            title: "标准来源",
            render: (_, q) => q.gold.map(name).join("、") || "—",
          },
          {
            title: "实际召回来源",
            render: (_, q) =>
              q.items.length
                ? q.items.map((i, index) => (
                    <div key={`${i.rank}-${index}`}>
                      {i.rank}. {i.hit ? <mark>{name(i)}</mark> : name(i)}
                    </div>
                  ))
                : q.status === "未命中"
                  ? "空检索"
                  : "—",
          },
          {
            title: "状态",
            render: (_, q) => (
              <Tag
                color={
                  q.rank
                    ? "green"
                    : q.status === "未命中"
                      ? "orange"
                      : "default"
                }
              >
                {q.status}
              </Tag>
            ),
          },
          {
            title: "首次命中",
            render: (_, q) => (q.rank ? `第 ${q.rank} 名` : "—"),
          },
        ]}
      />
      <p>
        检索指标按文档、版本及证据匹配计算。
        {rows.some((q) => q.items.some((i) => !i.content))
          ? "部分资料未采集原文，无法完整复核语义。"
          : ""}{" "}
        <Link to="/models">内部评分模型配置</Link>
      </p>
      <h3>检索指标</h3>
    </section>
  );
}
