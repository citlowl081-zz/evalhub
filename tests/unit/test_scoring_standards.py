import pytest

from evalhub.application.scoring_standards import (
    one_standard,
    prompt_problems,
    require_scoring_case_type,
)


def test_scoring_prompt_requires_the_three_placeholders() -> None:
    assert prompt_problems("只看 {output}") is not None
    assert prompt_problems("任务 {input}\n标准 {expected}\n输出 {output}") is None
    assert prompt_problems("使用 {answer}") is not None


@pytest.mark.parametrize(
    "stray",
    ["标准答案可能为空（null 或 {}）。", "第 {0} 项", "单个 { 括号", "单个 } 括号", "{ input }"],
)
def test_scoring_prompt_rejects_braces_str_format_cannot_fill(stray: str) -> None:
    template = f"{stray}\n任务 {{input}}\n标准 {{expected}}\n输出 {{output}}"
    assert prompt_problems(template) is not None


def test_scoring_prompt_accepts_escaped_braces_and_fills() -> None:
    template = '返回 {{"score": 1}}，空答案写作 {{}}。\n{input}\n{expected}\n{output}'
    assert prompt_problems(template) is None
    assert "{}" in template.format(input="i", expected="e", output="o")


def test_one_system_keeps_a_single_prompt() -> None:
    with pytest.raises(ValueError, match="还没有"):
        one_standard([], "AGENT")
    with pytest.raises(ValueError, match="只能保留一条"):
        one_standard([{"caseType": "AGENT"}, {"caseType": "AGENT"}], "AGENT")
    chosen = one_standard(
        [{"caseType": "RAG", "id": "a"}, {"caseType": "AGENT", "id": "b"}],
        "AGENT",
    )
    assert chosen["id"] == "b"


def test_scoring_case_type_rejects_unknown_lanes() -> None:
    assert require_scoring_case_type("AGENT") == "AGENT"
    with pytest.raises(ValueError):
        require_scoring_case_type("TARGET")
