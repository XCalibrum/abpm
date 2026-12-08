# SPDX-License-Identifier: LicenseRef-ABPM
"""Szkic i publikacja stron: oglądający widzą wersję opublikowaną, edytor pracuje na szkicu."""

from __future__ import annotations

DRAFT = {"x-test-draft": "1"}  # bez automatycznej publikacji z tests/fixtures.py
SPEC = {
    "name": "Pulpit",
    "components": [{"id": "opis", "type": "markdown", "text": "Wersja pierwsza"}],
}


async def test_page_is_a_draft_until_published_and_viewers_see_published_only(client):
    page = (await client.post("/api/pages", json=SPEC, headers=DRAFT)).json()
    assert page["published_version"] is None and page["has_unpublished_changes"]
    assert (await client.get(f"/api/pages/{page['id']}")).json()["components"] == []

    r = await client.post(f"/api/pages/{page['id']}/publish", json={"note": "start"})
    assert r.status_code == 200 and r.json()["published_version"] == 1

    changed = {**SPEC, "components": [{"id": "opis", "type": "markdown", "text": "Wersja druga"}]}
    await client.put(f"/api/pages/{page['id']}", json=changed, headers=DRAFT)
    view = (await client.get(f"/api/pages/{page['id']}")).json()
    assert view["components"][0]["text"] == "Wersja pierwsza"
    editor = (await client.get(f"/api/pages/{page['id']}?draft=true")).json()
    assert editor["components"][0]["text"] == "Wersja druga" and editor["has_unpublished_changes"]


async def test_unpublished_page_is_hidden_from_non_editors_and_listing_counts_published(client):
    page = (await client.post("/api/pages", json=SPEC, headers=DRAFT)).json()
    summary = (await client.get("/api/pages")).json()["items"][0]
    assert summary["component_count"] == 0 and summary["published_version"] is None
    await client.post(f"/api/pages/{page['id']}/publish", json={})
    assert (await client.get("/api/pages")).json()["items"][0]["component_count"] == 1


async def test_restore_and_discard_work_on_the_draft_only(client):
    page = (await client.post("/api/pages", json=SPEC, headers=DRAFT)).json()
    await client.post(f"/api/pages/{page['id']}/publish", json={"note": "v1"})
    v2 = {**SPEC, "components": [{"id": "opis", "type": "markdown", "text": "Druga"}]}
    await client.put(f"/api/pages/{page['id']}", json=v2, headers=DRAFT)
    assert (await client.post(f"/api/pages/{page['id']}/publish", json={})).status_code == 200
    r = await client.post(f"/api/pages/{page['id']}/versions/1/restore")
    assert r.json()["components"][0]["text"] == "Wersja pierwsza"
    assert r.json()["published_version"] == 2 and r.json()["has_unpublished_changes"]
    r = await client.post(f"/api/pages/{page['id']}/discard-draft")
    assert r.json()["components"][0]["text"] == "Druga" and not r.json()["has_unpublished_changes"]
    assert (await client.post(f"/api/pages/{page['id']}/publish", json={})).status_code == 409
