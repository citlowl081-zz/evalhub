---
name: evalhub-run-diagnosis
description: Diagnose an EvalHub run or compare a candidate run with a baseline using saved evaluation evidence. Use for regression investigations, failure triage, and review-ready diagnostic summaries. Do not use to create scores, rerun targets, or modify evaluation records.
---

# EvalHub Run Diagnosis

Produce a Chinese, evidence-backed diagnosis from data EvalHub already saved. The user should leave with a clear answer about what happened, what changed versus the baseline, and what to inspect next.

## Evidence Source

Use the authenticated diagnosis endpoint as the primary source:

```text
GET /api/v1/projects/{projectId}/runs/{runId}/diagnosis
GET /api/v1/projects/{projectId}/runs/{runId}/diagnosis?baselineRunId={baselineRunId}
```

If the API is unavailable, inspect the run summary, latest metric results, failure attributions, and saved traces read-only. Do not call the target, call a Judge, create a new score, or rewrite historical results.

## Decision Rules

1. Check completeness first. Separate executed, failed, incomplete, cancelled, missing, not-applicable, and evaluator/Judge-error states.
2. Claim an improvement or regression only when the runs are comparable. Same-system versions should share dataset, evaluation plan, metric set, Judge, and execution conditions; only declared variables may differ.
3. Judge metric direction explicitly. Quality scores are usually higher-is-better; latency, Token usage, step counts, repeated calls, and error rates are usually lower-is-better.
4. Treat a sample-level regression as more important than a better average. Check newly failing cases and missing cases before accepting an aggregate gain.
5. Use saved failure groups and evidence references. Distinguish target failure, evaluator error, Judge error, infrastructure failure, and insufficient evidence. Never turn a missing score into zero.
6. Report stability only when repeated valid trials support `pass@k` and `pass^k`. Otherwise say the evidence is insufficient.
7. Reference trace coverage, latency, Token usage, and missing resource fields when available.

## Output Shape

Write the diagnosis in Chinese with these sections:

- **结论**: one sentence verdict followed by 2-4 supporting facts.
- **指标变化**: A/B values, direction, delta, valid count, not-applicable count, and error count.
- **逐题变化**: important regressions, improvements, and missing cases with links or identifiers.
- **失败归因**: grouped causes with representative case keys and evidence references.
- **稳定性与资源**: only values actually collected; state limitations for uncollected fields.
- **下一步**: prioritized actions tied to concrete evidence.

Always include the run ID and baseline run ID when a baseline was used. Mark hypotheses as hypotheses and cite saved evidence instead of inventing root causes.
