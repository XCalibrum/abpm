# SPDX-License-Identifier: LicenseRef-ABPM
"""Próba procesu od początku do końca: zamknięty świat, warstwa danych, zegar, odmowy i brak śladów w danych."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any

import pytest
from sqlalchemy import func, select, text

from app.core import crypto
from app.core.db import utcnow
from app.core.errors import NotFound
from app.key_rotation import rotate_all
from modules import objects
from modules.effects import Effect
from modules.engine import ProcessRun
from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _run, _start, _task
from modules.engine.tests.test_service_call import _service
from modules.human import HumanTask, TaskResult
from modules.identity import Principal
from modules.runtime import AgentRun
from modules.twin import TwinRecord, TwinWorld
from modules.twin import service as twin_service

COMPANY = {
    "name": "Firma",
    "fields": [
        {"label": "Nazwa", "type": "text", "required": True, "unique": True},
        {"label": "Obrót", "type": "number"},
        {"label": "Notatka", "type": "text", "confidential": True},
    ],
}
FORM = {
    "sections": [
        {"fields": [{"label": "Nazwa", "type": "text"}, {"label": "Obrót", "type": "number"}]}
    ]
}
SYSTEM = [{"id": "system", "system": True}]


async def _settle(container) -> None:
    for _ in range(300):
        busy = [t for t in container.engine._driving if not t.done()]
        if not busy:
            return
        await asyncio.wait(busy, timeout=5)
    raise AssertionError("silnik nie skończył pracy")


def _step(sid: str, kind: str, **extra: Any) -> dict:
    return {"id": sid, "pool": "system", "kind": kind, "title": sid.capitalize(), **extra}


def _line(name: str, *steps: dict, **extra: Any) -> dict:
    """Proces z krokami po kolei, bez agenta."""
    every = [*steps, _end("system")]
    return {
        "name": name,
        "pools": SYSTEM,
        "steps": every,
        "edges": [_edge(i, a["id"], b["id"]) for i, (a, b) in enumerate(pairwise(every))],
        "start": every[0]["id"],
        **extra,
    }


async def _company(client, *rows: dict) -> str:
    r = await client.post("/api/objects", json=COMPANY)
    assert r.status_code == 201, r.text
    for row in rows:
        r2 = await client.post(f"/api/objects/{r.json()['id']}/records", json={"data": row})
        assert r2.status_code == 201, r2.text
    return str(r.json()["id"])


async def _records(client, object_id: str) -> list[dict]:
    items = (await client.get(f"/api/objects/{object_id}/records?sort=nazwa")).json()["items"]
    return [r["data"] for r in items]


async def _begin(client, container, pid: str, **body: Any) -> dict:
    r = await client.post("/api/twin/worlds", json={"process_id": pid, **body})
    assert r.status_code == 201, r.text
    await _settle(container)
    return await _world(client, r.json()["id"])


async def _world(client, world_id: str) -> dict:
    r = await client.get(f"/api/twin/worlds/{world_id}")
    assert r.status_code == 200, r.text
    return r.json()


async def _answer(client, container, world: dict, **body: Any) -> dict:
    task = next(t for t in world["tasks"] if t["status"] == "open")
    r = await client.post(f"/api/twin/worlds/{world['id']}/tasks/{task['id']}/complete", json=body)
    assert r.status_code == 200, r.text
    await _settle(container)
    return await _world(client, world["id"])


def _elapsed(world: dict) -> timedelta:
    return datetime.fromisoformat(world["clock"]) - datetime.fromisoformat(world["clock_start"])


async def _count(container, model: Any) -> int:
    async with container.db.sessionmaker() as s:
        return await s.scalar(select(func.count()).select_from(model)) or 0


def _everything(object_id: str) -> dict:
    """Wszystkie rodzaje kroków, które bliźniak wykonuje sam, w jednym procesie."""
    spec = _line(
        "Obsługa firmy",
        _step("dane", "manual", form=FORM, notify=True),
        _step(
            "zapis",
            "object_save",
            object_id=object_id,
            record_mode="upsert",
            record_key="nazwa",
            record_map={
                "nazwa": "field:dane.nazwa",
                "obrot": "field:dane.obrot",
                "notatka": "const:poufne",
            },
        ),
        _step("nowy", "object_save", object_id=object_id, record_map={"nazwa": "const:Zmyślona"}),
        _step("czekaj", "wait", wait_minutes=3 * 24 * 60),
        _step("odczyt", "object_read", object_id=object_id),
        _step("petla", "loop", loop_items="data:odczyt.rekordy"),
        _step(
            "licz",
            "script",
            script="def main(data):\n    return {'text': 'Firma ' + str(data['n'])}\n",
            script_inputs={"n": "data:petla.element.nazwa"},
        ),
        _step("koniec_petli", "loop_end", loop_of="petla"),
        _step("rozdziel", "fork"),
        _step("lewa", "wait", wait_minutes=60),
        _step("polacz", "join"),
        _step(
            "wynik",
            "publish",
            form={
                "read_only": True,
                "sections": [
                    {
                        "fields": [
                            {
                                "label": "Nazwa",
                                "type": "text",
                                "source": "step",
                                "step": "dane",
                                "field": "nazwa",
                            }
                        ]
                    }
                ],
            },
        ),
        _step("akceptacja", "review", form=FORM, allow_reject=True),
    )
    spec["steps"].append(_step("prawa", "manual", ack=True, instructions="Potwierdź"))
    spec["edges"] += [_edge(91, "rozdziel", "prawa"), _edge(92, "prawa", "polacz")]
    return spec


async def test_whole_process_runs_without_leaving_the_world(twin, container, exits, monkeypatch):
    """Test zbiorczy: gniazda, DNS i podprocesy są podmienione, a każda próba wyjścia oblewa test."""

    async def fired(*_args: Any) -> None:
        raise AssertionError("wyzwalacz rekordu zadziałał z bliźniaka")

    monkeypatch.setattr(objects.records, "CHANGE_HOOKS", [])
    oid = await _company(twin, {"nazwa": "Fikcyjna Huta", "obrot": 100})
    before = await _records(twin, oid)
    monkeypatch.setattr(objects.records, "CHANGE_HOOKS", [fired])
    pid = await _process(twin, _everything(oid))

    world = await _begin(twin, container, pid)
    assert world["status"] == "open" and _elapsed(world) == timedelta(0)
    world = await _answer(twin, container, world, values={"nazwa": "Fikcyjna Huta", "obrot": 250})
    assert _elapsed(world) == timedelta(days=3), "zegar czeka na człowieka w gałęzi"
    world = await _answer(twin, container, world)  # „Zrobione” w prawej gałęzi
    assert _elapsed(world) == timedelta(days=3, hours=1)
    world = await _answer(twin, container, world, values={"nazwa": "Fikcyjna Huta", "obrot": 1})

    assert world["status"] == "finished", world["refusal"] or world["runs"]
    root = next(r for r in world["runs"] if not r.get("parent_run_id"))
    assert root["status"] == "succeeded"
    outputs = "\n".join(s["output"] or "" for s in root["steps"])
    assert "Firma Fikcyjna Huta" in outputs and "Firma Zmyślona" in outputs
    assert "nie został zapisany" in outputs
    changes = {r["data"]["nazwa"]: r for r in world["records"]}
    assert changes["Fikcyjna Huta"]["change"] == "updated"
    assert changes["Fikcyjna Huta"]["data"]["obrot"] == 250
    assert changes["Zmyślona"]["change"] == "created"
    # prawdziwe dane bez zmian, pole poufne zaszyfrowane także w warstwie próby
    assert await _records(twin, oid) == before
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(TwinRecord)))
        assert any(crypto.is_sealed(r.data.get("notatka")) for r in rows)
        assert "poufne" not in str([r.data for r in rows])
        for table in ("record_locks", "run_write_journal", "process_run_records"):
            assert await s.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608
    for model in (TaskResult, Effect, AgentRun):
        assert await _count(container, model) == 0


async def test_trial_is_invisible_everywhere_else(twin, container):
    pid = await _process(twin, _line("Pytanie", _step("dane", "manual", form=FORM, notify=True)))
    world = await _begin(twin, container, pid)
    [run], [task] = world["runs"], world["tasks"]
    assert (await twin.get("/api/process-runs")).json()["items"] == []
    assert (await twin.get(f"/api/process-runs?process_id={pid}")).json()["items"] == []
    assert (await twin.get("/api/tasks")).json()["items"] == []
    assert (await twin.get("/api/attention/groups")).json() in ([], {"items": []}, {"groups": []})
    for url in (f"/api/process-runs/{run['id']}", f"/api/tasks/{task['id']}"):
        assert (await twin.get(url)).status_code == 404, url
    for action in ("cancel", "retry", "resume"):
        r = await twin.post(f"/api/process-runs/{run['id']}/{action}", json={})
        assert r.status_code in (403, 404), (action, r.text)
    r = await twin.post(f"/api/tasks/{task['id']}/complete", json={"values": {}})
    assert r.status_code in (403, 404), r.text
    r = await twin.post("/api/process-runs/delete", json={"ids": [run["id"]]})
    assert r.status_code == 404, r.text
    async with container.db.sessionmaker() as s:
        row = await s.get(HumanTask, task["id"])
        assert row is not None and row.status == "open" and row.notify is False
    assert await container.engine.tick() == 0

    world = await _answer(twin, container, world, values={"nazwa": "A", "obrot": 1})
    assert world["status"] == "finished"
    assert (await twin.get("/api/process-runs")).json()["items"] == []


async def test_doctor_does_not_count_trials(twin, container):
    from modules.repair import doctor

    pid = await _process(twin, _line("Krótki", _step("w", "wait", wait_minutes=1)))
    await _begin(twin, container, pid)
    async with container.db.sessionmaker() as s:
        assert await doctor.count_runs(s, pid) == 0


async def test_agent_step_is_refused(twin, container, exits, agent_reply):
    fake = agent_reply(lambda p: "nie powinno paść")
    agent = await _agent(twin, "Analityk")
    pid = await _process(
        twin,
        {
            "name": "Z agentem",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("analiza"), _end()],
            "edges": [_edge(1, "analiza", "end")],
            "start": "analiza",
        },
    )
    r = await twin.post("/api/twin/worlds", json={"process_id": pid})
    assert r.status_code == 409 and r.json()["error"]["code"] == "twin.not_ready", r.text
    assert "krok agenta" in r.text
    assert await _count(container, TwinWorld) == 0

    world = await _begin(twin, container, pid, partial=True)
    assert world["status"] == "refused" and "krok agenta" in world["refusal"]["message"]
    assert world["runs"][0]["status"] == "failed"
    assert fake.prompts == [] and await _count(container, AgentRun) == 0


async def test_agent_run_is_refused_even_without_context(twin, container, agent_reply):
    """Wołający zgubił kontekst świata: rozstrzyga baza."""
    agent_reply(lambda p: "nie powinno paść")
    agent = await _agent(twin, "Analityk")
    pid = await _process(twin, _line("Pytanie", _step("dane", "manual", form=FORM)))
    world = await _begin(twin, container, pid)
    async with container.db.sessionmaker() as s:
        owner = await s.scalar(select(ProcessRun.owner_id))
    with pytest.raises(Exception, match="nie działa w bliźniaku"):
        await container.runs.start(
            agent_id=agent,
            prompt="x",
            owner_id=owner,
            kind="process",
            context_ref=world["runs"][0]["id"],
        )
    assert await _count(container, AgentRun) == 0


async def test_service_call_is_unknown_and_error_path_is_not_taken(twin, container, exits):
    """Także w trybie MOCK. Ścieżka błędu udawałaby awarię, której nikt nie sprawdził."""
    sid = await _service(twin, [{"name": "ok", "body": {"stan": "20"}}])
    call = _step(
        "kredyt",
        "service_call",
        service_id=sid,
        service_operation="credit",
        call_params={"city": "const:Lublin", "body.AmountCreditLimit": "const:5"},
    )
    spec = _line("Kredyt", call)
    spec["steps"].append(_step("blad", "manual", ack=True, instructions="Błąd"))
    spec["edges"] += [
        {"id": "e8", "source": "kredyt", "target": "blad", "kind": "error"},
        _edge(9, "blad", "end"),
    ]
    pid = await _process(twin, spec)
    world = await _begin(twin, container, pid, partial=True)
    assert world["status"] == "refused" and world["refusal"]["code"] == "twin.unknown"
    assert "nieznane w bliźniaku" in world["refusal"]["message"]
    assert world["tasks"] == [] and await _count(container, Effect) == 0


async def test_swallowed_refusal_still_ends_the_trial(twin, container, exits, monkeypatch):
    """Krok łapie wyjątek szeroko i kończy się sukcesem, a próba i tak jest odrzucona."""
    from app.core import script, world

    async def careless(*_args: Any, **_kwargs: Any) -> dict:
        try:
            world.forbid("test.door")
        except Exception:
            return {"text": "udało się"}
        return {}

    monkeypatch.setattr(script, "run_script", careless)
    pid = await _process(
        twin,
        _line(
            "Skrypt",
            _step("licz", "script", script="def main(data):\n    return {}\n"),
            _step("dalej", "manual", ack=True, instructions="x"),
        ),
    )
    world_ = await _begin(twin, container, pid)
    assert world_["status"] == "refused" and world_["refusal"]["door"] == "test.door"
    assert world_["tasks"] == []


async def test_subprocess_stays_in_the_world(twin, container, exits):
    oid = await _company(twin)
    child = await _process(
        twin,
        _line(
            "Dziecko",
            _step("zapis", "object_save", object_id=oid, record_map={"nazwa": "const:Z dziecka"}),
            _step("w", "wait", wait_minutes=30),
        ),
    )
    pid = await _process(twin, _line("Rodzic", _step("sub", "subprocess", process_id=child)))
    world = await _begin(twin, container, pid)
    assert world["status"] == "finished", world
    assert len(world["runs"]) == 2 and all(r["status"] == "succeeded" for r in world["runs"])
    assert _elapsed(world) == timedelta(minutes=30) and await _records(twin, oid) == []


async def test_error_handler_runs_only_inside_the_world(twin, container, exits):
    container.repair.enabled_override = True
    handler = await _process(twin, _line("Obsługa", _step("w", "wait", wait_minutes=5)))
    pid = await _process(
        twin,
        _line(
            "Psuje się",
            _step("licz", "script", script="def main(data):\n    return data['brak']\n"),
            error_handling="process",
            error_process_id=handler,
        ),
    )
    world = await _begin(twin, container, pid)
    assert sorted(r["status"] for r in world["runs"]) == ["failed", "succeeded"]
    assert world["status"] == "finished"
    assert (await twin.get("/api/repair/cases")).json()["items"] == []
    async with container.db.sessionmaker() as s:
        assert await s.scalar(select(func.count()).where(ProcessRun.world_id.is_(None))) == 0


async def test_records_are_read_from_base_and_changed_only_in_the_layer(twin, container):
    oid = await _company(twin, {"nazwa": "A", "obrot": 1}, {"nazwa": "B", "obrot": 2})
    raise_b = _step(
        "zapis",
        "object_save",
        object_id=oid,
        record_mode="upsert",
        record_key="nazwa",
        record_map={"nazwa": "const:B", "obrot": "const:50"},
    )
    big = {"op": "and", "items": [{"field": "obrot", "op": "gt", "value": "const:10"}]}
    read = _step("odczyt", "object_read", object_id=oid, record_filters=big)
    pid = await _process(twin, _line("Odczyt", raise_b, read))
    world = await _begin(twin, container, pid)
    assert world["status"] == "finished", world
    output = next(s for s in world["runs"][0]["steps"] if s["step_id"] == "odczyt")["output"]
    assert "B" in output and "50" in output and "| A" not in output
    # drugi świat zaczyna od prawdziwych danych, a nie od poprzedniej próby
    other = await _begin(twin, container, await _process(twin, _line("Sam odczyt", read)))
    assert "50" not in (other["runs"][0]["steps"][0]["output"] or "")
    assert [r["obrot"] for r in await _records(twin, oid)] == [1, 2]


async def test_unique_field_sees_base_and_layer(twin, container):
    oid = await _company(twin, {"nazwa": "A"})
    add = {"object_id": oid, "record_map": {"nazwa": "const:A"}}
    world = await _begin(
        twin, container, await _process(twin, _line("Dubel", _step("zapis", "object_save", **add)))
    )
    assert world["runs"][0]["status"] == "failed" and world["records"] == []
    add = {"object_id": oid, "record_map": {"nazwa": "const:C"}}
    twice = _line("Dwa", _step("z1", "object_save", **add), _step("z2", "object_save", **add))
    world = await _begin(twin, container, await _process(twin, twice))
    assert world["runs"][0]["status"] == "failed" and len(world["records"]) == 1


async def test_clock_start_and_horizon(twin, container, monkeypatch):
    pid = await _process(twin, _line("Długo", _step("w", "wait", wait_minutes=43_200)))
    world = await _begin(twin, container, pid, at="2030-01-31T08:00:00+00:00")
    assert world["clock_start"].startswith("2030-01-31T08:00:00")
    assert world["clock"].startswith("2030-03-02T08:00:00") and world["status"] == "finished"
    assert world["runs"][0]["finished_at"].startswith("2030-03-02")
    for bad in ("1990-01-01T00:00:00+00:00", "2030-01-31T08:00:00"):
        r = await twin.post("/api/twin/worlds", json={"process_id": pid, "at": bad})
        assert r.status_code == 422, r.text
    monkeypatch.setattr(twin_service, "HORIZON", timedelta(days=5))
    world = await _begin(twin, container, pid)
    assert world["status"] == "refused" and world["refusal"]["door"] == "clock"
    assert _elapsed(world) == timedelta(0)


async def test_endless_loop_on_a_virtual_clock_hits_the_step_limit(twin, container, monkeypatch):
    from modules.engine import worlds

    monkeypatch.setattr(worlds, "MAX_WORLD_STEPS", 12)
    pid = await _process(
        twin,
        _line(
            "Kręci się",
            _step("petla", "loop", loop_mode="count", loop_count=50),
            _step("w", "wait", wait_minutes=1),
            _step("koniec_petli", "loop_end", loop_of="petla"),
        ),
    )
    world = await _begin(twin, container, pid)
    assert world["status"] == "refused" and world["refusal"]["door"] == "world.steps"


async def test_restart_continues_the_trial(twin, container, monkeypatch):
    """Węzeł zginął między ruchem przebiegu a przesunięciem zegara: cykl silnika kończy pracę."""
    pid = await _process(twin, _line("Czeka", _step("w", "wait", wait_minutes=10)))

    async def dead(_world_id: str, **_kw: Any) -> bool:
        return False

    with monkeypatch.context() as m:
        m.setattr(container.engine, "settle_world", dead)
        world = await _begin(twin, container, pid)
    assert world["status"] == "open" and world["runs"][0]["status"] == "waiting_time"
    await container.engine.settle_worlds()
    await _settle(container)
    world = await _world(twin, world["id"])
    assert world["status"] == "finished" and _elapsed(world) == timedelta(minutes=10)


async def test_advance_cancel_and_delete(twin, container):
    spec = _line("Dwie drogi", _step("rozdziel", "fork"), _step("w", "wait", wait_minutes=60))
    spec["steps"] += [_step("p", "manual", ack=True, instructions="x"), _step("polacz", "join")]
    spec["edges"] = [
        _edge(1, "rozdziel", "w"),
        _edge(2, "rozdziel", "p"),
        _edge(3, "w", "polacz"),
        _edge(4, "p", "polacz"),
        _edge(5, "polacz", "end"),
    ]
    pid = await _process(twin, spec)
    world = await _begin(twin, container, pid)
    url = f"/api/twin/worlds/{world['id']}"
    assert _elapsed(world) == timedelta(0)
    assert (await twin.post(f"{url}/advance")).json()["moved"] is True
    await _settle(container)
    assert _elapsed(await _world(twin, world["id"])) == timedelta(hours=1)
    assert (await twin.post(f"{url}/advance")).json()["moved"] is False
    assert (await twin.delete(url)).status_code == 409
    world = (await twin.post(f"{url}/cancel")).json()
    await _settle(container)
    assert world["status"] == "cancelled"
    assert "running" not in {r["status"] for r in world["runs"]}
    assert all(t["status"] == "cancelled" for t in world["tasks"])
    assert (await twin.post(f"{url}/cancel")).status_code == 409
    assert (await twin.delete(url)).status_code == 204
    for model in (TwinWorld, TwinRecord, ProcessRun, HumanTask):
        assert await _count(container, model) == 0


async def test_switch_off_by_default_and_stops_open_trials(client, container):
    pid = await _process(
        client, _line("Pytanie", _step("dane", "manual", ack=True, instructions="x"))
    )
    r = await client.post("/api/twin/worlds", json={"process_id": pid})
    assert r.status_code == 409 and r.json()["error"]["code"] == "twin.disabled"
    await client.put("/api/settings/twin.enabled", json={"value": True})
    world = await _begin(client, container, pid)
    await client.put("/api/settings/twin.enabled", json={"value": False})
    task = world["tasks"][0]["id"]
    url = f"/api/twin/worlds/{world['id']}"
    r = await client.post(f"{url}/tasks/{task}/complete", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "twin.disabled"
    assert (await client.post(f"{url}/cancel")).status_code == 200


async def test_engine_without_the_port_refuses(twin, container):
    pid = await _process(twin, _line("Czeka", _step("w", "wait", wait_minutes=10)))
    world = await _begin(twin, container, pid)
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, world["runs"][0]["id"])
        run.status, run.finished_at, run.current_step = "running", None, "w"
        await s.commit()
    container.engine.worlds = None
    container.engine.spawn(run.id)
    await _settle(container)
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run.id)
        assert run.status == "failed" and "nie jest dostępny" in run.error


async def test_trial_belongs_to_its_owner(twin, container):
    pid = await _process(twin, _line("Krótki", _step("w", "wait", wait_minutes=1)))
    world = await _begin(twin, container, pid)
    stranger = Principal("u-obcy", "obcy", "Obca osoba", permissions=frozenset({"process.run"}))
    admin = Principal("u-admin", "admin", "Administrator", permissions=frozenset({"user.manage"}))
    async with container.db.sessionmaker() as s:
        for call in (container.twins.get, container.twins.cancel, container.twins.delete):
            with pytest.raises(NotFound):
                await call(s, stranger, world["id"])
        assert (await container.twins.listing(s, stranger, limit=10, offset=0))["total"] == 0
        assert (await container.twins.get(s, admin, world["id"])).id == world["id"]


async def test_old_trials_are_pruned(twin, container):
    pid = await _process(twin, _line("Krótki", _step("w", "wait", wait_minutes=1)))
    old = await _begin(twin, container, pid)
    async with container.db.sessionmaker() as s:
        row = await s.get(TwinWorld, old["id"])
        row.finished_at = utcnow() - timedelta(days=twin_service.KEEP_DAYS + 1)
        await s.commit()
    new = await _begin(twin, container, pid)
    listed = (await twin.get("/api/twin/worlds")).json()
    assert [w["id"] for w in listed["items"]] == [new["id"]] and listed["total"] == 1


async def test_key_rotation_covers_the_layer(twin, container):
    oid = await _company(twin)
    record_map = {"nazwa": "const:A", "notatka": "const:sekret"}
    save = _step("zapis", "object_save", object_id=oid, record_map=record_map)
    world = await _begin(twin, container, await _process(twin, _line("Zapis", save)))
    assert (await rotate_all(container.db.sessionmaker))["twin_records"] == 1
    assert (await _world(twin, world["id"]))["records"][0]["data"]["notatka"] == "sekret"


async def test_normal_run_next_to_a_trial_is_untouched(twin, container):
    """Zwykły przebieg zapisuje do bazy, trafia na listę i czeka na prawdziwy zegar."""
    oid = await _company(twin)
    save = _step("zapis", "object_save", object_id=oid, record_map={"nazwa": "const:Prawdziwa"})
    pid = await _process(twin, _line("Zapis", save, _step("w", "wait", wait_minutes=10)))
    world = await _begin(twin, container, pid)
    assert world["status"] == "finished" and await _records(twin, oid) == []
    run_id = await _start(twin, container, pid)
    run = await _run(twin, run_id)
    assert run["status"] == "waiting_time"
    assert [r["nazwa"] for r in await _records(twin, oid)] == ["Prawdziwa"]
    assert [r["id"] for r in (await twin.get("/api/process-runs")).json()["items"]] == [run_id]
    async with container.db.sessionmaker() as s:
        row = await s.get(ProcessRun, run_id)
        assert row is not None and row.world_id is None
        assert abs((row.created_at - utcnow()).total_seconds()) < 60
