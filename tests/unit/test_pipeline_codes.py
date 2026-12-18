from evalhub.application.pipeline_codes import assign_pipeline_codes


def test_pipeline_code_follows_creation_order() -> None:
    rows = [
        {"id": "b", "name": "海关可比分析", "createdAt": "2026-12-15T10:00:00+00:00"},
        {"id": "a", "name": "海关可比分析", "createdAt": "2026-12-15T09:00:00+00:00"},
        {"id": "c", "name": "海关可比分析", "createdAt": "2026-12-15T10:00:00+00:00"},
    ]
    assign_pipeline_codes(rows)
    by_id = {row["id"]: row["pipelineCode"] for row in rows}
    assert by_id == {"a": "PL-0001", "b": "PL-0002", "c": "PL-0003"}
