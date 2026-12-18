# SPDX-License-Identifier: LicenseRef-ABPM
"""Cudze przebiegi (procesów i agentów) nie są dostępne po samym identyfikatorze (OWASP API1)."""

from __future__ import annotations

import pytest

from modules import identity
from modules.engine.models import ProcessRun
from modules.identity import sessions
from modules.processes import Process
from modules.runtime import AgentRun

PASSWORD = "Atrapa-Testowa#7x9-test"


@pytest.fixture
async def world(client, container):
    """Ola uruchomiła proces Kasi, Jan to obcy wykonawca, Ewa audytorka. Zwraca nagłówki i identyfikatory."""
    agent = await client.post("/api/agents", json={"name": "Pomocnik", "role": "Pomoc"})
    assert agent.status_code == 201, agent.text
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
            status="running",
        )
        s.add(prun)
        await s.flush()
        arun = AgentRun(
            agent_id=agent.json()["id"],
            agent_version=1,
            prompt="tajne dane Oli",
            workdir="w1",
            session_id="s1",
            status="succeeded",
            kind="process",
            context_ref=prun.id,
            owner_id=users["ola"],
        )
        s.add(arun)
        await s.commit()
        ids = {"process_run": prun.id, "agent_run": arun.id}
    container.settings.auth_enabled = True
    headers = {}
    for name in users:
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        headers[name] = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    return headers, ids


async def test_stranger_gets_404_for_someone_elses_runs(client, world):
    headers, ids = world
    jan = headers["jan"]
    agent_run, process_run = ids["agent_run"], ids["process_run"]
    for path in (
        f"/api/runs/{agent_run}",
        f"/api/runs/{agent_run}/events",
        f"/api/runs/{agent_run}/artifacts",
        f"/api/process-runs/{process_run}",
        f"/api/process-runs/{process_run}/timeline",
    ):
        assert (await client.get(path, headers=jan)).status_code == 404, path
    for path in (
        f"/api/runs/{agent_run}/cancel",
        f"/api/process-runs/{process_run}/cancel",
        f"/api/process-runs/{process_run}/retry",
    ):
        assert (await client.post(path, headers=jan)).status_code == 404, path
    gone = await client.post("/api/process-runs/delete", headers=jan, json={"ids": [process_run]})
    assert gone.status_code == 404
    assert (await client.get("/api/runs", headers=jan)).json()["items"] == []
    assert (await client.get("/api/process-runs", headers=jan)).json()["items"] == []


@pytest.mark.parametrize("who", ["ola", "kasia", "ewa"])
async def test_owner_process_owner_and_auditor_see_the_runs(client, world, who):
    headers, ids = world
    h = headers[who]
    assert (await client.get(f"/api/runs/{ids['agent_run']}", headers=h)).status_code == 200
    assert (
        await client.get(f"/api/process-runs/{ids['process_run']}", headers=h)
    ).status_code == 200
    listed = (await client.get("/api/process-runs", headers=h)).json()["items"]
    assert [r["id"] for r in listed] == [ids["process_run"]]
    agent_runs = (
        await client.get("/api/runs", headers=h, params={"include_children": True})
    ).json()["items"]
    assert [r["id"] for r in agent_runs] == [ids["agent_run"]]


async def test_auditor_only_reads(client, world):
    headers, ids = world
    refused = await client.post(
        f"/api/process-runs/{ids['process_run']}/cancel", headers=headers["ewa"]
    )
    assert refused.status_code in (403, 404)
