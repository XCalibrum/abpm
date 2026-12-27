# SPDX-License-Identifier: LicenseRef-ABPM
"""Punkty kontrolne: linia na procesie, czekanie na gałęzie, poprawki za zgodą człowieka i odrzucenie procesu."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select

from modules.audit import AuditLog
from modules.engine import ProcessRun, StepRun, checkpoints
from modules.engine.tests.test_engine import (
    _agent,
    _complete,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)
from modules.engine.tests.test_parallel import _ack, _branches, _fork, _join, _settle
from modules.processes import ProcessSpec, validate
from modules.processes import checkpoints as lines
from modules.runtime import AgentRun

OK = '```abpm-check\n{"ok": true, "summary": "Zgadza się", "remarks": [], "corrections": []}\n```'


def _check(corrections: list[dict[str, Any]], *remarks: str, ok: bool = False) -> str:
    body = {"ok": ok, "summary": "Kwota się nie zgadza", "remarks": list(remarks)}
    return f"```abpm-check\n{json.dumps({**body, 'corrections': corrections})}\n```"


def _wrong(step: str = "policz") -> dict[str, Any]:
    return {"step": step, "field": "data.kwota", "value": 120, "reason": "Suma pozycji to 120"}


def _point(cid: str = "punkt", after: str | list[str] = "policz", **extra: Any) -> dict:
    return {
        "id": cid,
        "title": cid.capitalize(),
        "after": [after] if isinstance(after, str) else after,
        "instructions": "Sprawdź sumy",
        **extra,
    }


def _linear(agent: str, *points: dict) -> dict:
    return {
        "name": "Kontrolowany",
        "pools": [{"id": "a", "agent_id": agent}],
        "start": "policz",
        "steps": [_task("policz"), _task("wyslij"), _end()],
        "edges": [_edge(1, "policz", "wyslij"), _edge(2, "wyslij", "end")],
        "checkpoints": list(points),
    }


def _reply(check: str):
    def reply(p: str) -> str:
        if "punkt kontrolny" in p:
            return check
        if "Twój krok: „Policz”" in p:
            return 'Policzone.\n```abpm-data\n{"kwota": 100, "waluta": "PLN"}\n```'
        return "Wysłane"

    return reply


async def _open_tasks(client) -> list[dict[str, Any]]:
    items = (await client.get("/api/tasks")).json()["items"]
    return [t for t in items if t["status"] == "open"]


async def _state(container, run_id: str) -> dict[str, Any]:
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        assert run is not None
        return run.state


async def _records(container, kind: str = "checkpoint") -> list[StepRun]:
    async with container.db.sessionmaker() as s:
        rows = await s.scalars(select(StepRun).where(StepRun.kind == kind).order_by(StepRun.seq))
        return list(rows)


async def _launch(client, container, agent_reply, check: str, *points: dict):
    fake = agent_reply(_reply(check))
    agent = await _agent(client, "Księgowy")
    pid = await _process(client, _linear(agent, *(points or (_point(),))))
    run_id = await _start(client, container, pid, "Faktura testowa")
    await _settle(container)
    return fake, run_id


# ------------------------------------------------------------------- linia


def _diamond() -> dict:
    """Rozdziel na krótką gałąź (a) i długą (b1, b2)."""
    return {
        "name": "Linie",
        "start": "rozdziel",
        "pools": [{"id": "system", "system": True}],
        "steps": [_fork(), _ack("a"), _ack("b1"), _ack("b2"), _join(), _end("system")],
        "edges": [
            _edge(1, "rozdziel", "a"),
            _edge(2, "rozdziel", "b1"),
            _edge(3, "a", "polacz"),
            _edge(4, "b1", "b2"),
            _edge(5, "b2", "polacz"),
            _edge(6, "polacz", "end"),
        ],
    }


def test_line_cuts_every_path_at_its_height():
    spec = ProcessSpec.model_validate({**_diamond(), "checkpoints": [_point(after="b1")]})
    point = spec.checkpoints[0]
    assert lines.above(spec, point) == {"rozdziel", "b1"}
    assert lines.cut(spec, point) == {("rozdziel", "a"), ("b1", "b2")}
    assert validate(spec) == []


def test_line_follows_a_step_inserted_into_a_cut_edge():
    base = _diamond()
    base["steps"].append(_ack("nowy"))
    base["edges"] = [e for e in base["edges"] if e["id"] != "e4"]
    base["edges"] += [_edge(7, "b1", "nowy"), _edge(8, "nowy", "b2")]
    spec = ProcessSpec.model_validate({**base, "checkpoints": [_point(after="b1")]})
    assert ("b1", "nowy") in lines.cut(spec, spec.checkpoints[0])


def test_validation_of_lines():
    def codes(*points: dict) -> set[str]:
        spec = ProcessSpec.model_validate({**_diamond(), "checkpoints": list(points)})
        return {i.code for i in validate(spec)}

    assert codes(_point(after="end")) == {"processes.checkpoint_empty"}
    assert "processes.checkpoint_step" in codes(_point(after=["b1", "brak"]))
    assert codes(_point("p1", "a"), _point("p2", "b1")) == {"processes.checkpoint_crossed"}
    assert codes(_point("p1", "b1"), _point("p2", "b1")) == {"processes.checkpoint_same"}
    assert codes(_point("p1", "b1"), _point("p2", "b2")) == set()
    assert "processes.checkpoint_id" in codes(_point("a", "b1"))


# ------------------------------------------------------------------- przebieg


async def test_passes_without_a_human_when_everything_is_right(client, container, agent_reply):
    fake, run_id = await _launch(client, container, agent_reply, OK)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert [s["kind"] for s in run["steps"]] == ["task", "checkpoint", "task", "end"]
    assert run["steps"][1]["note"] == "W porządku"
    prompt = fake.prompts[1]
    assert "Sprawdź sumy" in prompt and '"kwota": 100' in prompt and "Faktura testowa" in prompt
    assert 'step="policz"' in prompt and "Wysłane" not in prompt
    assert await _open_tasks(client) == []


async def test_accepted_corrections_change_the_data(client, container, agent_reply):
    proposed = [_wrong(), {"step": "policz", "field": "data.waluta", "value": "EUR"}]
    fake, run_id = await _launch(client, container, agent_reply, _check(proposed))
    assert (await _run(client, run_id))["status"] == "waiting_human"
    (task,) = await _open_tasks(client)
    assert task["kind"] == "checkpoint"
    found = task["prefill"]["$checkpoint"]["corrections"]
    assert [(c["before"], c["after"]) for c in found] == [("100", "120"), ("PLN", "EUR")]
    assert "- było: 100\n- będzie: 120" in task["body"]

    await _complete(client, container, task, run_id, decision="approve", values={"accept": ["1"]})
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    state = await _state(container, run_id)
    assert state["data"]["policz"] == {"kwota": 120, "waluta": "PLN"}
    assert [(c["field"], c["before"], c["after"]) for c in state["corrections"]] == [
        ("data.kwota", "100", "120")
    ]
    # następny krok widzi poprawkę, a historia kroku zostaje
    assert "było 100, jest 120" in fake.prompts[-1]
    assert "Przyjęte poprawki: 1 z 2." in run["steps"][1]["note"]
    async with container.db.sessionmaker() as s:
        row = await s.scalar(select(AuditLog).where(AuditLog.action == "process.checkpoint"))
    assert row is not None and row.data["changes"][0]["before"] == "100"


async def test_continue_without_changes(client, container, agent_reply):
    _fake, run_id = await _launch(client, container, agent_reply, _check([_wrong()]))
    (task,) = await _open_tasks(client)
    await _complete(client, container, task, run_id, decision="approve", values={"accept": []})
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert (await _state(container, run_id))["data"]["policz"]["kwota"] == 100


async def test_rejection_cancels_the_whole_process(client, container, agent_reply):
    fake, run_id = await _launch(client, container, agent_reply, _check([_wrong()]))
    (task,) = await _open_tasks(client)
    r = await client.post(f"/api/tasks/{task['id']}/complete", json={"decision": "reject"})
    assert r.status_code == 422
    await _complete(client, container, task, run_id, decision="reject", text="Zła faktura")
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "cancelled"
    assert run["error"] == "Odrzucony w punkcie kontrolnym „Punkt”: Zła faktura"
    assert run["steps"][1]["status"] == "rejected"
    assert not any("Twój krok: „Wyslij”" in p for p in fake.prompts)


async def test_unknown_correction_is_refused(client, container, agent_reply):
    _fake, _run_id = await _launch(client, container, agent_reply, _check([_wrong()]))
    (task,) = await _open_tasks(client)
    r = await client.post(
        f"/api/tasks/{task['id']}/complete",
        json={"decision": "approve", "values": {"accept": ["9"]}},
    )
    assert r.status_code == 422


async def test_unreadable_report_never_passes_silently(client, container, agent_reply):
    _fake, run_id = await _launch(client, container, agent_reply, "Chyba jest dobrze")
    assert (await _run(client, run_id))["status"] == "waiting_human"
    (task,) = await _open_tasks(client)
    assert "Chyba jest dobrze" in task["body"]


async def test_failed_agent_stops_the_run_and_resume_checks_again(client, container, agent_reply):
    _fake, run_id = await _launch(client, container, agent_reply, "FAIL brak modelu")
    run = await _run(client, run_id)
    assert run["status"] == "failed"
    fake = agent_reply(_reply(OK))
    r = await client.post(f"/api/process-runs/{run_id}/resume", json={})
    assert r.status_code == 200, r.text
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert "punkt kontrolny" in fake.prompts[0]
    assert [x.status for x in await _records(container)] == ["failed", "done"]


async def test_two_lines_run_from_the_top(client, container, agent_reply):
    _fake, run_id = await _launch(
        client, container, agent_reply, OK, _point("drugi", "wyslij"), _point("pierwszy", "policz")
    )
    run = await _run(client, run_id)
    assert [s["title"] for s in run["steps"]] == [
        "Policz",
        "Pierwszy",
        "Wyslij",
        "Drugi",
        "Koniec",
    ]
    timeline = (await client.get(f"/api/process-runs/{run_id}/timeline")).json()
    assert [e["edge"]["id"] for e in timeline["events"] if e["edge"]] == ["e1", "e2"]


async def test_agent_of_a_checkpoint_only_reads(client, container, agent_reply):
    _fake, _run_id = await _launch(client, container, agent_reply, OK, _point(model="opus-mocny"))
    async with container.db.sessionmaker() as s:
        runs = list(await s.scalars(select(AgentRun).where(AgentRun.kind == "process")))
        limits = [await checkpoints.restriction_for_run(s, r) for r in runs]
    assert [x.model for x in limits if x is not None] == ["opus-mocny"]
    assert sum(x is None for x in limits) == 2


# ------------------------------------------------------------------- gałęzie równoległe


def _parallel(agent: str, *points: dict, when: str = "") -> dict:
    edges = [
        _edge(1, "rozdziel", "policz"),
        _edge(2, "rozdziel", "odhacz"),
        _edge(3, "policz", "polacz"),
        _edge(4, "odhacz", "potem"),
        _edge(5, "potem", "polacz"),
        _edge(6, "polacz", "wyslij"),
        _edge(7, "wyslij", "end"),
    ]
    if when:
        edges[1]["when"] = {"source": "input:x", "op": "eq", "value": when}
    return {
        "name": "Równoległy z punktem",
        "start": "rozdziel",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            _fork(),
            _task("policz"),
            _ack("odhacz"),
            _task("potem"),
            _join(),
            _task("wyslij"),
            _end(),
        ],
        "edges": edges,
        "inputs": {
            "sections": [
                {"fields": [{"key": "x", "label": "X", "type": "text", "required": False}]}
            ]
        },
        "checkpoints": list(points),
    }


async def _parallel_run(client, container, agent_reply, check: str, **spec: Any):
    fake = agent_reply(_reply(check))
    agent = await _agent(client, "Księgowy")
    pid = await _process(client, _parallel(agent, _point(after=["policz", "odhacz"]), **spec))
    run_id = await _start(client, container, pid)
    await _settle(container)
    return fake, run_id


def _checks(fake) -> list[str]:
    return [p for p in fake.prompts if "punkt kontrolny" in p]


async def test_line_waits_for_every_active_branch(client, container, agent_reply):
    fake, run_id = await _parallel_run(client, container, agent_reply, _check([_wrong()]))
    assert _checks(fake) == []
    left, right = await _branches(container, run_id)
    assert (left.status, right.status) == ("waiting_time", "waiting_human")
    assert (await client.get(f"/api/process-runs/{left.id}")).json()["waiting_checkpoint"]

    (ack,) = await _open_tasks(client)
    await _complete(client, container, ack, ack["run_id"])
    await _settle(container)
    assert len(_checks(fake)) == 1
    (task,) = await _open_tasks(client)
    assert task["kind"] == "checkpoint"
    await _complete(client, container, task, task["run_id"], decision="approve")
    await _settle(container)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert (await _state(container, run_id))["data"]["policz"]["kwota"] == 120
    assert [b.status for b in await _branches(container, run_id)] == ["succeeded", "succeeded"]
    assert [x.status for x in await _records(container)] == ["done"]


async def test_skipped_branch_does_not_block_the_line(client, container, agent_reply):
    fake, run_id = await _parallel_run(client, container, agent_reply, OK, when="nie ma")
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert len(_checks(fake)) == 1


async def test_rejection_in_a_branch_stops_every_branch(client, container, agent_reply):
    fake, run_id = await _parallel_run(client, container, agent_reply, _check([_wrong()]))
    (ack,) = await _open_tasks(client)
    await _complete(client, container, ack, ack["run_id"])
    await _settle(container)
    (task,) = await _open_tasks(client)
    await _complete(client, container, task, task["run_id"], decision="reject", text="Nie")
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "cancelled"
    assert {b.status for b in await _branches(container, run_id)} <= {"cancelled", "succeeded"}
    assert await _open_tasks(client) == []
    assert not any("Twój krok: „Wyslij”" in p for p in fake.prompts)


async def test_cancel_while_branches_wait_at_the_line(client, container, agent_reply):
    _fake, run_id = await _parallel_run(client, container, agent_reply, OK)
    r = await client.post(f"/api/process-runs/{run_id}/cancel")
    assert r.status_code == 200, r.text
    await _settle(container)
    assert {b.status for b in await _branches(container, run_id)} == {"cancelled"}


async def test_lost_wakeup_is_recovered_by_the_tick(client, container, agent_reply):
    fake, run_id = await _parallel_run(client, container, agent_reply, OK)
    (ack,) = await _open_tasks(client)
    poke = container.engine._poke_checkpoints
    container.engine._poke_checkpoints = _nothing
    await _complete(client, container, ack, ack["run_id"])
    await _settle(container)
    container.engine._poke_checkpoints = poke
    await container.engine._wake_checkpoints()
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert len(_checks(fake)) == 1


async def _nothing(run_id: str) -> int:
    return 0


# ------------------------------------------------------------------- pętla


async def test_line_inside_a_loop_checks_every_round(client, container, agent_reply):
    fake = agent_reply(_reply(OK))
    agent = await _agent(client, "Księgowy")
    pid = await _process(
        client,
        {
            "name": "Pętla z punktem",
            "start": "petla",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "petla",
                    "pool": "system",
                    "kind": "loop",
                    "title": "Pętla",
                    "loop_mode": "count",
                    "loop_count": 3,
                },
                _task("policz"),
                {
                    "id": "koniec_petli",
                    "pool": "system",
                    "kind": "loop_end",
                    "title": "Koniec pętli",
                    "loop_of": "petla",
                },
                _end(),
            ],
            "edges": [
                _edge(1, "petla", "policz"),
                _edge(2, "policz", "koniec_petli"),
                _edge(3, "koniec_petli", "end"),
            ],
            "checkpoints": [_point(after="policz")],
        },
    )
    run_id = await _start(client, container, pid)
    await _settle(container)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert len(_checks(fake)) == 3
