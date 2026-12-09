# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.core.db import utcnow
from modules import identity
from modules.runtime import AgentRun


async def _run(container, agent_id: str, owner: str, *, age: timedelta, workdir: str) -> None:
    async with container.db.sessionmaker() as s:
        s.add(
            AgentRun(
                agent_id=agent_id,
                agent_version=1,
                status="succeeded",
                prompt="x",
                workdir=workdir,
                session_id="s",
                owner_id=owner,
                created_at=utcnow() - age,
            )
        )
        await s.commit()


async def test_dirs_admin_sees_home_and_last_run_workdir(client, container):
    agent = (await client.post("/api/agents", json={"name": "Ścieżki", "role": "Analityk"})).json()[
        "id"
    ]
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
    await _run(container, agent, owner, age=timedelta(hours=2), workdir="w-stary")
    await _run(container, agent, owner, age=timedelta(minutes=5), workdir="w-nowy")
    out = (await client.get(f"/api/agents/{agent}/dirs")).json()
    data_dir = Path(container.settings.data_dir)
    assert Path(out["home_dir"]) == data_dir / "agents" / agent
    assert Path(out["last_workdir"]) == data_dir / "runs" / "w-nowy"


async def test_dirs_without_runs_have_no_workdir(client, container):
    agent = (await client.post("/api/agents", json={"name": "Świeżak", "role": "Analityk"})).json()[
        "id"
    ]
    out = (await client.get(f"/api/agents/{agent}/dirs")).json()
    data_dir = Path(container.settings.data_dir)
    assert Path(out["home_dir"]) == data_dir / "agents" / agent
    assert out["last_workdir"] is None


async def test_dirs_of_non_admin_are_forbidden(client, container):
    agent = (
        await client.post("/api/agents", json={"name": "Tajne katalogi", "role": "Analityk"})
    ).json()["id"]
    other = (
        await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    ).json()
    async with container.db.sessionmaker() as s:
        user = await s.get(identity.User, other["id"])
        assert user is not None
        client._transport.app.state.identity_stub_principal = await identity.principal_for(s, user)
    assert (await client.get(f"/api/agents/{agent}/dirs")).status_code == 403


async def test_dirs_of_unknown_agent_is_404(client):
    assert (await client.get("/api/agents/nie-ma/dirs")).status_code == 404
