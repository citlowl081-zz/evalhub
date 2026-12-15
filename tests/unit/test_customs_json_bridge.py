from scripts.customs_json_bridge import assemble_sse


def test_assemble_sse_keeps_the_final_assistant_text() -> None:
    body = "\n".join(
        [
            "event: assistant_message",
            'data: {"message_id": "1", "delta": "可比"}',
            "",
            "event: assistant_message",
            'data: {"message_id": "1", "full_text": "可比企业已筛出"}',
            "",
        ]
    )
    assert assemble_sse(body) == "可比企业已筛出"


def test_assemble_sse_raises_when_the_stream_only_contains_an_error() -> None:
    body = "\n".join(
        [
            "event: error",
            'data: {"message": "未登录"}',
            "",
        ]
    )
    try:
        assemble_sse(body)
    except RuntimeError as exc:
        assert "未登录" in str(exc)
    else:
        raise AssertionError("error event should fail")
