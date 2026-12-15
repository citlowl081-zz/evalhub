import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Checkbox, InputNumber, Space, Tag } from "antd";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type JsonRecord } from "../api/client";
import { asRecord, errorPresentation, idempotencyKey, text } from "../lib/display";
import { useSession } from "../session";

export function RagQuickRunPage() {
  const { session } = useSession();
  return session ? (
    <QuickRun key={session.projectId} token={session.token} projectId={session.projectId ?? ""} />
  ) : null;
}

function QuickRun({ token, projectId }: { token: string; projectId: string }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [assets, setAssets] = useState<JsonRecord>();
  const [selected, setSelected] = useState<string[]>([]);
  const [judge, setJudge] = useState("");
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [incompatible, setIncompatible] = useState(false);
  const [concurrency, setConcurrency] = useState(2);
  const [timeout, setTimeoutSeconds] = useState(60);
  const mounted = useRef(false);
  const lock = useRef(false);
  const pending = useRef({ body: "", key: "" });
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const judges = useQuery({
    queryKey: ["judges", projectId],
    enabled: !!assets,
    queryFn: ({ signal }) => api.listJudgeConfigs(token, projectId, signal),
  });
  const metrics = useQuery({
    queryKey: ["evaluators", projectId],
    enabled: !!assets,
    queryFn: ({ signal }) => api.listEvaluators(token, projectId, signal),
  });
  const baseline = Array.isArray(assets?.baselineIds) ? assets.baselineIds : [];
  const available = Array.isArray(assets?.availableIds) ? assets.availableIds : [];
  const options = (metrics.data ?? []).filter((m) => available.includes(m.id));
  const extended = selected.some((id) => !baseline.includes(id));
  const configs = (judges.data ?? []).filter((j) => j.providerVersionId);
  const reason = !configs.length
    ? "暂无绑定 Provider 的 JudgeConfig，请先在模型配置中登记评分模型。"
    : !judge
      ? "请先选择 JudgeConfig。"
      : !verified
        ? "请先测试 Judge 连接。"
        : "";
  async function perform(label: string, action: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(label);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error && e.name === "Error" ? e.message : errorPresentation(e).detail);
    } finally {
      lock.current = false;
      setBusy("");
    }
  }
  async function prepare() {
    const result = await api.bootstrap(token, projectId, "rag_demo");
    if (
      !Array.isArray(result.baselineIds) ||
      !result.benchmarkVersionId ||
      !result.targetVersionId ||
      !result.ragMode
    )
      throw new Error("缺少冻结版本或基线指标");
    await client.invalidateQueries({
      predicate: (q) => q.queryKey[1] === projectId,
    });
    setSelected(result.baselineIds);
    setAssets(result);
  }
  async function start() {
    if (!assets) return;
    const selection = {
      benchmarkVersionId: extended ? assets.ragasBenchmarkVersionId : assets.benchmarkVersionId,
      targetVersionId: assets.targetVersionId,
      ragMode: assets.ragMode,
      evaluatorVersionIds: selected,
      judgeConfigVersionIds: extended ? [judge] : [],
    };
    const check = await api.checkCompatibility(token, projectId, "rag", selection);
    if (!Array.isArray(check.incompatibleMetrics)) throw new Error("兼容性检查未返回指标状态");
    if (check.incompatibleMetrics.length) {
      setIncompatible(true);
      throw new Error(check.incompatibleMetrics.map((m) => `${m.name}: ${m.reasons.join("；")}`).join(" / "));
    }
    if (!mounted.current) return;
    const body = {
      ...selection,
      name: extended ? `RAG + Ragas · ${text(configs.find((j) => j.id === judge)?.name)}` : "RAG 基线 · DEMO",
      maxConcurrency: concurrency,
      timeoutSeconds: timeout,
      maxAttempts: 2,
      evaluatorMaxAttempts: 1,
      seed: 42,
    };
    const signature = JSON.stringify(body);
    if (pending.current.body !== signature) pending.current = { body: signature, key: idempotencyKey() };
    const run = await api.createRun(token, projectId, body, pending.current.key);
    await client.invalidateQueries({
      predicate: (q) => q.queryKey[1] === projectId && String(q.queryKey[0]).includes("runs"),
    });
    if (mounted.current) navigate(`/runs/${text(run.id)}`);
  }
  function group(optional: boolean) {
    return options
      .filter((m) => baseline.includes(m.id) !== optional)
      .map((m) => {
        const id = text(m.id);
        const config = asRecord(m.config);
        return (
          <div key={id} style={{ marginBottom: 10 }}>
            <Checkbox
              disabled={!!busy || (optional && !!reason)}
              checked={selected.includes(id)}
              onChange={(e) => {
                setIncompatible(false);
                setError("");
                setSelected(e.target.checked ? [...selected, id] : selected.filter((x) => x !== id));
              }}
            >
              {text(m.name)}
            </Checkbox>
            {optional && (
              <div style={{ marginLeft: 24, color: "#536579" }}>
                {text(config?.implementation)} {text(config?.ragasVersion)} · 需要 Judge · {reason || "可用"}
                <br />
                {Array.isArray(m.requiredFields) && m.requiredFields.join("、")}
              </div>
            )}
          </div>
        );
      });
  }
  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <h1>RAG 快速评测</h1>
          <a href="/electric-review">电气知识库 · 业务 Trace 复算（本机）</a>
          <p>基线使用内置示例语料。BM25 召回 5 条候选，按 Top 3 评分并使用这 3 条上下文生成抽取式回答。无需外部模型凭据。</p>
        </div>
      </div>
      <Space
        direction="vertical"
        size="middle"
        style={{ width: "100%", maxWidth: 960, overflowWrap: "anywhere" }}
      >
        {!assets ? (
          <Button type="primary" loading={!!busy} onClick={() => perform("准备", prepare)}>
            准备评测资产
          </Button>
        ) : (
          <>
            <Card
              title={`${text(assets.datasetName)} · ${text(assets.caseCount)} 条用例`}
              extra={<Tag>DEMO</Tag>}
            >
              <p>
                {text(assets.note)} {text(assets.ragMode)} · {text(assets.executionClass)}
              </p>
              <p>Dataset · {text(assets.datasetVersionId)}</p>
              <p>
                Target · {text(assets.targetName)} · {text(assets.targetVersionId)}
              </p>
              <p>
                Benchmark · {text(assets.benchmarkName)} ·{" "}
                {text(extended ? assets.ragasBenchmarkVersionId : assets.benchmarkVersionId)}
              </p>
            </Card>
            <Card title="RAG 基线" loading={metrics.isLoading}>
              {group(false)}
            </Card>
            <Card title="Ragas · 可选" loading={judges.isLoading}>
              <Space wrap>
                <label>
                  JudgeConfig{" "}
                  <select
                    disabled={!!busy || !configs.length}
                    value={judge}
                    onChange={(e) => {
                      setJudge(e.target.value);
                      setIncompatible(false);
                      setVerified(false);
                      setSelected(selected.filter((id) => baseline.includes(id)));
                      setError("");
                    }}
                  >
                    <option value="">不使用 Judge</option>
                    {configs.map((j) => (
                      <option key={text(j.id)} value={text(j.id)}>
                        {text(j.name)} · {text(j.model)}
                      </option>
                    ))}
                  </select>
                </label>
                <Button
                  disabled={!judge || !!busy}
                  loading={busy === "测试"}
                  onClick={() =>
                    perform("测试", async () => {
                      setVerified(false);
                      const res = await api.testJudge(token, projectId, judge);
                      if (res.status !== "PASSED") throw new Error(text(res.message) || "Judge 连接失败");
                      setVerified(true);
                    })
                  }
                >
                  测试 Judge 连接
                </Button>
                {verified && <Tag color="green">连接通过</Tag>}
              </Space>
              <p>{reason}</p>
              {group(true)}
            </Card>
            <details>
              <summary>高级选项</summary>并发{" "}
              <InputNumber
                min={1}
                max={8}
                precision={0}
                value={concurrency}
                onChange={(v) => setConcurrency(v ?? 2)}
              />{" "}
              超时（秒）{" "}
              <InputNumber
                min={1}
                max={600}
                precision={0}
                value={timeout}
                onChange={(v) => setTimeoutSeconds(v ?? 60)}
              />
            </details>
            {metrics.isSuccess && options.length !== available.length && (
              <Alert type="error" message="部分冻结指标不可用，请重新准备评测资产。" />
            )}
            {metrics.error || judges.error ? (
              <Alert type="error" message={errorPresentation(metrics.error || judges.error).detail} />
            ) : null}
            <Button
              type="primary"
              loading={busy === "提交"}
              disabled={
                !!busy ||
                incompatible ||
                !selected.length ||
                !options.length ||
                options.length !== available.length ||
                (extended && !!reason)
              }
              onClick={() => perform("提交", start)}
            >
              开始评测
            </Button>
          </>
        )}
        {error && <Alert type="error" showIcon message={error} />}
      </Space>
    </div>
  );
}
