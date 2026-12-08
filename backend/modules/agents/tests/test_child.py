# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations


async def _agent(client, name: str, **extra) -> dict:
    r = await client.post(
        "/api/agents",
        json={"name": name, "role": "Analityk", "goal": "Cel rodzica", "model": "sonnet", **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _child(client, parent: str, name: str, overrides: dict | None = None) -> dict:
    r = await client.post(
        f"/api/agents/{parent}/children", json={"name": name, "overrides": overrides or {}}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_child_inherits_everything_and_overrides_scalar_and_list(client):
    parent = await _agent(
        client, "Rodzic", rules=[{"kind": "focus", "text": "Uważaj"}], anonymize=True
    )
    child = await _child(client, parent["id"], "Dziecko", {"model": "opus", "rules": []})
    spec = child["effective_spec"]
    assert child["parent_id"] == parent["id"] and child["parent_name"] == "Rodzic"
    assert spec["name"] == "Dziecko" and spec["model"] == "opus"
    assert (
        spec["goal"] == "Cel rodzica" and spec["role"] == "Analityk" and spec["anonymize"] is True
    )
    assert spec["rules"] == []  # lista zastąpiona w całości (pusta ≠ „brak zmiany”)
    assert child["overridden_fields"] == ["model", "rules"] and "goal" in child["inherited_fields"]
    assert child["overrides"] == {"model": "opus", "rules": []}
    assert (await client.get(f"/api/agents/{child['id']}/effective")).json()["spec"] == spec


async def test_parent_change_propagates_and_run_pins_effective_version(client):
    parent = await _agent(client, "Rodzic")
    child = await _child(client, parent["id"], "Dziecko", {"model": "haiku"})
    upd = {**parent["spec"], "goal": "Nowy cel", "model": "opus"}
    assert (await client.put(f"/api/agents/{parent['id']}", json=upd)).status_code == 200
    after = (await client.get(f"/api/agents/{child['id']}")).json()
    assert after["effective_spec"]["goal"] == "Nowy cel"
    assert after["effective_spec"]["model"] == "haiku"  # własne nadpisanie zostaje
    assert after["version"] == 2
    old = await client.get(f"/api/agents/{child['id']}/versions")  # stare migawki zostają
    assert [v["version"] for v in old.json()["items"]] == [2, 1]


async def test_restoring_parent_value_clears_override(client):
    parent = await _agent(client, "Rodzic")
    child = await _child(client, parent["id"], "Dziecko", {"model": "opus"})
    back = {**child["spec"], "model": "sonnet"}
    out = (await client.put(f"/api/agents/{child['id']}", json=back)).json()
    assert out["overrides"] == {} and out["overridden_fields"] == []


async def test_deep_hierarchy_cycle_and_classification(client):
    a = await _agent(client, "Poziom A")
    b = await _child(client, a["id"], "Poziom B")
    c = await _child(client, b["id"], "Poziom C")
    d = await _child(client, c["id"], "Poziom D", {"goal": "Własny cel"})
    assert d["effective_spec"]["role"] == "Analityk"
    listed = {x["id"]: x for x in (await client.get("/api/agents")).json()["items"]}
    assert listed[a["id"]]["composite"] and listed[a["id"]]["children_count"] == 1
    assert listed[a["id"]]["descendants_count"] == 3
    assert (
        not listed[d["id"]]["composite"] and listed[d["id"]]["children_count"] == 0
    )  # singleton (liść)
    # cykl A → … → A na dowolnej głębokości
    r = await client.put(f"/api/agents/{a['id']}/parent", json={"parent_id": d["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "agents.cycle"
    assert (
        await client.put(f"/api/agents/{a['id']}/parent", json={"parent_id": a["id"]})
    ).status_code == 409
    # zmiana parenta jedną akcją: D wędruje pod A
    moved = (await client.put(f"/api/agents/{d['id']}/parent", json={"parent_id": a["id"]})).json()
    assert moved["parent_id"] == a["id"] and moved["effective_spec"]["goal"] == "Własny cel"
    assert (await client.get(f"/api/agents/{c['id']}")).json()[
        "children_count"
    ] == 0  # C znów singleton
    kids = (await client.get(f"/api/agents/{a['id']}/children")).json()["items"]
    assert {k["name"] for k in kids} == {"Poziom B", "Poziom D"}


async def test_parent_with_children_cannot_be_deleted_and_detach_makes_full_agent(client):
    parent = await _agent(client, "Rodzic")
    one = await _child(client, parent["id"], "Dziecko 1", {"model": "opus"})
    two = await _child(client, parent["id"], "Dziecko 2")
    r = await client.delete(f"/api/agents/{parent['id']}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "agents.has_children"
    detached = (
        await client.put(f"/api/agents/{one['id']}/parent", json={"parent_id": None})
    ).json()
    assert detached["parent_id"] is None and detached["effective_spec"]["model"] == "opus"
    # od teraz zmiana parenta nie rusza odłączonego, a drugie dziecko nadal dziedziczy
    await client.put(f"/api/agents/{parent['id']}", json={**parent["spec"], "goal": "Zmiana"})
    assert (await client.get(f"/api/agents/{one['id']}")).json()["effective_spec"][
        "goal"
    ] == "Cel rodzica"
    assert (await client.get(f"/api/agents/{two['id']}")).json()["effective_spec"][
        "goal"
    ] == "Zmiana"
    assert (await client.delete(f"/api/agents/{two['id']}")).status_code == 204
    assert (await client.delete(f"/api/agents/{parent['id']}")).status_code == 204


async def test_child_validation_name_unique_unknown_field_missing_reference(client):
    parent = await _agent(client, "Rodzic")
    await _child(client, parent["id"], "Dziecko")
    dup = await client.post(f"/api/agents/{parent['id']}/children", json={"name": "dziecko"})
    assert dup.status_code == 409
    bad = await client.post(
        f"/api/agents/{parent['id']}/children", json={"name": "Inne", "overrides": {"runtime": "x"}}
    )
    assert bad.status_code == 422
    missing = await client.post(
        f"/api/agents/{parent['id']}/children",
        json={"name": "Brak", "overrides": {"skills": ["nie-ma"]}},
    )
    assert missing.status_code == 422  # ValidationFailed: nieistniejący skill
    assert (
        await client.post("/api/agents/nie-ma/children", json={"name": "X1"})
    ).status_code == 404


async def test_children_have_separate_memory_and_siblings_do_not_interfere(client):
    parent = await _agent(client, "Rodzic")
    one = await _child(client, parent["id"], "Dziecko 1")
    two = await _child(client, parent["id"], "Dziecko 2", {"goal": "Inny"})
    await client.post(f"/api/agents/{one['id']}/memory", json={"text": "tylko dziecko jeden"})
    assert (await client.get(f"/api/agents/{one['id']}/memory")).json()["total"] == 1
    assert (await client.get(f"/api/agents/{two['id']}/memory")).json()["total"] == 0
    assert (await client.get(f"/api/agents/{parent['id']}/memory")).json()["total"] == 0
    assert (await client.get(f"/api/agents/{one['id']}")).json()["effective_spec"][
        "goal"
    ] == "Cel rodzica"
