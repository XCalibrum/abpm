# SPDX-License-Identifier: LicenseRef-ABPM
"""Pole „Plik”: rekord przechowuje opis pliku z magazynu (nazwa, typ zawartości, rozmiar)."""

from __future__ import annotations

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


async def _setup(client) -> tuple[str, dict]:
    r = await client.post(
        "/api/objects",
        json={
            "name": "Zamówienie",
            "fields": [
                {"label": "Produkt", "type": "text", "required": True},
                {"label": "Identyfikator", "type": "text", "unique": True},
                {"label": "Obrazek", "type": "file"},
            ],
        },
    )
    assert r.status_code == 201, r.text
    up = await client.post("/api/files", files={"file": ("kot.png", PNG, "image/png")})
    return r.json()["id"], up.json()


async def test_record_keeps_full_file_description_from_any_reference(client):
    oid, ref = await _setup(client)
    for value in ({"$file": ref}, {"id": ref["id"]}, ref["id"]):
        r = await client.post(
            f"/api/objects/{oid}/records", json={"data": {"produkt": "Kubek", "obrazek": value}}
        )
        assert r.status_code == 201, r.text
        assert r.json()["data"]["obrazek"] == ref


async def test_bad_or_missing_file_is_rejected_and_edit_keeps_file(client):
    oid, ref = await _setup(client)
    bad = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"produkt": "A", "obrazek": "kot.png"}}
    )
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["code"] == "objects.bad_file"
    gone = await client.post(
        f"/api/objects/{oid}/records",
        json={"data": {"produkt": "A", "obrazek": {"id": "00000000-0000-0000-0000-000000000000"}}},
    )
    assert gone.status_code == 422
    rec = (
        await client.post(
            f"/api/objects/{oid}/records", json={"data": {"produkt": "A", "obrazek": ref}}
        )
    ).json()
    edited = await client.put(
        f"/api/objects/{oid}/records/{rec['id']}", json={"data": {"produkt": "B"}}
    )
    assert edited.status_code == 200 and edited.json()["data"]["obrazek"] == ref
    cleared = await client.put(
        f"/api/objects/{oid}/records/{rec['id']}", json={"data": {"obrazek": None}}
    )
    assert "obrazek" not in cleared.json()["data"]


async def test_file_field_cannot_be_unique(client):
    r = await client.post(
        "/api/objects",
        json={"name": "X", "fields": [{"label": "Plik", "type": "file", "unique": True}]},
    )
    assert r.status_code == 422
