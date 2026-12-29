# SPDX-License-Identifier: LicenseRef-ABPM
"""``Host`` dla publicznej strony dodatku: start z danymi gościa i klucz API z sejfu."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.errors import DomainError
from modules.addons.host import Host
from modules.engine import ProcessRun, provenance
from modules.engine.tests.test_engine import _agent, _end, _process, _task, agent_reply  # noqa: F401


def _spec(agent_id: str) -> dict:
    return {
        "name": "Zgłoszenie gościa",
        "pools": [{"id": "a", "agent_id": agent_id}],
        "steps": [_task("s"), _end()],
        "edges": [{"id": "e1", "source": "s", "target": "end"}],
        "start": "s",
        "inputs": {
            "sections": [
                {
                    "fields": [
                        {"label": "Temat"},
                        {"label": "Plik", "type": "file", "required": False},
                    ]
                }
            ]
        },
    }


async def test_guest_start_is_foreign_and_takes_only_simple_values(
    client,
    container,
    agent_reply,  # noqa: F811
    tmp_path: Path,
):
    agent_reply(lambda prompt: "gotowe")
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _spec(agent))
    owner = (await client.get("/api/me")).json()["id"]
    host = Host("demo", tmp_path, lambda: container)
    async with container.db.sessionmaker() as s:
        with pytest.raises(DomainError):
            await host.start_guest_process(s, owner_id=owner, process_id=pid, values={"plik": "x"})
        with pytest.raises(DomainError):
            await host.start_guest_process(s, owner_id=owner, process_id=pid, values={"inne": "x"})
        run_id = await host.start_guest_process(
            s,
            owner_id=owner,
            process_id=pid,
            values={"temat": "Wizyta"},
            transcript="Gość: dzień dobry",
            label="Rozmowa",
        )
    await container.engine.wait(run_id)
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        assert provenance.of_input(run.state).foreign
        assert "spoza firmy" in run.input and "dzień dobry" in run.input


async def test_guest_start_needs_an_active_owner(client, container, tmp_path: Path):
    host = Host("demo", tmp_path, lambda: container)
    async with container.db.sessionmaker() as s:
        with pytest.raises(DomainError):
            await host.start_guest_process(s, owner_id="brak", process_id="brak", values={})


async def test_api_key_only_from_key_credentials(client, container, tmp_path: Path):
    host = Host("demo", tmp_path, lambda: container)
    key = await client.post(
        "/api/credentials",
        json={"name": "Klucz", "kind": "api_key", "secret": {"value": "sk-zmyslony"}},
    )
    login = await client.post(
        "/api/credentials",
        json={"name": "Login", "kind": "basic", "secret": {"username": "a", "password": "b"}},
    )
    assert await host.api_key(key.json()["id"]) == "sk-zmyslony"
    with pytest.raises(DomainError):
        await host.api_key(login.json()["id"])
