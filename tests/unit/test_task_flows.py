from evalhub.application.task_flows import list_task_flows, require_task_flow
from evalhub.domain.models import ExperimentSpec, RunSpec


def test_customs_comparable_flow_keeps_the_demo_order_and_confirmations() -> None:
    flow = next(item for item in list_task_flows() if item["id"] == "customs-comparable")
    names = [step["name"] for step in flow["steps"]]
    confirms = [step["name"] for step in flow["steps"] if step["confirmBefore"]]

    assert names == [
        "需求输入",
        "企业画像",
        "行业分类",
        "硬性筛选",
        "定量精筛",
        "定性优选",
        "报告生成",
    ]
    assert confirms == ["硬性筛选", "定量精筛", "定性优选"]
    assert require_task_flow("customs-file-parsing") == "customs-file-parsing"
    assert require_task_flow(None) is None


def test_unknown_flow_is_rejected() -> None:
    try:
        require_task_flow("not-a-flow")
    except ValueError as exc:
        assert "unknown task flow" in str(exc)
    else:
        raise AssertionError("expected unknown flow to be rejected")


def test_workflow_id_does_not_change_the_run_manifest() -> None:
    kwargs = dict(
        name="demo",
        dataset_version_id="dataset",
        benchmark_version_id="benchmark",
        target_version_id="target",
        evaluator_version_ids=["evaluator"],
        experiment=ExperimentSpec(name="demo"),
    )
    plain = RunSpec(**kwargs)
    with_flow = RunSpec(**kwargs, workflow_id="customs-comparable")

    assert plain.manifest == with_flow.manifest
    assert with_flow.workflow_id == "customs-comparable"
    restored = RunSpec.model_validate(plain.model_dump(mode="json"))
    assert restored.workflow_id is None
