# SPDX-License-Identifier: LicenseRef-ABPM
"""Lista procesów: filtry po elemencie startowym, zadaniach dla ludzi, publikacji i agencie, strony."""

from __future__ import annotations

from modules.processes.service import ProcessFilters, has_human_tasks, trigger_kind_of


async def _process(client, name: str, **spec) -> str:
    pid = (await client.post("/api/processes", json={"name": name})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json={"name": name, **spec})
    assert r.status_code == 200, r.text
    return pid


async def _names(client, **params) -> list[str]:
    r = await client.get("/api/processes", params=params)
    assert r.status_code == 200, r.text
    return [p["name"] for p in r.json()["items"]]


def _manual(kind: str = "manual") -> dict:
    return {
        "pools": [{"id": "system", "system": True}],
        "steps": [{"id": "a", "pool": "system", "kind": kind, "title": "Sprawdź"}],
        "start": "a",
    }


def test_human_tasks_and_legacy_trigger_are_read_from_saved_json():
    assert has_human_tasks({"steps": [{"kind": "review"}]})
    assert has_human_tasks({"steps": [{"kind": "task", "approval": True}]})
    assert not has_human_tasks({"steps": [{"kind": "task", "ask_human": True}]})
    assert not has_human_tasks({})
    assert trigger_kind_of({"trigger": {"kind": "schedule"}}) == "manual"
    assert ProcessFilters().trigger == ""


async def test_filters_by_trigger_human_tasks_published_and_agent(client):
    agent = (await client.post("/api/agents", json={"name": "Analityk"})).json()["id"]
    await _process(client, "Ręczny", **_manual())
    await _process(client, "Zdarzeniowy", trigger={"kind": "event", "event": "nowy.plik"})
    await _process(
        client,
        "Z agentem",
        pools=[{"id": "p", "agent_id": agent}],
        steps=[
            {"id": "a", "pool": "p", "kind": "task", "title": "Analiza"},
            {"id": "end", "pool": "p", "kind": "end", "title": "Koniec"},
        ],
        edges=[{"id": "e", "source": "a", "target": "end"}],
        start="a",
    )

    assert await _names(client, trigger="event") == ["Zdarzeniowy"]
    assert await _names(client, trigger="manual") == ["Ręczny", "Z agentem"]
    assert await _names(client, human_tasks=True) == ["Ręczny"]
    assert await _names(client, human_tasks=False) == ["Z agentem", "Zdarzeniowy"]
    assert await _names(client, agent=agent) == ["Z agentem"]
    assert await _names(client, published=True) == []
    assert (await client.get("/api/processes", params={"trigger": "nic"})).status_code == 422

    body = (await client.get("/api/processes", params={"limit": 1, "offset": 1})).json()
    assert body["total"] == 3 and body["items"][0]["name"] == "Z agentem"
    assert body["letters"] == [["R", 1], ["Z", 2]]
    manual = (await client.get("/api/processes", params={"human_tasks": True})).json()
    assert manual["items"][0]["human_tasks"] is True and manual["all_total"] == 3
