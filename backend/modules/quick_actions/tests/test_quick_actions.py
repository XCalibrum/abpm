# SPDX-License-Identifier: LicenseRef-ABPM
"""Szybkie akcje: zapis z walidacją wobec procesu, reguła widoczności, uruchomienie z danymi rekordu."""

from __future__ import annotations

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _task


async def _object(client) -> tuple[str, str, str]:
    fields = [
        {"label": "Nazwa", "type": "text", "required": True},
        {"label": "Obrót", "type": "number", "required": False},
        {
            "label": "Status",
            "type": "choice",
            "required": False,
            "options": [{"label": "Nowy"}, {"label": "Aktywny"}],
        },
    ]
    oid = (await client.post("/api/objects", json={"name": "Klient", "fields": fields})).json()[
        "id"
    ]
    await client.post(f"/api/objects/{oid}/publish", json={})
    new = {"nazwa": "Acme", "obrot": 1200, "status": "nowy"}
    active = {"nazwa": "Beta", "obrot": 50, "status": "aktywny"}
    r1 = await client.post(f"/api/objects/{oid}/records", json={"data": new})
    r2 = await client.post(f"/api/objects/{oid}/records", json={"data": active})
    assert r1.status_code == r2.status_code == 201, r1.text
    return oid, r1.json()["id"], r2.json()["id"]


async def _welcome(client, oid: str) -> str:
    agent = await _agent(client, "Opiekun")
    inputs = [
        {"label": "Klient", "type": "record", "object_id": oid},
        {"label": "Firma", "type": "text"},
        {"label": "Kanał", "type": "text"},
        {"label": "Kwota", "type": "number", "required": False},
    ]
    spec = {
        "name": "Powitanie klienta",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("powitanie"), _end()],
        "edges": [_edge(1, "powitanie", "end")],
        "start": "powitanie",
        "inputs": {"sections": [{"fields": inputs}]},
    }
    return await _process(client, spec)


def _action(pid: str, **extra) -> dict:
    return {
        "label": "Wyślij powitanie",
        "description": "Agent pisze list powitalny do klienta.",
        "icon": "mail",
        "process_id": pid,
        "params": [
            {"key": "klient", "source": "record"},
            {"key": "firma", "source": "field", "field": "nazwa"},
            {"key": "kanal", "source": "value", "value": "e-mail"},
            {"key": "kwota", "source": "field", "field": "obrot"},
        ],
        "visibility": {"op": "and", "items": [{"field": "status", "op": "eq", "value": "nowy"}]},
        **extra,
    }


async def test_action_runs_process_with_record_values(client, container, agent_reply):
    fake = agent_reply(lambda _: "ok")
    oid, new, active = await _object(client)
    pid = await _welcome(client, oid)

    r = await client.post(f"/api/objects/{oid}/quick-actions", json=_action(pid))
    assert r.status_code == 201, r.text
    saved = r.json()
    assert saved["problems"] == [] and saved["process_name"] == "Powitanie klienta"
    listed = (await client.get(f"/api/objects/{oid}/quick-actions")).json()["items"]
    assert [a["label"] for a in listed] == ["Wyślij powitanie"]

    # reguła widoczności: tylko rekord ze statusem „Nowy”
    menu = (await client.get(f"/api/objects/{oid}/records/{new}/quick-actions")).json()["items"]
    assert [(a["label"], a["icon"]) for a in menu] == [("Wyślij powitanie", "mail")]
    hidden = await client.get(f"/api/objects/{oid}/records/{active}/quick-actions")
    assert hidden.json()["items"] == []

    base = f"/api/objects/{oid}/records"
    blocked = await client.post(f"{base}/{active}/quick-actions/{saved['id']}/run")
    assert blocked.status_code == 409, blocked.text

    started = await client.post(f"{base}/{new}/quick-actions/{saved['id']}/run")
    assert started.status_code == 201, started.text
    run_id = started.json()["run_id"]
    await container.engine.wait(run_id)
    async with container.db.sessionmaker() as s:
        run = await container.engine.get(s, run_id)
        params, source = run.state["params"], run.state["source"]
    assert params == {"klient": new, "firma": "Acme", "kanal": "e-mail", "kwota": 1200}
    assert source == {"kind": "manual", "label": "Szybka akcja: Wyślij powitanie"}
    assert "Rekord obiektu „Klient”: Acme" in fake.prompts[0]


async def test_save_reports_problems_against_process(client):
    oid, _, _ = await _object(client)
    pid = await _welcome(client, oid)
    url = f"/api/objects/{oid}/quick-actions"

    missing = _action(pid, params=[{"key": "klient", "source": "record"}])
    r = await client.post(url, json=missing)
    assert r.status_code == 422
    messages = " ".join(i["message"] for i in r.json()["error"]["issues"])
    assert "Firma" in messages and "Kanał" in messages

    wrong = _action(
        pid,
        params=[
            {"key": "klient", "source": "field", "field": "nazwa"},
            {"key": "firma", "source": "field", "field": "brak"},
            {"key": "kanal", "source": "value", "value": "x"},
            {"key": "kwota", "source": "value", "value": "dużo"},
            {"key": "inny", "source": "value", "value": 1},
        ],
        visibility={"op": "and", "items": [{"field": "nieznane", "op": "eq", "value": 1}]},
    )
    r = await client.post(url, json=wrong)
    assert r.status_code == 422
    codes = sorted(i["code"] for i in r.json()["error"]["issues"])
    assert codes == [
        "quick_actions.bad_value",
        "quick_actions.record_field",
        "quick_actions.unknown_field",
        "quick_actions.unknown_field",
        "quick_actions.unknown_param",
    ]

    gone = await client.post(url, json=_action("nie-ma-takiego"))
    assert gone.status_code == 422
    assert gone.json()["error"]["issues"][0]["code"] == "quick_actions.process_missing"

    assert (await client.post(url, json=_action(pid))).status_code == 201
    twin = await client.post(url, json=_action(pid))
    assert twin.status_code == 422
    assert twin.json()["error"]["issues"][0]["code"] == "quick_actions.label_taken"


async def test_update_order_delete_and_process_inputs(client):
    oid, new, _ = await _object(client)
    pid = await _welcome(client, oid)
    url = f"/api/objects/{oid}/quick-actions"
    first = (await client.post(url, json=_action(pid, visibility={}))).json()
    second = (await client.post(url, json=_action(pid, label="Druga", visibility={}))).json()

    info = (await client.get(f"{url}/process/{pid}")).json()
    assert info["published"] is True
    assert [(i["key"], i["type"], i["required"]) for i in info["inputs"]] == [
        ("klient", "record", True),
        ("firma", "text", True),
        ("kanal", "text", True),
        ("kwota", "number", False),
    ]

    r = await client.put(f"{url}/{first['id']}", json=_action(pid, label="Pierwsza"))
    assert r.status_code == 200 and r.json()["label"] == "Pierwsza"
    assert (
        await client.put(f"{url}/order", json={"ids": [second["id"], first["id"]]})
    ).status_code == 204
    menu = (await client.get(f"/api/objects/{oid}/records/{new}/quick-actions")).json()["items"]
    assert [a["label"] for a in menu] == ["Druga", "Pierwsza"]

    assert (await client.delete(f"{url}/{second['id']}")).status_code == 204
    assert [a["label"] for a in (await client.get(url)).json()["items"]] == ["Pierwsza"]


async def test_changed_process_hides_action(client):
    oid, new, _ = await _object(client)
    pid = await _welcome(client, oid)
    url = f"/api/objects/{oid}/quick-actions"
    saved = (await client.post(url, json=_action(pid, visibility={}))).json()

    # nowy wymagany parametr w opublikowanej wersji: akcja dostaje uwagę i znika z menu
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["inputs"]["sections"][0]["fields"].append({"label": "Język", "type": "text"})
    assert (await client.put(f"/api/processes/{pid}", json=spec)).status_code == 200
    assert (await client.post(f"/api/processes/{pid}/publish", json={})).status_code == 200

    listed = (await client.get(url)).json()["items"]
    assert any("Język" in p for p in listed[0]["problems"])
    assert (await client.get(f"/api/objects/{oid}/records/{new}/quick-actions")).json()[
        "items"
    ] == []
    run = await client.post(f"/api/objects/{oid}/records/{new}/quick-actions/{saved['id']}/run")
    assert run.status_code == 409
