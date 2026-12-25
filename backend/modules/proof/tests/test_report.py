# SPDX-License-Identifier: LicenseRef-ABPM
"""Raport z zapisanego przebiegu przez API: treść, ucięte zdarzenia i dostęp do cudzych przebiegów."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import func, select

from modules import identity
from modules.agents import Agent
from modules.engine import ProcessRun, StepRun
from modules.identity import sessions
from modules.processes import Process
from modules.runtime import AgentRun, RunEvent
from modules.runtime.manager import bounded_event

PASSWORD = "Atrapa-Testowa#7x9-test"
FIRST = (
    "Faktura FV/12/2026 na 1 240,50 zł, odsetki 88,40 zł.\n"
    '```abpm-proof\n{"claims": [{"id": "c1", "kind": "quote", "from": ["t1:items[0].total"], "value": 1240.5}]}\n```'
)


def call(use_id: str, result: str) -> list[tuple[str, dict[str, Any]]]:
    return [
        ("tool_use", {"id": use_id, "name": "mcp__erp__faktury", "input": {}}),
        ("tool_result", {"tool_use_id": use_id, "is_error": False, "text": result}),
    ]


INVOICES = json.dumps({"status": 200, "data": {"items": [{"no": "FV/12/2026", "total": 1240.5}]}})


async def add_run(s, agent_id: str, events=(), **fields: Any) -> AgentRun:
    run = AgentRun(
        **{
            "agent_id": agent_id,
            "agent_version": 1,
            "prompt": "Sprawdź faktury",
            "workdir": "w1",
            "session_id": "s1",
            "status": "succeeded",
            "owner_id": (await s.get_one(Agent, agent_id)).owner_id,
            **fields,
        }
    )
    s.add(run)
    await s.flush()
    for seq, (kind, data) in enumerate(events, 1):
        s.add(RunEvent(run_id=run.id, seq=seq, kind=kind, data=bounded_event(data)))
    return run


@pytest.fixture
async def world(client, container):
    """Ola uruchomiła proces Kasi (dwa kroki), Jan jest obcy, Ewa to audytorka."""
    agent = await client.post("/api/agents", json={"name": "Pomocnik", "role": "Pomoc"})
    agent_id = agent.json()["id"]
    users = {}
    async with container.db.sessionmaker() as s:
        for name, roles in (
            ("ola", ["executor"]),
            ("jan", ["executor"]),
            ("kasia", ["process_author"]),
            ("ewa", ["auditor"]),
        ):
            user = await identity.service.create_user(s, name, name, roles)
            await sessions.set_password(s, user, PASSWORD)
            users[name] = user.id
        process = Process(name="Faktury", spec={"name": "Faktury"}, owner_id=users["kasia"])
        s.add(process)
        await s.flush()
        prun = ProcessRun(
            owner_id=users["ola"],
            process_id=process.id,
            process_version=1,
            name="Faktury",
            spec={"name": "Faktury"},
            status="succeeded",
        )
        s.add(prun)
        await s.flush()
        common = {"kind": "process", "context_ref": prun.id, "owner_id": users["ola"]}
        first = await add_run(s, agent_id, call("u1", INVOICES), result_text=FIRST, **common)
        second = await add_run(
            s,
            agent_id,
            prompt="Wyniki wcześniejszych kroków:\n" + FIRST,
            result_text="Do zapłaty 1240,50 zł i odsetki 88,40 zł.",
            session_id="s2",
            **common,
        )
        for seq, run in enumerate((first, second), 1):
            s.add(
                StepRun(
                    run_id=prun.id,
                    seq=seq,
                    step_id=f"k{seq}",
                    title=f"Krok {seq}",
                    kind="task",
                    status="done",
                    agent_run_id=run.id,
                )
            )
        await s.commit()
        ids = {"agent": agent_id, "run": first.id, "process": prun.id}
    container.settings.auth_enabled = True
    headers = {}
    for name in users:
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        headers[name] = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    return headers, ids


async def test_agent_run_report(client, world):
    headers, ids = world
    r = await client.get(f"/api/proof/runs/{ids['run']}", headers=headers["ola"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert {f["text"]: (f["state"], f["source"]) for f in body["findings"]} == {
        "FV/12/2026": ("grounded", "t1"),
        "1 240,50": ("grounded", "t1"),
        "88,40": ("naked", ""),
    }
    assert [(c["id"], c["verdict"], c["rank"]) for c in body["claims"]] == [
        ("c1", "confirmed", "field")
    ]
    assert body["summary"]["scan"] == {"grounded": 2, "naked": 1, "unknown": 0}


async def test_process_report_keeps_doubt_from_the_earlier_step(client, world):
    headers, ids = world
    r = await client.get(f"/api/proof/process-runs/{ids['process']}", headers=headers["ola"])
    assert r.status_code == 200, r.text
    second = r.json()["steps"][1]["report"]
    assert {f["text"]: (f["state"], f["reason"]) for f in second["findings"]} == {
        "1240,50": ("grounded", ""),
        "88,40": ("naked", "inherited"),
    }
    assert r.json()["summary"]["scan"]["naked"] == 2


async def test_stranger_gets_404(client, world):
    headers, ids = world
    for path in (f"/api/proof/runs/{ids['run']}", f"/api/proof/process-runs/{ids['process']}"):
        assert (await client.get(path, headers=headers["jan"])).status_code == 404, path
        assert (await client.get(path)).status_code == 401, path


@pytest.mark.parametrize("who", ["ola", "kasia", "ewa"])
async def test_same_people_as_in_the_run_view(client, world, who):
    headers, ids = world
    for path in (f"/api/proof/runs/{ids['run']}", f"/api/proof/process-runs/{ids['process']}"):
        assert (await client.get(path, headers=headers[who])).status_code == 200, path


async def test_missing_run_is_404(client):
    assert (await client.get("/api/proof/runs/brak")).status_code == 404
    assert (await client.get("/api/proof/process-runs/brak")).status_code == 404


async def test_results_shortened_by_the_runtime_give_unknown(client, container):
    """Prawdziwe przycinanie z ``bounded_event``: ucięty napis i zdarzenie, z którego został sam rozmiar."""
    agent_id = (
        await client.post("/api/agents", json={"name": "Pomocnik", "role": "Pomoc"})
    ).json()["id"]
    long_text = json.dumps({"data": {"rows": ["x" * 100] * 900, "last": 7777}})
    lost = ("tool_result", {"tool_use_id": "u2", "text": "", "extra": ["x" * 7000] * 20})
    async with container.db.sessionmaker() as s:
        cut = await add_run(s, agent_id, call("u1", long_text), result_text="Kwota 7777 zł")
        gone = await add_run(
            s,
            agent_id,
            [("tool_use", {"id": "u2", "name": "n", "input": {}}), lost],
            result_text="Kwota 7777 zł",
        )
        await s.commit()
        ids = [cut.id, gone.id]
    for run_id in ids:
        body = (await client.get(f"/api/proof/runs/{run_id}")).json()
        assert body["sources"][0]["cut"] is True
        assert [(f["state"], f["reason"]) for f in body["findings"]] == [("unknown", "source_cut")]


async def test_resumed_session_uses_earlier_results_of_the_same_session(client, container):
    agent_id = (
        await client.post("/api/agents", json={"name": "Pomocnik", "role": "Pomoc"})
    ).json()["id"]
    async with container.db.sessionmaker() as s:
        await add_run(s, agent_id, call("u1", INVOICES), result_text="")
        await s.commit()
        later = await add_run(s, agent_id, result_text="Kwota 1240,50 zł", resumed=True)
        other = await add_run(
            s, agent_id, result_text="Kwota 1240,50 zł", resumed=True, session_id="inna"
        )
        await s.commit()
        ids = [later.id, other.id]
    found = [(await client.get(f"/api/proof/runs/{i}")).json()["findings"][0] for i in ids]
    assert [(f["state"], f["source"]) for f in found] == [("grounded", "earlier"), ("naked", "")]


async def test_report_writes_nothing(client, container, world):
    headers, ids = world

    async def events() -> int:
        async with container.db.sessionmaker() as s:
            return int(await s.scalar(select(func.count()).select_from(RunEvent)) or 0)

    before = await events()
    await client.get(f"/api/proof/process-runs/{ids['process']}", headers=headers["ola"])
    assert await events() == before
