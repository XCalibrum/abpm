# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacze rekordów: start po utworzeniu i zmianie rekordu, warunek, pola zmiany, ochrona przed pętlą, ślad."""

from __future__ import annotations

from modules import objects
from modules.quick_actions.record_triggers import MAX_DEPTH
from modules.quick_actions.tests.test_quick_actions import _object, _welcome


def _trigger(pid: str, **extra) -> dict:
    return {
        "label": "Powitanie nowego",
        "description": "Agent pisze list powitalny.",
        "event": "create",
        "process_id": pid,
        "params": [
            {"key": "klient", "source": "record"},
            {"key": "firma", "source": "field", "field": "nazwa"},
            {"key": "kanal", "source": "value", "value": "e-mail"},
        ],
        **extra,
    }


async def _runs(client, oid: str, tid: str) -> list[dict]:
    r = await client.get(f"/api/objects/{oid}/record-triggers/{tid}/runs")
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _settle(container, client, oid: str, tid: str) -> list[dict]:
    await container.record_triggers.drain()
    items = await _runs(client, oid, tid)
    for item in items:
        if item["run_id"]:
            await container.engine.wait(item["run_id"])
    return items


async def test_create_starts_process_with_record(client, container, agent_reply):
    agent_reply(lambda _: "ok")
    oid, _, _ = await _object(client)
    pid = await _welcome(client, oid)
    url = f"/api/objects/{oid}/record-triggers"
    condition = {"op": "and", "items": [{"field": "status", "op": "eq", "value": "nowy"}]}
    r = await client.post(url, json=_trigger(pid, condition=condition))
    assert r.status_code == 201, r.text
    saved = r.json()
    assert saved["problems"] == [] and saved["process_name"] == "Powitanie klienta"
    assert saved["enabled"] is True and saved["last_run"] is None

    # rekord niespełniający warunku: nic nie startuje
    skip = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa": "Gamma", "status": "aktywny"}}
    )
    assert skip.status_code == 201
    assert await _settle(container, client, oid, saved["id"]) == []

    created = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa": "Delta", "status": "nowy"}}
    )
    rid = created.json()["id"]
    items = await _settle(container, client, oid, saved["id"])
    assert [(i["record_id"], i["event"], i["status"], i["depth"], i["error"]) for i in items] == [
        (rid, "create", "started", 1, "")
    ]
    async with container.db.sessionmaker() as s:
        run = await container.engine.get(s, items[0]["run_id"])
        assert run.state["params"] == {"klient": rid, "firma": "Delta", "kanal": "e-mail"}
        assert run.state["source"] == {"kind": "record_trigger", "label": "Powitanie nowego"}
    listed = (await client.get(url)).json()["items"]
    assert listed[0]["last_run"]["run_id"] == items[0]["run_id"]

    # zmiana rekordu nie uruchamia wyzwalacza „po utworzeniu”
    await client.put(
        f"/api/objects/{oid}/records/{rid}", json={"data": {"nazwa": "Delta 2", "status": "nowy"}}
    )
    assert len(await _settle(container, client, oid, saved["id"])) == 1


async def test_update_only_when_watched_field_changes(client, container, agent_reply):
    agent_reply(lambda _: "ok")
    oid, rid, _ = await _object(client)
    pid = await _welcome(client, oid)
    url = f"/api/objects/{oid}/record-triggers"
    saved = (await client.post(url, json=_trigger(pid, event="update", fields=["status"]))).json()
    assert saved["problems"] == []
    rec = f"/api/objects/{oid}/records/{rid}"

    await client.put(rec, json={"data": {"nazwa": "Acme 2", "obrot": 1200, "status": "nowy"}})
    assert await _settle(container, client, oid, saved["id"]) == []

    await client.put(rec, json={"data": {"nazwa": "Acme 2", "obrot": 1200, "status": "aktywny"}})
    items = await _settle(container, client, oid, saved["id"])
    assert [(i["event"], i["status"]) for i in items] == [("update", "started")]

    # wyłączony wyzwalacz nie startuje
    off = await client.put(f"{url}/{saved['id']}", json=_trigger(pid, event="both", enabled=False))
    assert off.status_code == 200 and off.json()["enabled"] is False
    await client.put(rec, json={"data": {"nazwa": "Acme 3", "obrot": 1, "status": "nowy"}})
    assert len(await _settle(container, client, oid, saved["id"])) == 1


async def test_rolled_back_save_starts_nothing(client, container):
    oid, rid, _ = await _object(client)
    pid = await _welcome(client, oid)
    saved = (
        await client.post(f"/api/objects/{oid}/record-triggers", json=_trigger(pid, event="update"))
    ).json()
    async with container.db.sessionmaker() as s:
        obj = objects.live(await objects.get(s, oid))
        await objects.records.update_record(
            s, obj, rid, {"nazwa": "Zmiana", "status": "nowy"}, actor_id="x"
        )
        await s.rollback()
    assert await _settle(container, client, oid, saved["id"]) == []


async def test_loop_guard_stops_chain(client, container, agent_reply):
    agent_reply(lambda _: "ok")
    oid, rid, _ = await _object(client)
    pid = await _welcome(client, oid)
    saved = (
        await client.post(f"/api/objects/{oid}/record-triggers", json=_trigger(pid, event="update"))
    ).json()

    # proces z wyzwalacza zmienia ten sam rekord: kolejne uruchomienia mają większą głębokość
    run_id: str | None = None
    for n in range(MAX_DEPTH + 1):
        async with container.db.sessionmaker() as s:
            obj = objects.live(await objects.get(s, oid))
            await objects.records.update_record(
                s, obj, rid, {"nazwa": f"Krok {n}", "status": "nowy"}, actor_id="x", run_id=run_id
            )
            await s.commit()
        items = await _settle(container, client, oid, saved["id"])
        run_id = items[0]["run_id"]
    statuses = [(i["depth"], i["status"]) for i in reversed(items)]
    assert statuses == [(d, "started") for d in range(1, MAX_DEPTH + 1)] + [(MAX_DEPTH + 1, "loop")]
    assert "pętl" in items[0]["error"]


async def test_trigger_requires_record_param(client):
    oid, _, _ = await _object(client)
    pid = await _welcome(client, oid)
    url = f"/api/objects/{oid}/record-triggers"
    params = [
        {"key": "klient", "source": "field", "field": "nazwa"},
        {"key": "firma", "source": "field", "field": "nazwa"},
        {"key": "kanal", "source": "value", "value": "e-mail"},
    ]
    r = await client.post(url, json=_trigger(pid, params=params, fields=["brak"]))
    assert r.status_code == 422
    codes = sorted(i["code"] for i in r.json()["error"]["issues"])
    assert "quick_actions.trigger_needs_record" in codes
    assert "quick_actions.unknown_field" in codes

    # wyłączony zapisuje się z uwagami
    off = await client.post(url, json=_trigger(pid, params=params, enabled=False))
    assert off.status_code == 201 and off.json()["problems"]
    assert (await client.delete(f"{url}/{off.json()['id']}")).status_code == 204
    assert (await client.get(url)).json()["items"] == []
