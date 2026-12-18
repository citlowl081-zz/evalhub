from types import SimpleNamespace

import httpx
import pytest

from evalhub.services.electric import connect


@pytest.mark.asyncio
async def test_connector(monkeypatch):
    service = SimpleNamespace(
        repository=SimpleNamespace(project_id="electric"),
        settings=SimpleNamespace(allowed_target_hosts={"localhost"}, allow_private_targets=True),
    )
    monkeypatch.setenv("EVALHUB_ELECTRIC_PROJECT_ID", "electric")
    monkeypatch.setenv("EVALHUB_ELECTRIC_BASE", "http://localhost:58120")
    monkeypatch.setenv("EVALHUB_ELECTRIC_PRIVATE", "true")
    monkeypatch.delenv("ELECTRIC_KB_EVAL_TOKEN", raising=False)
    assert (await connect(service))["status"] == "未配置"
    monkeypatch.setenv("ELECTRIC_KB_EVAL_TOKEN", "fixture")

    async def get(*args, **kwargs):
        return httpx.Response(200, json={"data": [{"id": "A", "name": "示例"}]})

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    assert (await connect(service))["status"] == "已连接"
    assert (await connect(service, "B", "test"))["status"] == "知识库不可用"
    service.repository.project_id = "customs"
    assert (await connect(service))["status"] == "未配置"
