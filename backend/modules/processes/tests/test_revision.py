# SPDX-License-Identifier: LicenseRef-ABPM
"""Zapis szkicu z nieaktualnej wersji jest odrzucany, bez ``base`` działa jak dawniej."""

from __future__ import annotations

import asyncio

from httpx import AsyncClient


async def make(client: AsyncClient) -> dict:
    r = await client.post("/api/processes", json={"name": "Reklamacje"})
    assert r.status_code == 201
    return r.json()


async def save(client: AsyncClient, p: dict, description: str, base: str | None):
    spec = {**p["spec"], "description": description}
    params = {"base": base} if base else {}
    return await client.put(f"/api/processes/{p['id']}", json=spec, params=params)


async def test_save_from_stale_version_is_refused(client: AsyncClient) -> None:
    p = await make(client)
    first = await save(client, p, "pierwsza", p["revision"])
    assert first.status_code == 200
    assert first.json()["revision"] != p["revision"]
    stale = await save(client, p, "druga", p["revision"])
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "processes.stale"
    kept = await client.get(f"/api/processes/{p['id']}")
    assert kept.json()["spec"]["description"] == "pierwsza"
    again = await save(client, p, "druga", first.json()["revision"])
    assert again.status_code == 200


async def test_same_content_and_old_clients_are_accepted(client: AsyncClient) -> None:
    p = await make(client)
    assert (await save(client, p, "pierwsza", p["revision"])).status_code == 200
    assert (await save(client, p, "pierwsza", p["revision"])).status_code == 200
    assert (await save(client, p, "trzecia", None)).status_code == 200


async def test_two_saves_at_once_from_one_version_lose_nothing(client: AsyncClient) -> None:
    p = await make(client)
    one, two = await asyncio.gather(
        save(client, p, "a", p["revision"]), save(client, p, "b", p["revision"])
    )
    assert sorted([one.status_code, two.status_code]) == [200, 409]
