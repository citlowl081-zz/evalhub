import { useState } from "react";
import { score } from "../lib/electricScore";

function download(name: string, value: unknown) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function ElectricPage() {
  const [gold, setGold] = useState<File>();
  const [trace, setTrace] = useState<File>();
  const [report, setReport] = useState<ReturnType<typeof score>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState(false);
  async function calculate() {
    if (!gold || !trace) return;
    setBusy(true);
    setError("");
    setReport(undefined);
    setFilter(false);
    try {
      if (gold.size + trace.size > 16 * 1024 * 1024)
        throw Error("文件合计不能超过 16 MB");
      setReport(
        score(JSON.parse(await gold.text()), JSON.parse(await trace.text())),
      );
    } catch (e) {
      setError(
        e instanceof Error && !(e instanceof SyntaxError)
          ? e.message
          : "请检查 JSON 格式",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main
      style={{
        maxWidth: 1080,
        margin: "auto",
        padding: "32px 5%",
        color: "#173449",
        lineHeight: 1.7,
        overflowWrap: "anywhere",
      }}
    >
      <small>EvalHub / 电气知识库 / 本地复算</small>
      <h1>检索证据核对</h1>
      <p>
        选择已审核的题库和同版本业务
        Trace。文件只在浏览器中处理，不上传、不写库。独立探针和展示引用不能代替实际送模记录。
      </p>
      <fieldset
        disabled={busy}
        style={{
          border: "1px solid #bdccd4",
          background: "white",
          padding: 20,
          display: "flex",
          flexWrap: "wrap",
          gap: 20,
        }}
      >
        <label>
          1 题库与证据组
          <br />
          <input
            type="file"
            accept=".json"
            onChange={(e) => {
              setGold(e.target.files?.[0]);
              setReport(undefined);
              setError("");
            }}
          />
        </label>
        <label>
          2 精排与送模记录
          <br />
          <input
            type="file"
            accept=".json"
            onChange={(e) => {
              setTrace(e.target.files?.[0]);
              setReport(undefined);
              setError("");
            }}
          />
        </label>
        <button disabled={!gold || !trace} onClick={calculate}>
          {busy ? "计算中…" : "开始复算"}
        </button>
      </fieldset>
      <details>
        <summary>文件格式与计分规则</summary>
        <p>
          也可选择候选题 JSON 和本机 trace.json
          核对题目。诊断模式不生成业务分数。
        </p>
        <p>
          每题一个预先指定的检索轮。每组内任一锚点均可，组间必须全部满足。编号应绑定文档版本及切片。数组按真实顺序，[]
          为实测空，null 为未采集。
        </p>
        <pre
          style={{ whiteSpace: "pre-wrap" }}
        >{`题库：{"dataset":"版本","index":"索引","cases":[{"id":"题号","question":"问题","groups":[["锚点1","等价锚点"],["锚点2"]]}]}
记录：{"dataset":"版本","index":"索引","run":"批次","rows":[{"id":"题号","traceId":"轨迹号","rerank":["锚点1"],"prompt":null}]}`}</pre>
      </details>
      {error && <p role="alert">{error}</p>}
      {report && (
        <>
          <h2>
            {report.status} · {report.run}
          </h2>
          <p>
            题库 {report.dataset} 索引 {report.index}{" "}
            仅统计有效观测，文件来源与审批需独立核验。
          </p>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit,minmax(155px,1fr))",
              gap: 8,
            }}
          >
            {Object.entries(report.metrics).map(([label, m]) => (
              <div
                key={label}
                style={{ background: "#153d50", color: "white", padding: 16 }}
              >
                {label}
                <br />
                <strong style={{ fontSize: 24 }}>
                  {m.value === null ? "未采集" : m.value.toFixed(3)}
                </strong>
                <br />
                观测 {m.observed}/{m.total}
              </div>
            ))}
          </div>
          <p>
            <button onClick={() => download("retrieval-review.json", report)}>
              导出复算明细
            </button>{" "}
            <label>
              <input
                type="checkbox"
                checked={filter}
                onChange={(e) => setFilter(e.target.checked)}
              />{" "}
              仅看未完整命中或缺采
            </label>
          </p>
          {report.rows
            .filter(
              (r) =>
                !filter || !r.hit || !r.prompt?.complete || !r.rerank?.complete,
            )
            .map((r) => (
              <details
                key={r.id}
                style={{
                  background: "white",
                  padding: 16,
                  borderBottom: "1px solid #ccd8df",
                }}
              >
                <summary>
                  {r.question} · 精排{" "}
                  {r.rerank
                    ? `${r.rerank.matched}/${r.groups.length}`
                    : "未采集"}{" "}
                  · 送模{" "}
                  {r.prompt
                    ? `${r.prompt.matched}/${r.groups.length}`
                    : "未采集"}
                </summary>
                <p>
                  Trace：{r.traceId ?? "缺失"} 首个命中（前十）：
                  {r.rerank ? (r.rank ?? "未命中") : "未采集"}
                </p>
                {r.groups.map((group, i) => (
                  <p key={i}>
                    证据组 {i + 1}：{group.join(" 或 ")} 精排：
                    {r.rerank ? r.rerank.ranks[i] || "未命中" : "缺失"} 送模：
                    {r.prompt ? r.prompt.ranks[i] || "未命中" : "缺失"}
                  </p>
                ))}
                <p>
                  精排顺序：
                  {r.rerank ? r.rerank.items.join(" → ") || "空检索" : "未采集"}
                </p>
                <p>
                  送模顺序：
                  {r.prompt
                    ? r.prompt.items.join(" → ") || "空上下文"
                    : "未采集"}
                </p>
              </details>
            ))}
        </>
      )}
    </main>
  );
}
