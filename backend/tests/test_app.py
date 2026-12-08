# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations


async def test_health_reports_database_and_version(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["checks"] == {"database": "ok"}
    assert body["version"]


async def test_responses_carry_security_headers(client):
    r = await client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


async def test_unknown_route_returns_human_error_format(client):
    r = await client.get("/api/nie-ma-takiej-trasy")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "http_error", "message": "Nie znaleziono.", "issues": []}}


async def test_nul_in_body_is_rejected_with_422(client):
    r = await client.post(
        "/api/health", content=b'{"a": "\\u0000"}', headers={"content-type": "application/json"}
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_failed"
