# SPDX-License-Identifier: LicenseRef-ABPM
"""Publikacja wyniku (D1): domyślnie nowy wynik, „Aktualizuj istniejący rekord” z wyborem przy braku, status z pola."""

from __future__ import annotations

from modules.engine.tests.test_engine import _agent, _complete, _edge, _end, _process, _run, _start
from modules.processes import ProcessSpec

FORM = {
    "sections": [
        {"fields": [{"label": "Numer", "type": "text"}, {"label": "Kwota", "type": "number"}]}
    ]
}


def _publish(object_id: str, **extra) -> dict:
    return {
        "id": "wynik",
        "pool": "system",
        "kind": "publish",
        "title": "Wynik",
        "object_id": object_id,
        "record_key": "numer",
        "result_subject": "field:dane.numer",
        "form": {
            "read_only": True,
            "sections": [
                {
                    "fields": [
                        {
                            "label": "Stan",
                            "type": "status",
                            "source": "const",
                            "value": "ok",
                            "options": [{"key": "ok", "label": "Przyjęte", "tone": "success"}],
                        },
                        {
                            "label": "Kwota",
                            "type": "number",
                            "source": "step",
                            "step": "dane",
                            "part": "field",
                            "field": "kwota",
                        },
                    ]
                }
            ],
        },
        **extra,
    }


async def _setup(client, **extra) -> str:
    obj = await client.post(
        "/api/objects",
        json={
            "name": "Zam",
            "fields": [{"label": "Numer", "type": "text", "required": True, "unique": True}],
        },
    )
    oid = obj.json()["id"]
    agent = await _agent(client, "Agent")
    spec = {
        "name": "Publikacja",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {"id": "dane", "pool": "system", "kind": "manual", "title": "Dane", "form": FORM},
            _publish(oid, **extra),
            _end(),
        ],
        "edges": [_edge(1, "dane", "wynik"), _edge(2, "wynik", "end")],
        "start": "dane",
    }
    return await _process(client, spec)


async def _go(client, container, pid: str, numer: str, kwota: str) -> dict:
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"numer": numer, "kwota": kwota})
    return await _run(client, run_id)


async def test_publish_creates_new_result_each_time_by_default(client, container):
    pid = await _setup(client, result_update=False)
    for kwota in ("10", "20"):
        assert (await _go(client, container, pid, "Z1", kwota))["status"] == "succeeded"
    listing = (await client.get("/api/results")).json()
    assert listing["total"] == 2
    # status z pola formularza typu „status” (etykieta opcji)
    assert {i["status"] for i in listing["items"]} == {"Przyjęte"}


async def test_publish_updates_earlier_result_of_same_record(client, container):
    pid = await _setup(client, result_update=True)
    for numer, kwota in (("Z1", "10"), ("Z1", "20"), ("Z2", "5")):
        assert (await _go(client, container, pid, numer, kwota))["status"] == "succeeded"
    listing = (await client.get("/api/results")).json()
    assert listing["total"] == 2
    by = {i["subject"]["value"]: i for i in listing["items"]}
    full = (await client.get(f"/api/results/{by['Z1']['id']}")).json()
    assert full["values"]["kwota"] == 20


async def test_publish_update_without_earlier_result_fails_when_asked(client, container):
    pid = await _setup(client, result_update=True, result_missing="error")
    run = await _go(client, container, pid, "Z9", "1")
    assert run["status"] == "failed", run
    assert "Nie znaleziono wcześniejszego wyniku" in (run.get("error") or str(run))
    assert (await client.get("/api/results")).json()["total"] == 0


def test_old_publish_spec_turns_on_update_and_moves_status_to_form():
    step = {
        "id": "wynik",
        "pool": "system",
        "kind": "publish",
        "title": "Wynik",
        "object_id": "o1",
        "record_key": "numer",
        "result_subject": "input:numer",
        "result_status": "data:kredyt.status",
        "form": {
            "read_only": True,
            "sections": [
                {
                    "fields": [
                        {
                            "key": "status",
                            "label": "Status",
                            "type": "text",
                            "source": "const",
                            "value": "x",
                        }
                    ]
                }
            ],
        },
    }
    spec = ProcessSpec.model_validate(
        {
            "name": "Stary",
            "pools": [{"id": "system", "system": True}],
            "steps": [step],
            "edges": [],
            "start": "wynik",
        }
    )
    s = spec.steps[0]
    assert s.result_update is True and s.result_status == ""
    first = s.form.all_fields()[0]
    assert (first.key, first.type, first.source, first.step, first.part, first.path) == (
        "status_2",
        "status",
        "step",
        "kredyt",
        "data",
        "status",
    )
    # nowy zapis bez klucza: nowy wynik, status nieprzenośny (szablon) zostaje
    fresh = ProcessSpec.model_validate(
        {
            "name": "Nowy",
            "pools": [{"id": "system", "system": True}],
            "steps": [{**step, "result_subject": "", "result_status": "tpl:{input:a}"}],
            "edges": [],
            "start": "wynik",
        }
    )
    assert fresh.steps[0].result_update is False
    assert fresh.steps[0].result_status == "tpl:{input:a}"
