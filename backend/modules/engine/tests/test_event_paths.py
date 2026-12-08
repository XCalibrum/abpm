# SPDX-License-Identifier: LicenseRef-ABPM
"""Źródła wartości po ścieżce z JSON zdarzenia (zdarzenie ze zmyślonego sklepu)."""

from __future__ import annotations

import asyncio

from modules.engine.tests.shop import order
from modules.engine.tests.test_engine import _agent, _edge, _end, _process
from modules.engine.tests.test_engine_objects import _pub


async def test_event_payload_paths_and_array_rows_feed_object_steps(client, container):
    obj = {
        "name": "Klient",
        "fields": [
            {"label": "Numer firmy", "type": "text", "required": True, "unique": True},
            {"label": "Nazwa", "type": "text"},
        ],
    }
    cards = {
        "name": "Pozycja",
        "fields": [
            {"label": "Zamówienie", "type": "text", "required": True},
            {"label": "Akcja", "type": "text"},
            {"label": "Typ", "type": "text"},
            {"label": "Pilne", "type": "boolean"},
        ],
    }
    client_id = (await client.post("/api/objects", json=obj)).json()["id"]
    card_id = (await client.post("/api/objects", json=cards)).json()["id"]
    for oid in (client_id, card_id):
        await client.post(f"/api/objects/{oid}/publish", json={})
    agent = await _agent(client, "Agent")
    spec = {
        "name": "Przyjęcie",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "klient",
                "pool": "system",
                "kind": "object_save",
                "title": "Klient",
                "object_id": client_id,
                "record_mode": "upsert",
                "record_key": "numer_firmy",
                "record_map": {
                    "numer_firmy": "input:customer.company.companyNumber",
                    "nazwa": "input:customer.company.companyName",
                },
            },
            {
                "id": "pozycje",
                "pool": "system",
                "kind": "object_save",
                "title": "Pozycje",
                "object_id": card_id,
                "record_rows": "input:customer.orderCase.caseItem",
                "record_map": {
                    "zamowienie": "input:customer.orderCase.orderNumber",
                    "akcja": "row:action",
                    "typ": "row:type",
                    "pilne": "row:express",
                },
            },
            _end(),
        ],
        "edges": [_edge(1, "klient", "pozycje"), _edge(2, "pozycje", "end")],
        "start": "klient",
        "trigger": {"kind": "event", "event": "order.received"},
    }
    await _process(client, spec)
    hook = (
        await client.post(
            "/api/trigger-services",
            json={"name": "Sklep", "kind": "webhook", "event_name": "order.received"},
        )
    ).json()
    url = f"/api/trigger-services/{hook['id']}/test-event"
    r = await client.post(url, json={"payload": order()})
    assert r.status_code == 202, r.text
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = (await client.get("/api/process-runs")).json()["items"]
    assert len(runs) == 1
    await container.engine.wait(runs[0]["id"])
    run = (await client.get(f"/api/process-runs/{runs[0]['id']}")).json()
    assert run["status"] == "succeeded", run
    rows = (await client.get(f"/api/objects/{client_id}/records")).json()["items"]
    assert [x["data"] for x in rows] == [{"numer_firmy": "00000001", "nazwa": "Przykładowa Firma"}]
    items = (await client.get(f"/api/objects/{card_id}/records")).json()["items"]
    assert [x["data"] for x in items] == [
        {
            "zamowienie": "ZAM-000001",
            "akcja": "Nowa karta",
            "typ": "Zwykła",
            "pilne": True,
        }
    ]


async def test_path_source_is_valid_also_for_subprocess_started_processes(client):
    obj = {"name": "Kk", "fields": [{"label": "Numer", "type": "text"}]}
    oid = (await client.post("/api/objects", json=obj)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    agent = await _agent(client, "Agent")
    spec = {
        "name": "Zły",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "z",
                "pool": "system",
                "kind": "object_save",
                "title": "Z",
                "object_id": oid,
                "record_map": {"numer": "input:a.b"},
            },
            _end(),
        ],
        "edges": [_edge(1, "z", "end")],
        "start": "z",
    }
    pid = (await client.post("/api/processes", json={"name": "Zły"})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    await _pub(client, pid)
    assert r.json()["ready"], r.json()["issues"]


async def test_retry_starts_the_same_process_again_with_the_same_event(client, container):
    obj = {"name": "Zdarzenie", "fields": [{"label": "Numer", "type": "text"}]}
    oid = (await client.post("/api/objects", json=obj)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    agent = await _agent(client, "Agent")
    spec = {
        "name": "Zapis numeru",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "z",
                "pool": "system",
                "kind": "object_save",
                "title": "Zapis",
                "object_id": oid,
                "record_map": {"numer": "input:customer.orderCase.orderNumber"},
            },
            _end(),
        ],
        "edges": [_edge(1, "z", "end")],
        "start": "z",
        "trigger": {"kind": "event", "event": "order.retry"},
    }
    await _process(client, spec)
    hook = (
        await client.post(
            "/api/trigger-services",
            json={"name": "Sklep", "kind": "webhook", "event_name": "order.retry"},
        )
    ).json()
    url = f"/api/trigger-services/{hook['id']}/test-event"
    assert (await client.post(url, json={"payload": order()})).status_code == 202
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    first = (await client.get("/api/process-runs")).json()["items"][0]["id"]
    await container.engine.wait(first)

    again = await client.post(f"/api/process-runs/{first}/retry")
    assert again.status_code == 201, again.text
    assert again.json()["id"] != first
    await container.engine.wait(again.json()["id"])
    rows = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert [x["data"]["numer"] for x in rows] == ["ZAM-000001", "ZAM-000001"]
