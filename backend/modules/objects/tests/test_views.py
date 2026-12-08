# SPDX-License-Identifier: LicenseRef-ABPM
"""Widoki list rekordów: walidacja, filtr widoku z filtrem użytkownika, paginacja, CSV z kolumnami."""

from __future__ import annotations

import json

from modules.objects.tests.test_records import _obj, _rec


async def _view(client, oid: str, **body):
    spec = {"name": "Duzi", "columns": ["obrot", "nazwa_firmy"], **body}
    return await client.post(f"/api/objects/{oid}/views", json=spec)


async def test_view_filters_records_with_user_filter_and_pagination(client):
    oid = await _obj(client)
    for i in range(5):
        await _rec(client, oid, nazwa_firmy=f"Firma {i}", obrot=i * 100, segment="A")
    where = {"op": "and", "items": [{"field": "obrot", "op": "gte", "value": 200}]}
    r = await _view(client, oid, filters=where)
    assert r.status_code == 201, r.text
    view = r.json()
    assert view["run_action"] is True and view["filters"] == where

    url = f"/api/objects/{oid}/records?view={view['id']}"
    page = (await client.get(f"{url}&limit=2&offset=2")).json()
    assert page["total"] == 3 and len(page["items"]) == 1
    extra = json.dumps({"op": "and", "items": [{"field": "obrot", "op": "lt", "value": 400}]})
    both = (await client.get(url, params={"view": view["id"], "filters": extra})).json()
    assert sorted(i["data"]["obrot"] for i in both["items"]) == [200, 300]

    csv = await client.get(f"/api/objects/{oid}/records.csv?view={view['id']}")
    lines = csv.text.lstrip("﻿").splitlines()
    assert lines[0] == "Obrót;Nazwa firmy" and len(lines) == 4


async def test_view_validation_update_and_delete(client):
    oid = await _obj(client)
    bad = await _view(client, oid, columns=["brak"])
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["path"] == "columns"
    filters = {"op": "and", "items": [{"field": "brak", "value": 1}]}
    bad = await _view(client, oid, filters=filters)
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["path"] == "filters"

    vid = (await _view(client, oid)).json()["id"]
    dup = await _view(client, oid, name="duzi")
    assert dup.status_code == 422 and dup.json()["error"]["issues"][0]["path"] == "name"
    spec = {"name": "Duzi", "columns": ["nazwa_firmy"], "run_action": False}
    r = await client.put(f"/api/objects/{oid}/views/{vid}", json=spec)
    assert r.status_code == 200 and r.json()["run_action"] is False

    assert (await client.delete(f"/api/objects/{oid}/views/{vid}")).status_code == 204
    assert (await client.get(f"/api/objects/{oid}/views")).json() == {"items": []}
    assert (await client.get(f"/api/objects/{oid}/records?view={vid}")).status_code == 404
