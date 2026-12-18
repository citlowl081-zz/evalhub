from unittest.mock import Mock

import pytest

from evalhub.adapters.http import _map_response
from evalhub.services.evalhub import EvalHubService


@pytest.mark.parametrize("code", [401, 403, 405, 302])
def test_http_errors_are_not_connection_success(monkeypatch, code):
    service = Mock()
    service.repository.get_target.return_value.adapter_config = {"endpoint": "https://example.org"}
    service.settings.allowed_target_hosts = ["example.org"]
    monkeypatch.setattr("evalhub.services.evalhub.EndpointPolicy.validate", Mock())
    client = Mock()
    client.return_value.__enter__ = Mock(return_value=client)
    client.return_value.__exit__ = Mock(return_value=False)
    client.get.return_value.status_code = code
    client.get.return_value.elapsed.total_seconds.return_value = 0
    monkeypatch.setattr("evalhub.services.evalhub.httpx.Client", client)
    assert EvalHubService.test_target_connection(service, "v")["status"] == "FAILED"


@pytest.mark.parametrize("mapping", [{"initialItems": "hits"}, {"items": ""}, {"items": "missing"}])
def test_missing_ranked_items_are_not_empty_hits(mapping):
    result = _map_response({"hits": []}, {"response_mapping": {"retrieval": mapping}})
    assert result.error and result.error.code == "HTTP_RETRIEVAL_MAPPING"


def test_collected_empty_hits_are_valid():
    result = _map_response({"hits": []}, {"response_mapping": {"retrieval": {"items": "hits"}}})
    assert result.error is None and result.retrieval.items == []
