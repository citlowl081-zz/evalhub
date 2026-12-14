import pytest

from evalhub.application.scoring_standards import prompt_problems, require_scoring_case_type


def test_scoring_prompt_requires_the_three_placeholders() -> None:
    assert prompt_problems("只看 {output}") is not None
    assert prompt_problems("任务 {input}\n标准 {expected}\n输出 {output}") is None
    assert prompt_problems("使用 {answer}") is not None


def test_scoring_case_type_rejects_unknown_lanes() -> None:
    assert require_scoring_case_type("AGENT") == "AGENT"
    with pytest.raises(ValueError):
        require_scoring_case_type("TARGET")
