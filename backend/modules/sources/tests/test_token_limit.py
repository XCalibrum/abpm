# SPDX-License-Identifier: LicenseRef-ABPM
"""Limit tokenów przy kategoriach: treść jest w indeksie, a pozycja mówi, czemu nie ma kategorii."""

from __future__ import annotations

from modules.runtime import LimitExceeded
from modules.sources.tests.test_own_categories import DOC, Model, own


async def test_content_is_indexed_and_categories_come_back_later(client, container):
    async def refused(prompt: str, system: str) -> str:
        raise LimitExceeded("Agenci systemowi wykorzystali limit tokenów.")

    container.sources.complete = refused
    created = await client.post(
        "/api/knowledge",
        json={
            "kind": "text",
            "title": "W",
            "value": DOC,
            "config": {"categories": own("Finanse", "Reklamacje")},
        },
    )
    assert created.status_code == 201, created.text
    kid = created.json()["id"]
    checked = await client.post(f"/api/knowledge/{kid}/check")
    [item] = checked.json()["items"]
    assert item["status"] == "ok" and "limit tokenów" in item["error"]
    assert await container.sources.reclassify() == 0

    container.sources.complete = Model()
    assert await container.sources.reclassify() == 1
