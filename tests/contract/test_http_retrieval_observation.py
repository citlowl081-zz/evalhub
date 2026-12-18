import pytest

from evalhub.adapters.http import _map_response


@pytest.mark.parametrize("mapping", ["data.items", {"items": "data.items"}])
@pytest.mark.parametrize("data", [{}, {"items": None}, {"items": {}}, {"items": ""}])
def test_missing_or_malformed_retrieval_is_not_a_measured_miss(mapping, data):
    observation = _map_response({"data": data}, {"response_mapping": {"retrieval": mapping}})
    assert observation.retrieval is None
    assert observation.error.code == "HTTP_RETRIEVAL_MAPPING"


def test_explicit_empty_retrieval_is_a_measured_miss():
    observation = _map_response(
        {"data": {"items": []}}, {"response_mapping": {"retrieval": "data.items"}}
    )
    assert observation.error is None
    assert observation.retrieval.items == []
