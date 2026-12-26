# SPDX-License-Identifier: LicenseRef-ABPM
"""Definicja zapisana w 0.4.9 (z polem usuniętej funkcji) wczytuje się dalej."""

from __future__ import annotations

from httpx import AsyncClient

from app.wiring import Container
from modules.processes import Process, Step


def test_saved_step_with_removed_field_still_loads():
    step = Step.model_validate(
        {"id": "a", "pool": "p", "kind": "task", "title": "Krok", "proof": False}
    )
    assert "proof" not in step.model_dump()


async def test_process_with_removed_field_can_still_be_saved(
    client: AsyncClient, container: Container
) -> None:
    created = (await client.post("/api/processes", json={"name": "Reklamacje"})).json()
    spec = {
        **created["spec"],
        "pools": [{"id": "system", "name": "", "system": True}],
        "steps": [{"id": "a", "pool": "system", "kind": "manual", "title": "Krok"}],
    }
    assert (await client.put(f"/api/processes/{created['id']}", json=spec)).status_code == 200
    async with container.db.sessionmaker() as s:
        row = await s.get(Process, created["id"])
        row.spec = {**row.spec, "steps": [{**row.spec["steps"][0], "proof": False}]}
        await s.commit()

    p = (await client.get(f"/api/processes/{row.id}")).json()
    saved = await client.put(
        f"/api/processes/{row.id}",
        json={**p["spec"], "description": "po zmianie"},
        params={"base": p["revision"]},
    )
    assert saved.status_code == 200, saved.text
