# SPDX-License-Identifier: LicenseRef-ABPM
"""Start „Z obiektu”: parametr z rekordem dodaje się sam, rekord można wskazać albo podać polami (też z procesu)."""

from __future__ import annotations

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _task


async def _object(client) -> str:
    fields = [
        {"label": "Nazwa", "type": "text", "required": True},
        {"label": "VIP", "type": "boolean"},
        {"label": "Miasto", "type": "text"},
    ]
    oid = (await client.post("/api/objects", json={"name": "Klient", "fields": fields})).json()[
        "id"
    ]
    await client.post(f"/api/objects/{oid}/publish", json={})
    return oid


def _spec(agent: str, name: str, **extra) -> dict:
    return {
        "name": name,
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("analiza"), _end()],
        "edges": [_edge(1, "analiza", "end")],
        "start": "analiza",
        **extra,
    }


async def _records(client, oid: str) -> list[dict]:
    return (await client.get(f"/api/objects/{oid}/records")).json()["items"]


async def test_object_start_takes_record_or_its_fields(client, container, agent_reply):
    fake = agent_reply(lambda _: "ok")
    oid = await _object(client)
    agent = await _agent(client, "Analityk")
    pid = await _process(
        client, _spec(agent, "Obsługa klienta", trigger={"kind": "object", "object_id": oid})
    )

    detail = (await client.get(f"/api/processes/{pid}")).json()
    field = detail["spec"]["inputs"]["sections"][0]["fields"][0]
    assert (field["key"], field["type"], field["object_id"]) == ("rekord", "record", oid)

    bad = await client.post(
        "/api/process-runs", json={"process_id": pid, "values": {"rekord": {"miasto": "Gdańsk"}}}
    )
    assert bad.status_code == 422 and "Nazwa" in bad.json()["error"]["message"]
    assert await _records(client, oid) == []

    r = await client.post(
        "/api/process-runs",
        json={"process_id": pid, "values": {"rekord": {"nazwa": "Acme", "vip": "tak"}}},
    )
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    [record] = await _records(client, oid)
    assert record["data"]["nazwa"] == "Acme" and record["data"]["vip"] is True
    assert "Rekord obiektu „Klient”: Acme" in fake.prompts[0]

    again = await client.post(
        "/api/process-runs", json={"process_id": pid, "values": {"rekord": record["id"]}}
    )
    assert again.status_code == 201, again.text
    assert len(await _records(client, oid)) == 1


async def test_parent_passes_record_fields_to_object_process(client, container, agent_reply):
    agent_reply(lambda _: "ok")
    oid = await _object(client)
    agent = await _agent(client, "Analityk")
    child = await _process(
        client, _spec(agent, "Dziecko", trigger={"kind": "object", "object_id": oid})
    )
    step = {
        "id": "sub",
        "kind": "subprocess",
        "title": "Podproces",
        "pool": "a",
        "process_id": child,
        "param_map": {"rekord.miasto": "const:Gdańsk"},
    }
    spec = _spec(agent, "Rodzic")
    spec["steps"] = [step, _end()]
    spec["edges"] = [_edge(1, "sub", "end")]
    spec["start"] = "sub"
    parent = (await client.post("/api/processes", json={"name": "Rodzic"})).json()["id"]
    r = await client.put(f"/api/processes/{parent}", json=spec)
    issue = next(
        i for i in r.json()["issues"] if i["code"] == "processes.subprocess_params_missing"
    )
    assert "Rekord: Nazwa" in issue["message"]

    step["param_map"] = {"rekord.nazwa": "const:Beta", "rekord.miasto": "const:Gdańsk"}
    r = await client.put(f"/api/processes/{parent}", json=spec)
    assert r.json()["ready"], r.json()["issues"]
    assert (await client.post(f"/api/processes/{parent}/publish", json={})).status_code == 200
    run = await client.post("/api/process-runs", json={"process_id": parent})
    assert run.status_code == 201, run.text
    await container.engine.wait(run.json()["id"])
    [record] = await _records(client, oid)
    assert record["data"] == {**record["data"], "nazwa": "Beta", "miasto": "Gdańsk"}
