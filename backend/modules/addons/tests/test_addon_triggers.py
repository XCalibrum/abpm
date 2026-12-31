# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługi wyzwalające z dodatku: zdarzenie ze strumienia uruchamia proces, a źródło zmienia tylko dodatek."""

from __future__ import annotations

import asyncio
import io
import json
import zipfile

import pytest
from sqlalchemy import select

from modules.triggers.models import TriggerEvent
from modules.triggers.tests.test_triggers import INPUTS, _setup

CODE = """
import asyncio
from fastapi import APIRouter, Depends

def create(host):
    router = APIRouter()

    @router.post("/save")
    async def save(trigger_id: str | None = None, p=Depends(host.admin), s=Depends(host.db_session)):
        ident = await host.save_trigger(
            s, p, trigger_id=trigger_id, name="Przycisk", event_name="przycisk",
            source={"device": "d1"}, label="Mysz", path="d1", sample={"klient": "ACME"})
        await s.commit()
        return {"id": ident, "all": await host.triggers(s)}

    @router.post("/remove")
    async def remove(trigger_id: str, p=Depends(host.admin), s=Depends(host.db_session)):
        await host.delete_trigger(s, trigger_id)
        await s.commit()

    async def stream(source):
        yield None
        yield {"klient": "VERSION", "device": source["device"]}
        await asyncio.Event().wait()

    router.trigger_stream = stream
    return router
"""


def package(version: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        manifest = {"id": "demo", "module": "demo_events", "api_version": 1, "version": version}
        z.writestr("addon.json", json.dumps({**manifest, "triggers": {"pl": "Urządzenie"}}))
        z.writestr("python/demo_events/__init__.py", CODE.replace("VERSION", version))
    return out.getvalue()


@pytest.fixture
async def service_id(client, container):
    container.triggers.retry_delay = 0.01
    installed = await client.post("/api/addons/upload", content=package("pierwsza"))
    assert installed.status_code == 200, installed.text
    assert installed.json()["triggers"] == {"pl": "Urządzenie"}
    saved = await client.post("/api/x/demo/save")
    assert saved.status_code == 200, saved.text
    assert [t["id"] for t in saved.json()["all"]] == [saved.json()["id"]]
    return saved.json()["id"]


async def _payloads(container, count: int) -> list[TriggerEvent]:
    rows: list[TriggerEvent] = []
    for _ in range(100):
        await asyncio.sleep(0.02)
        async with container.db.sessionmaker() as s:
            rows = list(await s.scalars(select(TriggerEvent).order_by(TriggerEvent.received_at)))
        if len(rows) >= count and all(r.status != "pending" for r in rows):
            break
    return rows


async def test_event_starts_process_and_update_restarts_the_source(client, container, service_id):
    await _setup(client, container, {"kind": "event", "event": "przycisk"}, INPUTS)
    await container.triggers.reconcile_consumers()
    first = await _payloads(container, 1)
    assert [(e.status, e.method, e.payload["klient"]) for e in first] == [
        ("done", "DEMO", "pierwsza")
    ]
    assert first[0].runs
    svc = (await client.get(f"/api/trigger-services/{service_id}")).json()
    assert svc["kind"] == "addon" and svc["listener"]["state"] == "connected"

    await container.triggers.reconcile_consumers()  # bez zmian słuchacz zostaje
    assert (await client.post("/api/addons/upload", content=package("druga"))).status_code == 200
    await container.triggers.reconcile_consumers()
    assert [e.payload["klient"] for e in await _payloads(container, 2)] == ["pierwsza", "druga"]

    sent = await client.post(
        f"/api/trigger-services/{service_id}/test-event", json={"payload": {"klient": "ręcznie"}}
    )
    assert sent.status_code == 202, sent.text
    assert (await _payloads(container, 3))[2].method == "TEST"


async def test_list_filter_tells_addons_apart(client, service_id):
    hook = await client.post(
        "/api/trigger-services", json={"name": "Hook", "kind": "webhook", "event_name": "e"}
    )
    assert hook.status_code == 201, hook.text

    async def names(kind: str) -> list[str]:
        listed = (await client.get("/api/trigger-services", params={"kind": kind})).json()
        assert listed["kinds"] == ["addon:demo", "webhook"]
        return [i["name"] for i in listed["items"]]

    assert await names("addon:demo") == ["Przycisk"]
    assert await names("addon:inny") == []
    assert await names("addon") == ["Przycisk"]
    assert await names("addon:demo|webhook") == ["Hook", "Przycisk"]


async def test_only_the_addon_changes_the_source(client, service_id):
    body = {"name": "Nowa nazwa", "event_name": "inne", "config": {"source": {"device": "obce"}}}
    changed = await client.put(f"/api/trigger-services/{service_id}", json=body)
    assert changed.status_code == 200, changed.text
    assert changed.json()["event_name"] == "inne"
    assert changed.json()["config"]["source"] == {"device": "d1"}
    assert changed.json()["config"]["sample"]["json"] == {"klient": "ACME"}
    refused = await client.post(
        "/api/trigger-services", json={**body, "name": "X", "kind": "addon"}
    )
    assert refused.status_code == 422
    hook = await client.post(
        "/api/trigger-services", json={"name": "Hook", "kind": "webhook", "event_name": "e"}
    )
    foreign = await client.post(f"/api/x/demo/save?trigger_id={hook.json()['id']}")
    assert foreign.status_code == 404
    assert (
        await client.post(f"/api/x/demo/remove?trigger_id={hook.json()['id']}")
    ).status_code == 404


async def test_removed_addon_shows_an_error(client, container, service_id):
    assert (await client.delete("/api/addons/demo")).status_code == 204
    await container.triggers.reconcile_consumers()
    for _ in range(100):
        await asyncio.sleep(0.02)
        svc = (await client.get(f"/api/trigger-services/{service_id}")).json()
        if svc["listener"]["state"] == "error":
            break
    assert svc["listener"]["state"] == "error" and svc["listener"]["error"]


async def test_waiting_reason_is_shown_and_repeated_delivery_is_one_event(
    client, container, service_id
):
    """``_waiting`` mówi, na co słuchacz czeka, a ``_dedupe`` nie pozwala uruchomić tego samego dwa razy."""
    code = CODE.replace(
        'yield {"klient": "VERSION", "device": source["device"]}',
        'yield {"_waiting": "Czeka na proces."}\n        await asyncio.sleep(1)\n        yield None\n'
        '        yield {"klient": "VERSION", "_dedupe": "m1"}\n        yield {"klient": "VERSION", "_dedupe": "m1"}',
    )
    # osobna nazwa modułu: wcześniejsze testy zostawiają na ``sys.path`` swoje ``demo_events``
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        manifest = {"id": "demo", "module": "demo_waiting", "api_version": 1, "version": "2"}
        z.writestr("addon.json", json.dumps(manifest))
        z.writestr("python/demo_waiting/__init__.py", code)
    assert (await client.post("/api/addons/upload", content=out.getvalue())).status_code == 200
    await container.triggers.reconcile_consumers()
    for _ in range(100):
        await asyncio.sleep(0.02)
        svc = (await client.get(f"/api/trigger-services/{service_id}")).json()
        if svc["listener"]["error"]:
            break
    assert (svc["listener"]["state"], svc["listener"]["error"]) == (
        "waiting",
        "Czeka na proces.",
    )
    await asyncio.sleep(1.5)
    rows = await _payloads(container, 1)
    assert [e.payload for e in rows] == [{"klient": "VERSION"}]
