type RecordValue = Record<string, unknown>;
function record(value: unknown): RecordValue {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("需要 JSON 对象");
  return value as RecordValue;
}
function id(value: unknown): string {
  if (typeof value !== "string" || !value.trim() || value !== value.trim())
    throw Error("缺少有效编号或文本");
  return value;
}
function list(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw Error("列表格式错误，未采集阶段请填 null");
  return value;
}
function unique(keys: string[]) {
  if (new Set(keys).size !== keys.length) throw Error("编号重复或证据组重叠");
}
function stage(value: unknown, groups: string[][], limit?: number) {
  if (value === null) return null;
  const items = list(value).map(id);
  const ranked = items.slice(0, limit);
  const ranks = groups.map(
    (group) => ranked.findIndex((item) => group.includes(item)) + 1,
  );
  const matched = ranks.filter(Boolean).length;
  return {
    items,
    ranks,
    matched,
    coverage: matched / groups.length,
    complete: Number(matched === groups.length),
  };
}
export function score(goldFile: unknown, traceFile: unknown) {
  const trace = record(traceFile);
  const diagnostic = Array.isArray(goldFile);
  if (Array.isArray(goldFile)) {
    const strategy = record(trace.config).strategy;
    if (strategy !== "local.bm25" && strategy !== "ragflow.retrieval")
      throw Error("未知诊断类型");
    const observed = list(trace.rows).map(record);
    const questions = new Map(
      observed.map((r) => [id(r.caseKey), id(r.query)]),
    );
    if (
      questions.size !== observed.length ||
      questions.size !== goldFile.length
    )
      throw Error("诊断题数不符");
    const entries = goldFile.map(record).map((c) => {
      const question = id(record(c.targetInput).query);
      if (questions.get(id(c.caseKey)) !== question) throw Error("题目不一致");
      const evidence = list(
        record(record(c.evaluationContext).expected).evidence,
      );
      if (evidence.length !== 1) throw Error("单来源诊断只支持一个锚点");
      const loc = record(record(evidence[0]).locator);
      return {
        id: c.caseKey,
        question,
        groups: [
          [
            JSON.stringify([
              id(loc.documentId),
              id(loc.documentVersion),
              id(loc.chunkId),
            ]),
          ],
        ],
      };
    });
    goldFile = { dataset: "未审核候选", index: "未核验", cases: entries };
    traceFile = {
      dataset: "未审核候选",
      index: "未核验",
      run: id(trace.runId),
      rows: [],
    };
  }
  const gold = record(goldFile),
    business = record(traceFile);
  const dataset = id(gold.dataset),
    index = id(gold.index),
    run = id(business.run);
  if (business.dataset !== dataset || business.index !== index)
    throw Error("题库或索引版本不一致");
  const cases = list(gold.cases).map(record),
    traces = list(business.rows).map(record);
  if (!cases.length) throw Error("题库为空");
  unique(cases.map((c) => id(c.id)));
  unique(traces.map((t) => id(t.traceId)));
  const byId = new Map(traces.map((t) => [id(t.id), t]));
  if (byId.size !== traces.length) throw Error("同一题存在多个主尝试");
  const rows = cases.map((c) => {
    const key = id(c.id),
      question = id(c.question);
    const groups = list(c.groups).map((g) => list(g).map(id));
    if (!groups.length || groups.some((g) => !g.length))
      throw Error("必要证据组不能为空");
    unique(groups.flat());
    const t = byId.get(key);
    byId.delete(key);
    if (
      t &&
      Object.keys(t).some(
        (k) => !["id", "traceId", "rerank", "prompt"].includes(k),
      )
    )
      throw Error("仅接受主链路精排与实际送模字段");
    const rerank = t ? stage(t.rerank, groups, 10) : null;
    const prompt = t ? stage(t.prompt, groups) : null;
    const ranks = rerank?.ranks.filter(Boolean) ?? [];
    const rank = ranks.length ? Math.min(...ranks) : null;
    return {
      id: key,
      question,
      groups,
      traceId: t ? id(t.traceId) : null,
      rerank,
      prompt,
      rank,
      hit: rerank ? Number(rank !== null && rank <= 5) : null,
      rr: rerank ? (rank ? 1 / rank : 0) : null,
    };
  });
  if (byId.size) throw Error("存在不属于题库的记录");
  function metric(values: (number | null)[]) {
    const valid = values.filter((v) => v !== null);
    return {
      observed: valid.length,
      total: rows.length,
      value: valid.length
        ? valid.reduce((sum, v) => sum + v, 0) / valid.length
        : null,
    };
  }
  const metrics = {
    "精排 Hit@5": metric(rows.map((r) => r.hit)),
    "精排 MRR@10": metric(rows.map((r) => r.rr)),
    "精排组覆盖@10": metric(rows.map((r) => r.rerank?.coverage ?? null)),
    "精排完整命中@10": metric(rows.map((r) => r.rerank?.complete ?? null)),
    送模组覆盖: metric(rows.map((r) => r.prompt?.coverage ?? null)),
    送模完整命中: metric(rows.map((r) => r.prompt?.complete ?? null)),
  };
  return {
    dataset,
    index,
    run,
    metrics,
    rows,
    status: diagnostic
      ? "非业务主链路 · 不出分"
      : rows.some((r) => !r.rerank || !r.prompt)
        ? "证据不足"
        : "待独立复核",
  };
}
