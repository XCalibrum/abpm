# SPDX-License-Identifier: LicenseRef-ABPM
"""API danych: przełącznik na obiekcie, klienci client credentials, odczyt rekordów, OpenAPI, most."""

from __future__ import annotations

from typing import Any

from modules.external_api.tests.helpers import bearer, enable, login

FIELDS = [
    {"label": "Nazwa", "type": "text", "filterable": True},
    {"label": "Kwota", "type": "number"},
    {"label": "Tajne", "type": "text", "confidential": True},
]


async def _object(client, name: str, *, api: bool = True) -> dict[str, Any]:
    r = await client.post("/api/objects", json={"name": name, "fields": FIELDS})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    if (await client.get(f"/api/objects/{oid}")).json()["published_version"] is None:
        assert (await client.post(f"/api/objects/{oid}/publish", json={})).status_code == 200
    if api:
        r = await client.put(f"/api/objects/{oid}/api", json={"enabled": True})
        assert r.status_code == 200 and r.json()["api_enabled"], r.text
    return dict((await client.get(f"/api/objects/{oid}")).json())


async def _record(client, obj: dict[str, Any], name: str, amount: int) -> str:
    r = await client.post(
        f"/api/objects/{obj['id']}/records",
        json={"data": {"nazwa": name, "kwota": amount, "tajne": "sekret-1234"}},
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def _client(client, *objects: dict[str, Any], name: str = "ERP") -> dict[str, Any]:
    r = await client.post(
        "/api/ext/api-clients", json={"name": name, "object_ids": [o["id"] for o in objects]}
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


async def _token(client, made: dict[str, Any], prefix: str = "/api"):
    return await client.post(
        f"{prefix}/ext/oauth/token",
        data={"grant_type": "client_credentials"},
        auth=(made["client_id"], made["client_secret"]),
    )


async def _bearer(client, made: dict[str, Any]) -> dict[str, str]:
    r = await _token(client, made)
    assert r.status_code == 200, r.text
    assert r.json()["scope"] == "data.read" and "refresh_token" not in r.json()
    return bearer(r.json())


async def test_client_reads_only_its_enabled_objects(client):
    await enable(client)
    invoices = await _object(client, "Faktury")
    staff = await _object(client, "Pracownicy")
    closed = await _object(client, "Umowy", api=False)
    first = await _record(client, invoices, "Alfa", 10)
    await _record(client, invoices, "Beta", 200)
    made = await _client(client, invoices, closed)
    auth = await _bearer(client, made)

    listed = (await client.get("/api/ext/v1/objects", headers=auth)).json()["items"]
    assert [o["key"] for o in listed] == ["faktury"]
    page = (await client.get("/api/ext/v1/objects/faktury/records", headers=auth)).json()
    assert page["total"] == 2
    assert page["items"][0]["data"]["tajne"] != "sekret-1234"
    one = await client.get(f"/api/ext/v1/objects/{invoices['id']}/records/{first}", headers=auth)
    assert one.status_code == 200 and one.json()["data"]["nazwa"] == "Alfa"
    for other in (staff["key"], closed["key"], "nic"):
        r = await client.get(f"/api/ext/v1/objects/{other}/records", headers=auth)
        assert r.status_code == 404, other

    off = await client.put(f"/api/objects/{invoices['id']}/api", json={"enabled": False})
    assert off.status_code == 200
    r = await client.get("/api/ext/v1/objects/faktury/records", headers=auth)
    assert r.status_code == 404


async def test_filters_sort_and_pages(client):
    await enable(client)
    obj = await _object(client, "Faktury")
    for name, amount in (("Alfa", 10), ("Beta", 200), ("Gamma", 3000)):
        await _record(client, obj, name, amount)
    auth = await _bearer(client, await _client(client, obj))

    async def names(query: str) -> list[str]:
        r = await client.get(f"/api/ext/v1/objects/faktury/records?{query}", headers=auth)
        assert r.status_code == 200, r.text
        return [i["data"]["nazwa"] for i in r.json()["items"]]

    assert await names("filter=kwota:gt:50&sort=kwota") == ["Beta", "Gamma"]
    assert await names("filter=kwota:gt:50&filter=nazwa:contains:amm") == ["Gamma"]
    assert await names("sort=kwota&desc=true&limit=1&offset=1") == ["Beta"]
    assert await names("updated_after=2000-01-01T00:00:00Z&sort=nazwa&limit=1") == ["Alfa"]
    assert await names("updated_after=2999-01-01T00:00:00") == []
    for bad in (
        "filter=tajne:eq:x",
        "sort=tajne",
        "filter=kwota:gt:abc",
        "filter=zle",
        "sort=brak",
    ):
        r = await client.get(f"/api/ext/v1/objects/faktury/records?{bad}", headers=auth)
        assert r.status_code == 422, bad


async def test_openapi_describes_visible_objects(client):
    await enable(client)
    obj = await _object(client, "Faktury")
    await _object(client, "Pracownicy")
    made = await _client(client, obj)
    auth = await _bearer(client, made)
    doc = (await client.get("/api/ext/v1/data/openapi.json", headers=auth)).json()
    assert "/v1/objects/faktury/records" in doc["paths"]
    assert "/v1/objects/pracownicy/records" not in doc["paths"]
    assert doc["components"]["schemas"]["faktury"]["properties"]["data"]["properties"]["kwota"]
    assert "clientCredentials" in doc["components"]["securitySchemes"]["client"]["flows"]
    mine = await client.get(f"/api/ext/api-clients/{made['id']}/openapi.json")
    assert mine.json()["paths"].keys() == doc["paths"].keys()
    assert (await client.get("/api/ext/v1/data/openapi.json")).status_code == 401


async def test_secret_rotation_and_deletion_cut_access(client):
    await enable(client)
    obj = await _object(client, "Faktury")
    made = await _client(client, obj)
    auth = await _bearer(client, made)
    wrong = await _token(client, {**made, "client_secret": "zly"})
    assert wrong.status_code == 401 and wrong.json() == {"error": "invalid_client"}

    renewed = (await client.post(f"/api/ext/api-clients/{made['id']}/secret")).json()
    assert (await client.get("/api/ext/v1/objects", headers=auth)).status_code == 401
    assert (await _token(client, made)).status_code == 401
    auth = await _bearer(client, renewed)
    assert (await client.delete(f"/api/ext/api-clients/{made['id']}")).status_code == 204
    assert (await client.get("/api/ext/v1/objects", headers=auth)).status_code == 401


async def test_client_token_works_only_on_data_routes(client):
    await enable(client)
    made = await _client(client)
    auth = await _bearer(client, made)
    for path in ("me", "processes", "runs", "tasks"):
        r = await client.get(f"/api/ext/v1/{path}", headers=auth)
        assert r.status_code == 401, path
    code = await client.post(
        "/api/ext/oauth/token",
        data={"grant_type": "authorization_code", "client_id": made["client_id"], "code": "x"},
    )
    assert code.json() == {"error": "unauthorized_client"}
    desktop = await client.post(
        "/api/ext/oauth/token",
        data={"grant_type": "client_credentials", "client_id": "xbpm-desktop"},
    )
    assert desktop.json() == {"error": "unauthorized_client"}


async def test_person_with_data_read_scope_sees_enabled_objects(client):
    await enable(client)
    obj = await _object(client, "Faktury")
    await _object(client, "Umowy", api=False)
    record = await _record(client, obj, "Alfa", 10)
    auth = bearer(await login(client, scope="data.read"))
    listed = (await client.get("/api/ext/v1/objects", headers=auth)).json()["items"]
    assert [o["key"] for o in listed] == ["faktury"]
    r = await client.get(f"/api/ext/v1/objects/faktury/records/{record}", headers=auth)
    assert r.status_code == 200


async def test_reads_leave_trace_and_detach_removes_access(client):
    await enable(client)
    obj = await _object(client, "Faktury")
    record = await _record(client, obj, "Alfa", 10)
    made = await _client(client, obj)
    auth = await _bearer(client, made)
    await client.get("/api/ext/v1/objects/faktury/records", headers=auth)
    trail = (await client.get(f"/api/objects/{obj['id']}/records/{record}/access")).json()
    assert any(
        i["action"] == "object_record.read" and i["actor_type"] == "api" for i in trail["items"]
    )
    found = await client.get(f"/api/ext/api-clients?object_id={obj['id']}")
    assert [c["name"] for c in found.json()["items"]] == ["ERP"]
    r = await client.delete(f"/api/ext/api-clients/{made['id']}/objects/{obj['id']}")
    assert r.status_code == 204
    r = await client.get("/api/ext/v1/objects/faktury/records", headers=auth)
    assert r.status_code == 404


async def test_bridge_needs_its_switch(client):
    await enable(client, **{"triggers.bridge_enabled": True})
    obj = await _object(client, "Faktury")
    made = await _client(client, obj)
    assert (await _token(client, made, "/api/bridge")).status_code == 404
    await enable(client, **{"external_api.bridge": True})
    r = await _token(client, made, "/api/bridge")
    assert r.status_code == 200, r.text
    page = await client.get("/api/bridge/ext/v1/objects/faktury/records", headers=bearer(r.json()))
    assert page.status_code == 200
    assert (await client.get("/api/bridge/ext/api-clients")).status_code == 404


async def test_disabled_external_api_hides_data_routes(client):
    await enable(client)
    obj = await _object(client, "Faktury")
    auth = await _bearer(client, await _client(client, obj))
    r = await client.put("/api/settings/external_api.enabled", json={"value": False})
    assert r.status_code == 200
    assert (await client.get("/api/ext/v1/objects", headers=auth)).status_code == 404
