# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations


async def _agent(client, name: str, sub: list[str] | None = None) -> dict:
    body = {
        "name": name,
        "model": "sonnet",
        "sub_agents": [{"agent_id": i, "hint": f"Zlecaj {i[:4]}"} for i in sub or []],
    }
    r = await client.post("/api/agents", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _put(client, agent: dict, sub: list[str]):
    spec = {**agent["spec"], "sub_agents": [{"agent_id": i} for i in sub]}
    return await client.put(f"/api/agents/{agent['id']}", json=spec)


async def test_sub_agents_saved_resolved_and_marked_as_used(client):
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker["id"]])
    assert boss["spec"]["sub_agents"][0]["agent_id"] == worker["id"]
    assert boss["resolved_sub_agents"][0]["name"] == "Pracownik"
    assert boss["sub_agent_count"] == 1
    got = (await client.get(f"/api/agents/{worker['id']}")).json()
    assert got["used_by_agents"] == [{"id": boss["id"], "name": "Szef"}]
    listed = {a["id"]: a for a in (await client.get("/api/agents")).json()["items"]}
    assert listed[worker["id"]]["used_by_agents"][0]["name"] == "Szef"
    assert listed[boss["id"]]["used_by_agents"] == []


async def test_sub_agent_must_exist_not_self_and_no_duplicates(client):
    a = await _agent(client, "Agent A")
    r = await client.post(
        "/api/agents", json={"name": "Agent B", "sub_agents": [{"agent_id": "nie-ma"}]}
    )
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["code"] == "agents.sub_agent_missing"
    r = await _put(client, a, [a["id"]])
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["code"] == "agents.sub_agent_self"
    other = await _agent(client, "Agent C")
    assert (await _put(client, a, [other["id"], other["id"]])).status_code == 422


async def test_sub_agents_limit_is_ten(client):
    ids = [(await _agent(client, f"Sub {n}"))["id"] for n in range(11)]
    r = await client.post(
        "/api/agents", json={"name": "Szef", "sub_agents": [{"agent_id": i} for i in ids]}
    )
    assert r.status_code == 422
    ok = await client.post(
        "/api/agents", json={"name": "Szef 10", "sub_agents": [{"agent_id": i} for i in ids[:10]]}
    )
    assert ok.status_code == 201


async def test_indirect_cycle_is_rejected(client):
    a = await _agent(client, "Agent A")
    b = await _agent(client, "Agent B", [a["id"]])
    c = await _agent(client, "Agent C", [b["id"]])
    r = await _put(client, a, [c["id"]])  # A → C → B → A
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["code"] == "agents.sub_agent_cycle"
    assert (await _put(client, c, [a["id"]])).status_code == 200  # C → A (bez pętli)


async def test_cannot_delete_agent_used_as_sub_agent_until_detached(client):
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker["id"]])
    r = await client.delete(f"/api/agents/{worker['id']}")
    assert r.status_code == 409 and "Szef" in r.json()["error"]["message"]
    d = await client.delete(f"/api/agents/{boss['id']}/links/sub_agents/{worker['id']}")
    assert d.status_code == 204
    assert (await client.get(f"/api/agents/{boss['id']}")).json()["spec"]["sub_agents"] == []
    assert (await client.delete(f"/api/agents/{worker['id']}")).status_code == 204


async def test_child_inherits_sub_agents(client):
    worker = await _agent(client, "Pracownik")
    boss = await _agent(client, "Szef", [worker["id"]])
    r = await client.post(
        f"/api/agents/{boss['id']}/children", json={"name": "Szef 2", "overrides": {}}
    )
    assert r.status_code == 201
    assert r.json()["effective_spec"]["sub_agents"][0]["agent_id"] == worker["id"]
