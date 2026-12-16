from evalhub.services.evalhub import resolve_run_metrics


def test_omitted_metrics_keep_the_agent_defaults_and_the_prompt_score() -> None:
    selected, judges = resolve_run_metrics(
        requested=None,
        benchmark_ids=[],
        rubric_id="rubric",
        project_judge_id="judge",
        supplied_judge_ids=[],
        llm_metric_ids=set(),
        trace_metric_ids=["success", "invalid", "repeat", "recovery"],
        attach_trace=True,
    )

    assert selected == ["success", "invalid", "repeat", "recovery", "rubric"]
    assert judges == ["judge"]


def test_an_explicit_metric_list_is_not_expanded() -> None:
    selected, judges = resolve_run_metrics(
        requested=["success"],
        benchmark_ids=["from-benchmark"],
        rubric_id="rubric",
        project_judge_id="judge",
        supplied_judge_ids=[],
        llm_metric_ids={"rubric"},
        trace_metric_ids=["success", "invalid", "repeat", "recovery"],
        attach_trace=False,
    )

    assert selected == ["success"]
    assert judges == []


def test_an_explicit_prompt_score_still_uses_the_project_judge() -> None:
    selected, judges = resolve_run_metrics(
        requested=["step", "rubric"],
        benchmark_ids=[],
        rubric_id="rubric",
        project_judge_id="judge",
        supplied_judge_ids=[],
        llm_metric_ids={"rubric"},
        trace_metric_ids=["success"],
        attach_trace=False,
    )

    assert selected == ["step", "rubric"]
    assert judges == ["judge"]


def test_clearing_every_metric_runs_without_scoring() -> None:
    selected, judges = resolve_run_metrics(
        requested=[],
        benchmark_ids=["from-benchmark"],
        rubric_id="rubric",
        project_judge_id="judge",
        supplied_judge_ids=[],
        llm_metric_ids=set(),
        trace_metric_ids=["success"],
        attach_trace=False,
    )

    assert selected == []
    assert judges == []
