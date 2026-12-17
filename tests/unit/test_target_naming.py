from evalhub.application.target_naming import (
    canonical_run_title,
    canonical_target_name,
    target_type_label,
)


def test_target_type_labels_use_product_language() -> None:
    assert target_type_label("RAG") == "知识库"
    assert target_type_label("AGENT") == "Agent"
    assert target_type_label("LLM") == "通用 LLM"


def test_legacy_target_names_are_normalized_without_adapter_noise() -> None:
    assert canonical_target_name("rag-target", "RAG") == "知识库 · 内置示例"
    assert canonical_target_name("Modular RAG · 知识库查询", "RAG") == "知识库 · 查询服务"
    assert canonical_target_name("Modular RAG · MCP Skills", "RAG") == "知识库 · MCP Skills"
    assert canonical_target_name("电气知识库 · 质量管理", "RAG") == "知识库 · 质量管理"
    assert canonical_target_name("脚本 Agent 确定性 Demo", "AGENT") == "Agent · 内置示例"


def test_new_business_names_are_prefixed_with_the_canonical_type() -> None:
    assert canonical_target_name("质量管理", "RAG") == "知识库 · 质量管理"
    assert canonical_target_name("知识库 · 质量管理", "RAG") == "知识库 · 质量管理"
    assert canonical_target_name("海关后台", "AGENT") == "Agent · 海关后台"


def test_run_title_uses_canonical_target_version_and_plan() -> None:
    assert (
        canonical_run_title(
            pipeline_code="PL-0003",
            target_display_name="知识库 · 质量管理",
            target_version=2,
            plan_name="检索评测",
        )
        == "PL-0003 · 知识库 · 质量管理 v2 · 检索评测"
    )
