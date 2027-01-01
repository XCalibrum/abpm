# SPDX-License-Identifier: LicenseRef-ABPM
"""Interfejs obiektu zewnętrznego: dopiero komplet metod czyni zwykłą usługę źródłem obiektów."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.core.outbound import HttpFactory
from modules.services import connectors
from modules.services.tests.test_connectors import _allow


def _method(key: str, reads: bool, skippable: bool = True) -> dict[str, Any]:
    label = {"pl": key, "en": key}
    return {
        "key": key,
        "label": label,
        "hint": label,
        "required": True,
        "reads": reads,
        "skippable": skippable,
    }


class Port:
    """Mała atrapa dodatku: lista i dodawanie."""

    def methods(self) -> list[dict[str, Any]]:
        return [_method("list", True, False), _method("create", False)]

    def problems(self, interface: dict[str, Any], _operations: dict[str, Any]) -> dict[str, str]:
        return {} if interface.get("key") else {"key": "Wskaż pole."}

    def suggest(self, operations: dict[str, Any]) -> list[dict[str, Any]]:
        return [{"name": "Klienci", "methods": {"list": {"operation": next(iter(operations))}}}]

    def guess(self, _op: dict[str, Any]) -> dict[str, Any]:
        return {"paging": "none"}

    def open(self, interfaces: list[dict[str, Any]], _operations: Any, call: Any) -> Any:
        return Table(interfaces, call)


class Table:
    def __init__(self, interfaces: list[dict[str, Any]], call: Any) -> None:
        self.interfaces, self.call = interfaces, call

    async def resources(self, _conn: Any, _q: str, _limit: int, _offset: int) -> dict[str, Any]:
        items = [
            {"name": i["id"], "kind": "interface", "description": i["name"]}
            for i in self.interfaces
            if i["ready"]
        ]
        return {"items": items, "total": len(items)}

    async def describe(self, _conn: Any, name: str) -> dict[str, Any]:
        bound = next(i for i in self.interfaces if i["id"] == name)["methods"]["list"]
        _status, rows = await self.call(bound["operation"], {})
        return {
            "columns": [{"name": k, "type": "text"} for k in rows[0]],
            "key": ["id"],
            "writes": ["insert"],
        }


@pytest.fixture
def port(container, monkeypatch):
    class Source:
        found: Any = Port()

        def connectors(self) -> dict[str, Any]:
            return {}

        def object_interface(self) -> Any:
            return self.found

    source = Source()
    monkeypatch.setattr(connectors, "PROVIDERS", [source])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/zle":
            return httpx.Response(500, json={"error": "awaria"})
        return httpx.Response(200, json=[{"id": "1", "name": "Anna Próbna"}])

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    _allow(container, "crm.example.com")
    return source


async def _service(client) -> dict[str, Any]:
    svc = (
        await client.post(
            "/api/services", json={"name": "CRM", "base_url": "https://crm.example.com"}
        )
    ).json()
    for name, method, path in (
        ("lista", "GET", "/klienci"),
        ("dodaj", "POST", "/klienci"),
        ("zla", "GET", "/zle"),
    ):
        operation = {"title": name, "method": method, "path": path, "read_only": method == "GET"}
        r = await client.post(
            f"/api/services/{svc['id']}/operations", json={"name": name, "operation": operation}
        )
        assert r.status_code == 201, r.text
    return svc


async def _sources(client) -> list[str]:
    return [
        s["name"] for s in (await client.get("/api/services?format=object_source")).json()["items"]
    ]


async def test_service_becomes_a_source_only_with_every_method(client, port):
    svc = await _service(client)
    url = f"/api/services/{svc['id']}/interfaces"
    assert [
        m["key"] for m in (await client.get("/api/services/object-interface")).json()["methods"]
    ] == ["list", "create"]
    seen = (await client.get(f"{url}/suggestions")).json()
    assert seen["items"][0]["name"] == "Klienci" and seen["guesses"]["lista"] == {"paging": "none"}
    body = {"name": "Klienci ważni", "key": "id", "methods": {"list": {"operation": "lista"}}}
    made = await client.post(url, json=body)
    assert made.status_code == 201, made.text
    saved = made.json()["interfaces"][0]
    assert (
        saved["id"] == "klienci_wazni"
        and not saved["ready"]
        and set(saved["problems"]) == {"create"}
    )
    assert await _sources(client) == []
    assert (await client.get(f"/api/services/{svc['id']}/resources")).json()["total"] == 0
    body["methods"]["create"] = {"operation": "dodaj"}
    assert (await client.put(f"{url}/klienci_wazni", json=body)).json()["interfaces"][0]["ready"]
    assert await _sources(client) == ["CRM"]
    # system może nie mieć zapisu, ale ktoś musi to powiedzieć
    body["methods"]["create"] = {"unsupported": True}
    assert (await client.put(f"{url}/klienci_wazni", json=body)).json()["interfaces"][0]["ready"]
    assert (await client.post(url, json=body)).status_code == 422
    # zapis ustawień usługi nie gubi interfejsu, a wyłączona operacja odbiera mu komplet
    kept = await client.patch(
        f"/api/services/{svc['id']}", json={"settings": {**svc["settings"], "external_data": True}}
    )
    assert kept.status_code == 200 and kept.json()["interfaces"][0]["ready"]
    await client.patch(
        f"/api/services/{svc['id']}", json={"operations": {"lista": {"enabled": False}}}
    )
    assert await _sources(client) == []
    assert (await client.delete(f"{url}/klienci_wazni")).status_code == 204
    assert (await client.get(f"/api/services/{svc['id']}")).json()["interfaces"] == []


async def test_wrong_operation_and_missing_addon_are_explained(client, port):
    svc = await _service(client)
    url = f"/api/services/{svc['id']}/interfaces"
    body = {
        "name": "K",
        "key": "id",
        "methods": {"list": {"operation": "dodaj"}, "create": {"operation": "lista"}},
    }
    found = (await client.post(url, json=body)).json()["interfaces"][0]["problems"]
    assert "Tylko odczyt" in found["list"] and "tylko czyta" in found["create"]
    port.found = None
    assert (await client.get("/api/services/object-interface")).json() == {"methods": []}
    r = await client.post(url, json=body)
    assert r.status_code == 409 and "Analyst" in r.json()["error"]["message"]
    assert (await client.get(f"/api/services/{svc['id']}")).json()["interfaces"] == []


async def test_trying_reads_without_saving_and_object_cannot_write_what_system_lacks(client, port):
    svc = await _service(client)
    url = f"/api/services/{svc['id']}/interfaces"
    interface = {"name": "Klienci", "methods": {"list": {"operation": "lista"}}}
    seen = await client.post(f"{url}/try", json={"interface": interface})
    assert seen.status_code == 200, seen.text
    assert seen.json()["key"] == ["id"] and seen.json()["writes"] == ["insert"]
    assert (await client.get(f"/api/services/{svc['id']}")).json()["interfaces"] == []
    bad = await client.post(
        f"{url}/try", json={"interface": {"name": "K", "methods": {"list": {"operation": "zla"}}}}
    )
    assert bad.status_code >= 400 and "kod 500" in bad.json()["error"]["message"]
    await client.post(
        url,
        json={
            **interface,
            "key": "id",
            "methods": {**interface["methods"], "create": {"operation": "dodaj"}},
        },
    )
    source = {"service_id": svc["id"], "resource": "klienci", "key": ["id"]}
    fields = [{"label": "Nazwa", "type": "text", "column": "name"}]
    refused = await client.post(
        "/api/objects",
        json={"name": "Klient", "fields": fields, "external": {**source, "allow_delete": True}},
    )
    assert refused.status_code == 422 and "nie ma usuwania" in refused.json()["error"]["message"]
    made = await client.post(
        "/api/objects",
        json={"name": "Klient", "fields": fields, "external": {**source, "allow_create": True}},
    )
    assert made.status_code == 201, made.text
