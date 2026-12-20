# SPDX-License-Identifier: LicenseRef-ABPM
"""Start procesu na rekordzie obiektu: parametr „rekord”, treść dla agenta (poufne zamaskowane), lista dla rekordu."""

from __future__ import annotations

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _task


async def _client_record(client) -> tuple[str, str]:
    fields = [
        {"label": "Nazwa", "type": "text", "required": True},
        {"label": "PESEL", "type": "text", "confidential": True},
    ]
    oid = (await client.post("/api/objects", json={"name": "Klient", "fields": fields})).json()[
        "id"
    ]
    await client.post(f"/api/objects/{oid}/publish", json={})
    data = {"nazwa": "Acme", "pesel": "00000000000"}
    r = await client.post(f"/api/objects/{oid}/records", json={"data": data})
    assert r.status_code == 201, r.text
    return oid, r.json()["id"]


async def test_process_runs_for_a_record(client, container, agent_reply):
    fake = agent_reply(lambda _: "ok")
    oid, rid = await _client_record(client)
    agent = await _agent(client, "Analityk")
    spec = {
        "name": "Analiza klienta",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("analiza"), _end()],
        "edges": [_edge(1, "analiza", "end")],
        "start": "analiza",
        "inputs": {
            "sections": [{"fields": [{"label": "Klient", "type": "record", "object_id": oid}]}]
        },
    }
    pid = await _process(client, spec)

    found = (await client.get(f"/api/processes/accepting-record/{oid}")).json()["items"]
    assert [(p["id"], p["input_key"], p["direct"]) for p in found] == [(pid, "klient", True)]
    assert (await client.get("/api/processes/accepting-record/inny")).json()["items"] == []

    r = await client.post("/api/process-runs", json={"process_id": pid, "values": {"klient": rid}})
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    prompt = fake.prompts[0]
    assert "Rekord obiektu „Klient”: Acme" in prompt
    assert "[POUFNE]" in prompt and "00000000000" not in prompt

    missing = await client.post(
        "/api/process-runs", json={"process_id": pid, "values": {"klient": "brak"}}
    )
    assert missing.status_code == 422, missing.text


async def test_record_can_be_attached_to_process_input(client, container, agent_reply):
    fake = agent_reply(lambda _: "ok")
    oid, rid = await _client_record(client)
    agent = await _agent(client, "Analityk")
    spec = {
        "name": "Dowolny",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("analiza"), _end()],
        "edges": [_edge(1, "analiza", "end")],
        "start": "analiza",
    }
    pid = await _process(client, spec)
    body = {
        "process_id": pid,
        "input": "Sprawdź",
        "records": [{"object_id": oid, "record_id": rid}],
    }
    r = await client.post("/api/process-runs", json=body)
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    assert "Sprawdź" in fake.prompts[0] and "Rekord obiektu „Klient”: Acme" in fake.prompts[0]


async def test_record_lists_its_runs_with_snapshot(client, container, agent_reply):
    from modules.engine import links

    agent_reply(lambda _: "ok")
    oid, rid = await _client_record(client)
    agent = await _agent(client, "Analityk")
    spec = {
        "name": "Dowolny",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("analiza"), _end()],
        "edges": [_edge(1, "analiza", "end")],
        "start": "analiza",
    }
    pid = await _process(client, spec)
    body = {"process_id": pid, "records": [{"object_id": oid, "record_id": rid}]}
    run = (await client.post("/api/process-runs", json=body)).json()
    await container.engine.wait(run["id"])
    # rekord zmienia się po starcie: migawka zachowuje stan z chwili startu
    await client.put(f"/api/objects/{oid}/records/{rid}", json={"data": {"nazwa": "Acme 2"}})

    where = {"object_id": oid, "record_id": rid}
    page = (await client.get("/api/process-runs/by-record", params=where)).json()
    items = page["items"]
    assert len(items) == 1 and page["total"] == 1
    got = items[0]
    assert (got["run_id"], got["process"], got["role"], got["status"]) == (
        run["id"],
        "Dowolny",
        "attached",
        "succeeded",
    )
    # lista nie niesie migawki, ta ładuje się osobno na żądanie
    assert "snapshot" not in got
    snap = await client.get(f"/api/process-runs/by-record/{got['id']}/snapshot", params=where)
    assert snap.json()["snapshot"] == {"Nazwa": "Acme", "PESEL": "[POUFNE]"}
    assert (
        await client.get("/api/process-runs/by-record/brak/snapshot", params=where)
    ).status_code == 404
    summary = (await client.get("/api/process-runs/by-record/summary", params=where)).json()[
        "items"
    ]
    assert [(g["process"], g["total"], g["statuses"]) for g in summary] == [
        ("Dowolny", 1, {"succeeded": 1})
    ]
    by_process = await client.get(
        "/api/process-runs/by-record", params={**where, "process_id": "inny"}
    )
    assert by_process.json() == {"items": [], "total": 0}
    paged = await client.get(
        "/api/process-runs/by-record", params={**where, "limit": 1, "offset": 1}
    )
    assert paged.json()["items"] == [] and paged.json()["total"] == 1
    text = links.format_items([{**got, "snapshot": snap.json()["snapshot"]}])
    assert "Dowolny" in text and "zakończony powodzeniem" in text and "Nazwa: Acme" in text
    assert "00000000000" not in text
    other = await client.get(
        "/api/process-runs/by-record", params={"object_id": oid, "record_id": "brak"}
    )
    assert other.json()["items"] == []


async def test_bulk_start_runs_once_per_record(client, container, agent_reply):
    agent_reply(lambda _: "ok")
    oid, first = await _client_record(client)
    r = await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa": "Beta"}})
    second = r.json()["id"]
    agent = await _agent(client, "Analityk")
    fields = [{"label": "Klient", "type": "record", "object_id": oid}]
    spec = {
        "name": "Analiza klienta",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("analiza"), _end()],
        "edges": [_edge(1, "analiza", "end")],
        "start": "analiza",
        "inputs": {"sections": [{"fields": fields}]},
    }
    pid = await _process(client, spec)

    body = {"process_id": pid, "object_id": oid, "record_ids": [first, "brak", second, first]}
    r = await client.post("/api/process-runs/bulk", json=body)
    assert r.status_code == 201, r.text
    out = r.json()
    assert [s["record_id"] for s in out["started"]] == [first, second]
    assert [f["record_id"] for f in out["failed"]] == ["brak"]
    for item in out["started"]:
        await container.engine.wait(item["run_id"])

    more = [*fields, {"label": "Powód", "type": "text", "required": True}]
    spec = {**spec, "name": "Z powodem", "inputs": {"sections": [{"fields": more}]}}
    needs_data = await _process(client, spec)
    r = await client.post("/api/process-runs/bulk", json={**body, "process_id": needs_data})
    assert r.status_code == 409, r.text
    too_many = {**body, "record_ids": [str(i) for i in range(101)]}
    assert (await client.post("/api/process-runs/bulk", json=too_many)).status_code == 422
