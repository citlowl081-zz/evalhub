from __future__ import annotations

import httpx

from evalhub.services.evalhub import _http_probe


def test_http_probe_accepts_only_success_statuses() -> None:
    assert _http_probe(httpx.Response(200))["status"] == "PASSED"
    denied = _http_probe(httpx.Response(401))
    assert denied["status"] == "FAILED"
    assert denied["httpStatus"] == 401
    assert _http_probe(httpx.Response(500))["status"] == "FAILED"
