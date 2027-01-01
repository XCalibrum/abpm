# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Wywołaj usługę”: operacja usługi bez agenta, argumenty ze źródeł, odpowiedź w danych przebiegu."""

from __future__ import annotations

import httpx

from app.core.outbound import HttpFactory
from modules.engine.tests.test_engine import (
    _agent,
    _complete,
    _edge,
    _end,
    _run,
    _start,
)
from modules.engine.tests.test_engine_objects import _pub

FORM = {
    "sections": [
        {"fields": [{"label": "Kwota", "type": "text"}, {"label": "Miasto", "type": "text"}]}
    ]
}


async def _service(client, examples: list[dict]) -> str:
    svc = (
        await client.post(
            "/api/services",
            json={"name": "Kredyty", "base_url": "https://credit.example.com/api"},
        )
    ).json()
    op = {
        "title": "Kredyt",
        "method": "POST",
        "path": "/credit/{city}",
        "params": [{"name": "city", "location": "path", "required": True}],
        "body_schema": {
            "type": "object",
            "properties": {"AmountCreditLimit": {"type": "number"}, "Note": {"type": "string"}},
            "required": ["AmountCreditLimit"],
        },
        "body_required": True,
        "mock_examples": examples,
    }
    r = await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "credit", "operation": op}
    )
    assert r.status_code in (200, 201), r.text
    r = await client.patch(
        f"/api/services/{svc['id']}", json={"settings": {**svc["settings"], "mock": True}}
    )
    assert r.status_code == 200, r.text
    return str(svc["id"])


def _spec(agent: str, service_id: str, params: dict[str, str], *, error_edge: bool = False) -> dict:
    steps = [
        {"id": "dane", "pool": "system", "kind": "manual", "title": "Dane", "form": FORM},
        {
            "id": "kredyt",
            "pool": "system",
            "kind": "service_call",
            "title": "Kredyt",
            "service_id": service_id,
            "service_operation": "credit",
            "call_params": params,
        },
        _end(),
    ]
    edges = [_edge(1, "dane", "kredyt"), _edge(2, "kredyt", "end")]
    if error_edge:
        steps.insert(3, {"id": "blad", "pool": "a", "kind": "end", "title": "Błąd"})
        edges.append({"id": "e9", "source": "kredyt", "target": "blad", "kind": "error"})
    return {
        "name": "Kredyt bez AI",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": steps,
        "edges": edges,
        "start": "dane",
    }


PARAMS = {
    "city": "field:dane.miasto",
    "body.AmountCreditLimit": "field:dane.kwota",
    "body.Note": "const:test",
}


async def _put(client, spec: dict) -> dict:
    pid = (await client.post("/api/processes", json={"name": spec["name"]})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200, r.text
    return {"id": pid, **r.json()}


async def test_service_call_runs_without_agent_and_exposes_response(client, container):
    sid = await _service(client, [{"name": "ok", "body": {"RequestStatus": "20"}}])
    agent = await _agent(client, "Agent")
    saved = await _put(client, _spec(agent, sid, PARAMS))
    assert saved["ready"], saved["issues"]
    await _pub(client, saved["id"])
    run_id = await _start(client, container, saved["id"])
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"miasto": "Lublin", "kwota": "1500,5"})
    run = await _run(client, run_id)
    step = next(s for s in run["steps"] if s["step_id"] == "kredyt")
    assert step["status"] == "done" and "RequestStatus" in (step["output"] or "")
    assert run["status"] == "succeeded", run


async def test_service_call_http_error_takes_error_path(client, container):
    sid = await _service(client, [{"name": "awaria", "status": 500, "body": {"message": "x"}}])
    agent = await _agent(client, "Agent")
    saved = await _put(client, _spec(agent, sid, PARAMS, error_edge=True))
    assert saved["ready"], saved["issues"]
    await _pub(client, saved["id"])
    run_id = await _start(client, container, saved["id"])
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"miasto": "Lublin", "kwota": "10"})
    run = await _run(client, run_id)
    step = next(s for s in run["steps"] if s["step_id"] == "kredyt")
    assert step["status"] == "failed" and "500" in (step["note"] or "")
    assert run["status"] == "succeeded"  # ścieżka błędu zakończyła proces


async def test_service_call_needs_required_arguments_and_known_names(client):
    sid = await _service(client, [{"name": "ok", "body": {}}])
    agent = await _agent(client, "Agent")
    saved = await _put(client, _spec(agent, sid, {"city": "const:Lublin", "nieznany": "const:1"}))
    codes = {i["code"] for i in saved["issues"]}
    assert "processes.service_params_missing" in codes
    assert "processes.service_params_changed" in codes
    assert not saved["ready"]


async def test_service_call_write_lands_in_effect_journal(client, container):
    """Prawdziwe wywołanie (bez MOCK) z kroku procesu zostawia skutek z krokiem, a odpowiedź MOCK nie."""
    sid = await _service(client, [{"name": "ok", "body": {}}])
    svc = (await client.get(f"/api/services/{sid}")).json()
    r = await client.patch(
        f"/api/services/{sid}", json={"settings": {**svc["settings"], "mock": False}}
    )
    assert r.status_code == 200, r.text
    container.services.http = HttpFactory(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"ok": True}))
    )
    saved = await _put(client, _spec(await _agent(client, "Agent"), sid, PARAMS))
    await _pub(client, saved["id"])
    run_id = await _start(client, container, saved["id"])
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"miasto": "Lublin", "kwota": "10"})
    assert (await _run(client, run_id))["status"] == "succeeded"
    listed = (await client.get(f"/api/process-runs/{run_id}/effects")).json()
    [effect] = listed["items"]
    assert (effect["step_id"], effect["operation"]) == ("kredyt", "credit")
    assert (effect["outcome"], effect["agent_run_id"]) == ("done", None)


async def test_rows_of_service_response_refresh_summary_records(client, container):
    """Widok zmaterializowany: wiersze odpowiedzi usługi prosto do rekordów, drugi przebieg aktualizuje te same."""
    rows = [{"miasto": "Łódź", "a.b": 2, "suma": 10.5}, {"miasto": "Radom", "a.b": 0, "suma": 3}]
    sid = await _service(client, [{"name": "ok", "body": {"rows": rows}}])
    fields = [
        {"label": "Klucz", "type": "text", "unique": True},
        {"label": "Suma", "type": "number"},
        {"label": "Liczba", "type": "number"},
    ]
    oid = (await client.post("/api/objects", json={"name": "Suma", "fields": fields})).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    call = _spec("x", sid, {**PARAMS, "city": "const:x", "body.AmountCreditLimit": "const:1"})
    save = {
        "id": "zapis",
        "pool": "system",
        "kind": "object_save",
        "title": "Zapisz",
        "object_id": oid,
        "record_mode": "upsert",
        "record_key": "klucz",
        "record_rows": "data:kredyt.rows",
        "record_map": {"klucz": "row:miasto", "suma": "row:suma", "liczba": "row:a.b"},
    }
    end = {"id": "end", "pool": "system", "kind": "end", "title": "Koniec"}
    spec = {
        **call,
        "pools": [{"id": "system", "system": True}],
        "steps": [call["steps"][1], save, end],
        "edges": [_edge(1, "kredyt", "zapis"), _edge(2, "zapis", "end")],
        "start": "kredyt",
    }
    saved = await _put(client, spec)
    assert saved["ready"], saved["issues"]
    await _pub(client, saved["id"])
    for _ in range(2):
        run = await _run(client, await _start(client, container, saved["id"]))
        assert run["status"] == "succeeded", run
    found = (await client.get(f"/api/objects/{oid}/records")).json()
    assert sorted(
        (x["data"]["klucz"], x["data"]["suma"], x["data"]["liczba"]) for x in found["items"]
    ) == [
        ("Radom", 3, 0),
        ("Łódź", 10.5, 2),
    ]
