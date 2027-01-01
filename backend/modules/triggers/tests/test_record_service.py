# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa „Rekord zewnętrzny”: zakłada ją pole daty zmiany obiektu zewnętrznego, a odpytanie startuje procesy."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta

from app.core.db import utcnow
from modules.objects.tests.test_external_objects import _object, shop  # noqa: F401
from modules.triggers.tests.test_triggers import INPUTS, _runs, _setup


async def _service(client, object_id: str) -> dict | None:
    items = (await client.get("/api/trigger-services")).json()["items"]
    return next((i for i in items if i.get("object_id") == object_id), None)


_DAYS = [0]


async def _tick(container) -> int:
    # kolejne odpytanie bez czekania na odstęp
    _DAYS[0] += 1
    return await container.triggers.record_tick(utcnow() + timedelta(days=_DAYS[0]))


async def test_changed_records_start_process_once(client, container, shop):  # noqa: F811
    # w próbnej bazie daty zapisu mają ten sam układ co wartości warunku
    shop.db.execute("UPDATE orders SET placed = replace(placed, ' ', 'T')")
    await _setup(client, container, {"kind": "event", "event": "rekord: Zamówienia"}, INPUTS)
    orders = await _object(client, shop, "orders", "Zamówienia")
    assert await _service(client, orders["id"]) is None
    url = f"/api/objects/{orders['id']}/external"
    bad = await client.put(url, json={**orders["external"], "changed_field": "city"})
    assert bad.status_code == 422 and "typu data" in bad.text
    r = await client.put(url, json={**orders["external"], "changed_field": "placed"})
    assert r.status_code == 200, r.text
    svc = await _service(client, orders["id"])
    assert svc is not None and svc["kind"] == "record" and svc["event_name"] == "rekord: Zamówienia"
    assert svc["record"]["object_name"] == "Zamówienia" and svc["record"]["field"] == "placed"

    # pierwsze odpytanie tylko zapamiętuje najnowszą zmianę
    assert await container.triggers.record_tick() == 0
    detail = (await client.get(f"/api/trigger-services/{svc['id']}")).json()
    assert detail["record"]["mark"] == "2026-03-03T10:30"
    assert await _tick(container) == 0

    shop.db.execute("UPDATE orders SET city = 'Sopot', placed = '2026-03-05T09:00:00' WHERE id = 2")
    assert await _tick(container) == 1
    assert await _tick(container) == 0  # ten sam rekord z tą samą datą nie startuje drugi raz
    await asyncio.sleep(0.3)
    runs = await _runs(client)
    assert len(runs) == 1
    events = (await client.get(f"/api/trigger-services/{svc['id']}/events")).json()["items"]
    assert [e["payload"]["city"] for e in events] == ["Sopot"]
    assert events[0]["payload"]["rekord_id"].startswith("ext_")


async def test_interval_is_the_only_setting_and_object_owns_the_service(client, container, shop):  # noqa: F811
    orders = await _object(client, shop, "orders", "Zamówienia", changed_field="placed")
    svc = await _service(client, orders["id"])
    assert svc is not None and svc["config"]["interval_minutes"] == 5
    url = f"/api/trigger-services/{svc['id']}"
    body = {"name": "Zmiany zamówień", "event_name": "zamowienie", "enabled": True}
    bad = await client.put(url, json={**body, "config": {"interval_minutes": 0}})
    assert bad.status_code == 422
    r = await client.put(url, json={**body, "config": {"interval_minutes": 15, "field": "city"}})
    assert r.status_code == 200, r.text
    assert r.json()["config"] == {"field": "placed", "interval_minutes": 15}
    assert (await client.delete(url)).status_code == 422
    # wyczyszczone pole usuwa usługę
    ext = f"/api/objects/{orders['id']}/external"
    assert (
        await client.put(ext, json={**orders["external"], "changed_field": ""})
    ).status_code == 200
    assert await _service(client, orders["id"]) is None
    await client.put(ext, json={**orders["external"], "changed_field": "placed"})
    assert await _service(client, orders["id"]) is not None
    assert (await client.delete(f"/api/objects/{orders['id']}")).status_code == 204
    assert await _service(client, orders["id"]) is None


async def test_builder_sets_interval_only_for_record_service(client, container, shop):  # noqa: F811
    from modules.builder.tests.test_builder_resources import _call, _headers

    orders = await _object(client, shop, "orders", "Zamówienia", changed_field="placed")
    svc = await _service(client, orders["id"])
    assert svc is not None
    h = await _headers(container, client)
    err, text = await _call(
        client, h, "builder_set_record_interval", id=svc["id"], interval_minutes=30
    )
    assert not err, text
    assert json.loads(text)["interval_minutes"] == 30 and json.loads(text)["field"] == "placed"
    err, text = await _call(
        client, h, "builder_set_record_interval", id=svc["id"], interval_minutes=0
    )
    assert err
    err, text = await _call(
        client, h, "builder_create_trigger", name="Hak", kind="webhook", event_name="x"
    )
    assert not err, text
    err, text = await _call(
        client, h, "builder_set_record_interval", id=json.loads(text)["id"], interval_minutes=5
    )
    assert err and "Rekord zewnętrzny" in text
