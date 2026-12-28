# SPDX-License-Identifier: LicenseRef-ABPM
"""Pochodzenie danych w przebiegu: od źródła startu przez kroki do argumentu sterującego (dane zmyślone)."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import pytest
from sqlalchemy import select

from app.core.taint import CLEAN, OWN_DATA, Mark, foreign
from modules.engine import ProcessRun, provenance, system_actor
from modules.engine.tests.test_engine import (
    _agent,
    _child_run,
    _complete,
    _edge,
    _end,
    _helper_pair,
    _process,
    _run,
    _start,
    _task,
)
from modules.engine.tests.test_engine_objects import _object
from modules.engine.tests.test_parallel import _branches, _parallel, _settle
from modules.processes import Step
from modules.runtime import AgentRun

WEB = foreign("web_form", "Zgłoszenia")
FORM_START = {"kind": "web_form", "label": "Zgłoszenia"}
INPUTS = {
    "sections": [
        {
            "fields": [
                {"label": "Adres", "type": "text", "required": False},
                {"label": "Opis", "type": "text", "required": False},
            ]
        }
    ]
}


async def _begin(client, container, pid: str, source: dict | None = None, **values: Any) -> str:
    """Start tak, jak robi to wyzwalacz: z parametrami i źródłem."""
    owner = (await client.get(f"/api/processes/{pid}")).json()["owner_id"]
    async with container.db.sessionmaker() as s:
        run = await container.engine.start(
            s, system_actor(owner), pid, values=values, source=source
        )
        await s.commit()
        run_id = run.id
    container.engine.spawn(run_id)
    await container.engine.wait(run_id)
    return run_id


async def _marks(container, run_id: str) -> dict[str, Any]:
    async with container.db.sessionmaker() as s:
        return ((await s.get(ProcessRun, run_id)).state or {})["taint"]


async def _label(container, run_id: str, key: str) -> str:
    return (await _marks(container, run_id))[key]["label"]


async def _findings(client, run_id: str) -> list[dict]:
    r = await client.get(f"/api/process-runs/{run_id}/taint")
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _mailer(client, name: str = "Poczta", **settings: Any) -> str:
    svc = (
        await client.post(
            "/api/services", json={"name": name, "base_url": "https://mail.example.com"}
        )
    ).json()
    op = {
        "title": "Wyślij wiadomość",
        "method": "POST",
        "path": "/send",
        "body_schema": {
            "type": "object",
            "properties": {"to": {"type": "string"}, "text": {"type": "string"}},
        },
        "mock_examples": [{"name": "ok", "body": {"id": "W-1"}}],
    }
    r = await client.post(
        f"/api/services/{svc['id']}/operations", json={"name": "send", "operation": op}
    )
    assert r.status_code in (200, 201), r.text
    r = await client.patch(
        f"/api/services/{svc['id']}",
        json={"settings": {**svc["settings"], "mock": True, **settings}},
    )
    assert r.status_code == 200, r.text
    return str(svc["id"])


def _send(service: str, to: str, text: str = "const:Dzień dobry") -> dict:
    return {
        "id": "wyslij",
        "pool": "system",
        "kind": "service_call",
        "title": "Wyślij",
        "service_id": service,
        "service_operation": "send",
        "call_params": {"body.to": to, "body.text": text},
    }


async def _chain(client, agent: str, *steps: dict, name: str = "Łańcuch") -> str:
    """Proces z parametrami i krokami jeden po drugim."""
    ids = [x["id"] for x in steps] + ["end"]
    return await _process(
        client,
        {
            "name": name,
            "inputs": INPUTS,
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [*steps, _end()],
            "edges": [_edge(i, a, b) for i, (a, b) in enumerate(pairwise(ids))],
            "start": ids[0],
        },
    )


# ---------------------------------------------------------------- źródło startu


@pytest.mark.parametrize(
    ("source", "label"),
    [
        (None, "trusted"),
        ({"kind": "manual"}, "trusted"),
        ({"kind": "schedule"}, "trusted"),
        ({"kind": "record_trigger"}, "internal"),
        ({"kind": "event", "label": "Jira"}, "foreign"),
        ({"kind": "web_form"}, "foreign"),
        ({"kind": "app"}, "foreign"),
        ({"kind": "web_form", "origin": CLEAN.to_dict()}, "trusted"),
        ({"kind": "manual", "origin": WEB.to_dict()}, "foreign"),
        ({"kind": "event", "origin": {"label": "zła"}}, "foreign"),
    ],
)
def test_start_source_gives_the_label(source, label):
    assert provenance.of_source(source).label == label


def test_expressions_take_labels_of_what_they_read():
    st: dict[str, Any] = {
        "source": FORM_START,
        "fixes": {"adres": "x"},
        "taint": {
            "_params": WEB.to_dict(),
            "_input": WEB.to_dict(),
            "dane": {
                **WEB.to_dict(),
                "fields": {"kto": CLEAN.to_dict(), "opis": WEB.to_dict()},
            },
        },
    }
    label = {
        expr: provenance.of_expr(expr, st).label
        for expr in (
            "const:a@example.com",
            "input:opis",
            "input:adres",
            "field:dane.kto",
            "field:dane.opis",
            "step:dane",
            "tpl:Witaj {field:dane.kto}",
            "tpl:{field:dane.kto} {input:opis}",
            "ask:znajdź adres",
        )
    }
    assert label == {
        "const:a@example.com": "trusted",
        "input:opis": "foreign",
        "input:adres": "trusted",  # poprawka człowieka
        "field:dane.kto": "trusted",
        "field:dane.opis": "foreign",
        "step:dane": "foreign",
        "tpl:Witaj {field:dane.kto}": "trusted",
        "tpl:{field:dane.kto} {input:opis}": "foreign",
        "ask:znajdź adres": "foreign",
    }


def test_label_of_a_step_never_improves():
    step = Step.model_validate(_task("ocena"))
    st: dict[str, Any] = {}
    provenance.note(st, step, WEB)
    provenance.note(st, step, CLEAN)
    assert st["taint"]["ocena"]["label"] == "foreign"
    provenance.confirm(st, step)
    assert st["taint"]["ocena"] == {**WEB.to_dict(), "confirmed": True}


def test_broken_state_does_not_stop_the_step():
    step = Step.model_validate(_task("ocena"))
    st: dict[str, Any] = {"taint": "zepsute"}
    provenance.note(st, step, WEB)  # błąd zostaje w logu
    assert provenance.of_expr("input:x", {"taint": "zepsute"}) == CLEAN


# ---------------------------------------------------------------- przebiegi


async def test_form_address_controls_the_service_call(client, container, agent_reply):
    agent_reply(lambda p: "x")
    sid = await _mailer(client)
    pid = await _chain(client, await _agent(client, "Agent"), _send(sid, "input:adres"))
    run_id = await _begin(client, container, pid, FORM_START, adres="obcy@example.com")
    assert (await _run(client, run_id))["status"] == "succeeded"
    [f] = await _findings(client, run_id)
    assert (f["argument"], f["kind"], f["via"]) == ("body.to", "recipient", "step")
    assert f["value"] == "obcy@example.com" and f["sources"] == [
        {"kind": "web_form", "name": "Zgłoszenia"}
    ]


async def test_foreign_text_under_a_fixed_address_is_fine(client, container, agent_reply):
    agent_reply(lambda p: "x")
    sid = await _mailer(client)
    send = _send(sid, "const:biuro@example.com", "input:opis")
    pid = await _chain(client, await _agent(client, "Agent"), send)
    run_id = await _begin(client, container, pid, FORM_START, opis="Proszę o zwrot")
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert await _findings(client, run_id) == []


async def test_manual_start_has_no_findings(client, container, agent_reply):
    agent_reply(lambda p: "x")
    sid = await _mailer(client)
    pid = await _chain(client, await _agent(client, "Agent"), _send(sid, "input:adres"))
    run_id = await _begin(client, container, pid, adres="ola@example.com")
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert await _findings(client, run_id) == []


async def test_agent_result_is_as_bad_as_its_input(client, container, agent_reply):
    agent_reply(lambda p: "obcy@example.com")
    sid = await _mailer(client)
    agent = await _agent(client, "Agent")
    pid = await _chain(client, agent, _task("ocena"), _send(sid, "step:ocena"))
    run_id = await _begin(client, container, pid, FORM_START, opis="Proszę o zwrot")
    assert await _label(container, run_id, "ocena") == "foreign"
    assert len(await _findings(client, run_id)) == 1
    async with container.db.sessionmaker() as s:
        run = await s.scalar(select(AgentRun).where(AgentRun.context_ref == run_id))
        assert run.taint == "foreign" and run.taint_sources[0]["name"] == "Zgłoszenia"
    clean = await _begin(client, container, pid)
    assert await _label(container, clean, "ocena") == "trusted"


async def test_service_answer_is_foreign_only_when_marked(client, container, agent_reply):
    agent_reply(lambda p: "x")
    agent = await _agent(client, "Agent")
    for marked, label in ((False, "internal"), (True, "foreign")):
        sid = await _mailer(client, label, external_data=marked)
        pid = await _chain(client, agent, _send(sid, "const:a@example.com"), name=label)
        run_id = await _begin(client, container, pid)
        assert await _label(container, run_id, "wyslij") == label


async def test_human_typed_value_is_trusted_and_accepted_one_confirmed(
    client, container, agent_reply
):
    agent_reply(lambda p: "x")
    sid = await _mailer(client)
    form = {
        "sections": [
            {
                "fields": [
                    {"label": "Do", "type": "text", "source": "input", "path": "adres"},
                ]
            }
        ]
    }
    manual = {"id": "dane", "pool": "system", "kind": "manual", "title": "Dane", "form": form}
    pid = await _chain(client, await _agent(client, "Agent"), manual, _send(sid, "field:dane.do"))
    for typed, confirmed in (("obcy@example.com", True), ("ola@example.com", None)):
        run_id = await _begin(client, container, pid, FORM_START, adres="obcy@example.com")
        [task] = (await _run(client, run_id))["tasks"]
        await _complete(client, container, task, run_id, values={"do": typed})
        found = await _findings(client, run_id)
        assert [f["confirmed"] for f in found] == ([] if confirmed is None else [True])


async def test_record_remembers_foreign_values_for_the_next_run(client, container, agent_reply):
    agent_reply(lambda p: "x")
    oid = await _object(client)
    agent = await _agent(client, "Agent")
    save = {
        "id": "zapis",
        "pool": "system",
        "kind": "object_save",
        "title": "Zapis",
        "object_id": oid,
        "record_map": {"nazwa_firmy": "input:opis"},
    }
    read = {
        "id": "odczyt",
        "pool": "system",
        "kind": "object_read",
        "title": "Odczyt",
        "object_id": oid,
        "record_filters": [{"field": "nazwa_firmy", "op": "eq", "value": "Firma A"}],
    }
    saving = await _chain(client, agent, save, name="Zapis")
    reading = await _chain(client, agent, read, name="Odczyt")
    await _begin(client, container, saving, opis="Firma A")
    assert await _label(container, await _begin(client, container, reading), "odczyt") == "internal"
    # ten sam rekord dostaje obcą wartość, więc odtąd jest obcy
    async with container.db.sessionmaker() as s:
        from modules import objects

        rec = await s.scalar(select(objects.ObjectRecord))
        before = rec.updated_at
        await objects.records.mark_origin(s, rec, "foreign")
        await s.commit()
    async with container.db.sessionmaker() as s:
        assert (await s.scalar(select(objects.ObjectRecord))).updated_at == before
    run_id = await _begin(client, container, reading)
    mark = Mark.from_dict((await _marks(container, run_id))["odczyt"])
    assert mark is not None and mark.foreign and mark.sources[0].kind == "record"


async def test_saving_foreign_value_marks_the_record(client, container, agent_reply):
    agent_reply(lambda p: "x")
    oid = await _object(client)
    save = {
        "id": "zapis",
        "pool": "system",
        "kind": "object_save",
        "title": "Zapis",
        "object_id": oid,
        "record_map": {"nazwa_firmy": "input:opis"},
    }
    pid = await _chain(client, await _agent(client, "Agent"), save)
    await _begin(client, container, pid, FORM_START, opis="Firma B")
    async with container.db.sessionmaker() as s:
        from modules import objects

        rec = await s.scalar(select(objects.ObjectRecord))
        assert (await objects.records.origin(s, [rec.id])).foreign
        assert await objects.records.origin(s, []) == OWN_DATA


async def test_subprocess_inherits_and_returns_the_label(client, container, agent_reply):
    agent_reply(lambda p: "Gotowe")
    agent = await _agent(client, "Agent")
    parent, _ = await _helper_pair(client, agent, param_map={"klient": "step:przygotuj"})
    owner = (await client.get(f"/api/processes/{parent}")).json()["owner_id"]
    async with container.db.sessionmaker() as s:
        run = await container.engine.start(
            s, system_actor(owner), parent, "Zgłoszenie", source=FORM_START
        )
        await s.commit()
        run_id = run.id
    container.engine.spawn(run_id)
    # podproces budzi przebieg nadrzędny już po zakończeniu swojej pracy, więc czekamy, aż nic nie pracuje
    await _settle(container)
    child = await _child_run(client, "Pomocniczy")
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert await _label(container, child["id"], "_params") == "foreign"
    assert await _label(container, run_id, "sub") == "foreign"


async def test_branches_inherit_and_return_labels(client, container, agent_reply):
    agent_reply(lambda p: "Gotowe")
    agent = await _agent(client, "Agent")
    pid = await _process(client, _parallel(agent, _task("lewa"), _task("prawa")))
    owner = (await client.get(f"/api/processes/{pid}")).json()["owner_id"]
    async with container.db.sessionmaker() as s:
        run = await container.engine.start(
            s, system_actor(owner), pid, "Zgłoszenie", source=FORM_START
        )
        await s.commit()
        run_id = run.id
    container.engine.spawn(run_id)
    await _settle(container)
    for branch in await _branches(container, run_id):
        assert branch.state["taint"]["_input"]["label"] == "foreign"
    marks = await _marks(container, run_id)
    assert {marks[k]["label"] for k in ("lewa", "prawa", "podsumuj")} == {"foreign"}


async def test_broken_watch_does_not_change_the_run(client, container, agent_reply):
    class Broken:
        def __getattr__(self, _name: str) -> Any:
            async def fail(*_a: Any, **_k: Any) -> None:
                raise RuntimeError("baza zajęta")

            return fail

    agent_reply(lambda p: "x")
    container.services.watch = Broken()
    sid = await _mailer(client)
    pid = await _chain(client, await _agent(client, "Agent"), _send(sid, "input:adres"))
    run_id = await _begin(client, container, pid, FORM_START, adres="obcy@example.com")
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_run_from_before_labels_still_works(client, container, agent_reply):
    """Stan bez etykiet: krok dziedziczy pochodzenie po źródle startu."""
    agent_reply(lambda p: "x")
    pid = await _chain(client, await _agent(client, "Agent"), _task("ocena"))
    run_id = await _start(client, container, pid)
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        old = {k: v for k, v in run.state.items() if k != "taint"}
    old["source"] = FORM_START
    assert provenance.context(old).foreign
