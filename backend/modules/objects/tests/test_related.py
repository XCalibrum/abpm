# SPDX-License-Identifier: LicenseRef-ABPM
"""Listy powiązane: kandydaci, walidacja, rekordy podrzędne przez filtr, usunięte pole i obiekt."""

from __future__ import annotations

import json


async def _published(client, name: str, fields: list[dict]) -> str:
    r = await client.post("/api/objects", json={"name": name, "fields": fields})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    return oid


async def _pair(client) -> tuple[str, str]:
    parent = await _published(client, "Klient", [{"label": "Nazwa", "type": "text"}])
    child = await _published(
        client,
        "Zamówienie",
        [
            {"label": "Numer", "type": "text"},
            {"label": "Klient", "type": "reference", "ref_object": parent},
        ],
    )
    return parent, child


def _spec(child: str, **over):
    return {
        "name": "Zamówienia",
        "child_object_id": child,
        "field": "klient",
        "columns": [{"field": "numer", "link": True}, {"field": "klient"}],
        **over,
    }


async def _record(client, oid: str, **data) -> str:
    r = await client.post(f"/api/objects/{oid}/records", json={"data": data})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_related_list_shows_child_records(client):
    parent, child = await _pair(client)
    found = (await client.get(f"/api/objects/{parent}/related-candidates")).json()["items"]
    assert [(c["object_id"], c["field"]) for c in found] == [(child, "klient")]

    r = await client.post(f"/api/objects/{parent}/related-lists", json=_spec(child))
    assert r.status_code == 201, r.text
    saved = r.json()
    assert saved["child_name"] == "Zamówienie" and saved["broken"] is False
    assert saved["columns"] == [
        {"field": "numer", "link": True},
        {"field": "klient", "link": False},
    ]
    assert saved["run_action"] is True

    a = await _record(client, parent, nazwa="Acme")
    b = await _record(client, parent, nazwa="Beta")
    await _record(client, child, numer="Z/1", klient=a)
    await _record(client, child, numer="Z/2", klient=b)
    where = json.dumps({"op": "and", "items": [{"field": "klient", "op": "eq", "value": a}]})
    page = (await client.get(f"/api/objects/{child}/records", params={"filters": where})).json()
    assert page["total"] == 1 and page["items"][0]["data"]["numer"] == "Z/1"
    assert page["refs"]["klient"] == {a: "Acme"}


async def test_related_list_validation_update_and_delete(client):
    parent, child = await _pair(client)
    url = f"/api/objects/{parent}/related-lists"
    for body, path in (
        (_spec(child, field="numer"), "field"),
        (_spec(parent), "field"),
        (_spec(child, columns=[{"field": "brak"}]), "columns"),
        (_spec(child, columns=[{"field": "numer"}, {"field": "numer"}]), "columns"),
    ):
        r = await client.post(url, json=body)
        assert r.status_code == 422 and r.json()["error"]["issues"][0]["path"] == path, r.text

    lid = (await client.post(url, json=_spec(child))).json()["id"]
    dup = await client.post(url, json=_spec(child, name="zamówienia"))
    assert dup.status_code == 422 and dup.json()["error"]["issues"][0]["path"] == "name"
    r = await client.put(f"{url}/{lid}", json=_spec(child, run_action=False))
    assert r.status_code == 200 and r.json()["run_action"] is False
    assert (await client.delete(f"{url}/{lid}")).status_code == 204
    assert (await client.get(url)).json() == {"items": []}


async def test_related_list_survives_removed_field_and_goes_with_child(client):
    parent, child = await _pair(client)
    url = f"/api/objects/{parent}/related-lists"
    await client.post(url, json=_spec(child))
    detail = (await client.get(f"/api/objects/{child}")).json()
    only_number = [f for f in detail["fields"] if f["key"] == "numer"]
    r = await client.put(
        f"/api/objects/{child}", json={"name": "Zamówienie", "fields": only_number}
    )
    assert r.status_code == 200, r.text
    await client.post(f"/api/objects/{child}/publish", json={})
    item = (await client.get(url)).json()["items"][0]
    assert item["broken"] is True and [c["field"] for c in item["columns"]] == ["numer"]

    assert (await client.delete(f"/api/objects/{child}")).status_code == 204
    assert (await client.get(url)).json() == {"items": []}
