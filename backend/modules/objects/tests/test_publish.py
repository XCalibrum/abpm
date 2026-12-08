# SPDX-License-Identifier: LicenseRef-ABPM
"""Szkic i publikacja obiektów: rekordy działają na wersji opublikowanej, szkic jej nie rusza."""

from __future__ import annotations

DRAFT = {"x-test-draft": "1"}  # bez automatycznej publikacji z tests/fixtures.py
SPEC = {"name": "Klient", "fields": [{"label": "Nazwa"}, {"label": "Obrót", "type": "number"}]}


async def _draft(client) -> dict:
    r = await client.post("/api/objects", json=SPEC, headers=DRAFT)
    assert r.status_code == 201, r.text
    return r.json()


async def test_unpublished_object_rejects_records_until_published(client):
    obj = await _draft(client)
    assert obj["published_version"] is None and obj["has_unpublished_changes"]
    rec = await client.post(f"/api/objects/{obj['id']}/records", json={"data": {"nazwa": "A"}})
    assert rec.status_code == 409 and rec.json()["error"]["code"] == "objects.not_published"
    pub = await client.post(f"/api/objects/{obj['id']}/publish", json={"note": "start"})
    assert pub.status_code == 200 and pub.json()["published_version"] == 1
    ok = await client.post(f"/api/objects/{obj['id']}/records", json={"data": {"nazwa": "A"}})
    assert ok.status_code == 201, ok.text


async def test_draft_edit_does_not_change_live_fields_until_published(client):
    obj = await _draft(client)
    await client.post(f"/api/objects/{obj['id']}/publish", json={})
    spec = {**SPEC, "fields": [*obj["fields"], {"label": "Miasto"}]}
    r = await client.put(f"/api/objects/{obj['id']}", json=spec, headers=DRAFT)
    assert r.json()["has_unpublished_changes"] and len(r.json()["fields"]) == 3
    live = (await client.get(f"/api/objects/{obj['id']}?live=true")).json()
    assert [f["key"] for f in live["fields"]] == ["nazwa", "obrot"]  # rekordy jeszcze bez „miasta”
    bad = await client.post(
        f"/api/objects/{obj['id']}/records", json={"data": {"nazwa": "A", "miasto": "Łódź"}}
    )
    assert bad.status_code == 422
    assert (await client.post(f"/api/objects/{obj['id']}/publish", json={})).json()[
        "published_version"
    ] == 2
    ok = await client.post(
        f"/api/objects/{obj['id']}/records", json={"data": {"nazwa": "A", "miasto": "Łódź"}}
    )
    assert ok.status_code == 201, ok.text


async def test_publish_without_changes_conflicts_and_discard_restores_published(client):
    obj = await _draft(client)
    await client.post(f"/api/objects/{obj['id']}/publish", json={})
    assert (await client.post(f"/api/objects/{obj['id']}/publish", json={})).status_code == 409
    spec = {**SPEC, "fields": [*obj["fields"], {"label": "Miasto"}]}
    await client.put(f"/api/objects/{obj['id']}", json=spec, headers=DRAFT)
    r = await client.post(f"/api/objects/{obj['id']}/discard-draft")
    assert len(r.json()["fields"]) == 2 and not r.json()["has_unpublished_changes"]


async def test_restore_copies_old_version_into_draft_without_publishing(client):
    obj = await _draft(client)
    await client.post(f"/api/objects/{obj['id']}/publish", json={"note": "v1"})
    spec = {**SPEC, "fields": [*obj["fields"], {"label": "Miasto"}]}
    await client.put(f"/api/objects/{obj['id']}", json=spec, headers=DRAFT)
    await client.post(f"/api/objects/{obj['id']}/publish", json={"note": "v2"})
    r = await client.post(f"/api/objects/{obj['id']}/versions/1/restore")
    assert len(r.json()["fields"]) == 2
    assert r.json()["published_version"] == 2 and r.json()["has_unpublished_changes"]
    versions = (await client.get(f"/api/objects/{obj['id']}/versions")).json()
    assert versions["published_version"] == 2
    assert [(v["version"], v["note"]) for v in versions["items"]] == [(2, "v2"), (1, "v1")]
