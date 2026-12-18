# SPDX-License-Identifier: LicenseRef-ABPM
"""Pole poufne (etap 9, D4): szyfrowanie w bazie, odczyt jawny dla uprawnionych, bez indeksu, maska dla agenta,
włączenie i wyłączenie na istniejącym polu."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from modules.objects.spec import ObjectField

FIELDS = [
    {"label": "Nazwa", "type": "text", "required": True, "unique": True},
    {"label": "PESEL", "type": "text", "confidential": True, "filterable": True},
    {"label": "Uwagi", "type": "text"},
]


async def _raw(container, record_id: str) -> str:
    async with container.db.sessionmaker() as s:
        raw = (
            await s.execute(text("SELECT data FROM object_records WHERE id = :i"), {"i": record_id})
        ).scalar()
        # SQLite zwraca tekst JSON, PostgreSQL gotowy słownik
        return raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)


async def _object(client, fields) -> str:
    r = await client.post("/api/objects", json={"name": "Osoba", "fields": fields})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    # nowy obiekt może być już opublikowany (409 = nic do publikacji)
    assert (await client.post(f"/api/objects/{oid}/publish", json={})).status_code in (200, 409)
    return oid


def test_confidential_field_cannot_be_unique_and_is_not_filterable():
    with pytest.raises(ValidationError):
        ObjectField(label="X", confidential=True, unique=True)
    with pytest.raises(ValidationError):
        ObjectField(label="X", type="file", confidential=True)
    assert ObjectField(label="X", confidential=True, filterable=True).filterable is False


async def test_value_sealed_in_db_plain_for_reader_and_not_indexed(client, container):
    oid = await _object(client, FIELDS)
    r = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa": "Jan", "pesel": "90010112345"}}
    )
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert r.json()["data"]["pesel"] == "90010112345"
    raw = await _raw(container, rid)
    assert ("90010112345" not in raw and "sealed" in raw.lower()) or "$" in raw
    got = (await client.get(f"/api/objects/{oid}/records/{rid}")).json()
    assert got["data"]["pesel"] == "90010112345"
    listed = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert listed[0]["data"]["pesel"] == "90010112345"
    async with container.db.sessionmaker() as s:
        keys = [
            row[0]
            for row in await s.execute(
                text("SELECT field_key FROM object_record_index WHERE record_id = :i"), {"i": rid}
            )
        ]
    assert "pesel" not in keys and "nazwa" in keys
    # edycja innego pola nie gubi wartości poufnej
    r = await client.put(f"/api/objects/{oid}/records/{rid}", json={"data": {"uwagi": "ok"}})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["pesel"] == "90010112345"
    assert "90010112345" not in await _raw(container, rid)


async def test_turning_confidential_on_and_off_reseals_existing_values(client, container):
    plain = [{**f, "confidential": False, "filterable": False} for f in FIELDS]
    oid = await _object(client, plain)
    rid = (
        await client.post(
            f"/api/objects/{oid}/records", json={"data": {"nazwa": "Ala", "pesel": "123"}}
        )
    ).json()["id"]
    assert "123" in await _raw(container, rid)
    detail = (await client.get(f"/api/objects/{oid}")).json()
    on = [{**f, "confidential": f["key"] == "pesel"} for f in detail["fields"]]
    assert (
        await client.put(f"/api/objects/{oid}", json={"name": "Osoba", "fields": on})
    ).status_code == 200
    # klient testowy publikuje obiekt sam po zapisie (fixtures.auto_publish)
    assert '"123"' not in await _raw(container, rid)
    assert (await client.get(f"/api/objects/{oid}/records/{rid}")).json()["data"]["pesel"] == "123"
    off = [{**f, "confidential": False} for f in on]
    await client.put(f"/api/objects/{oid}", json={"name": "Osoba", "fields": off})
    assert '"123"' in await _raw(container, rid)


async def test_agent_sees_mask_instead_of_confidential_value(client, container):
    from modules import objects

    oid = await _object(client, FIELDS)
    await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa": "Jan", "pesel": "90010112345"}}
    )
    async with container.db.sessionmaker() as s:
        obj = await objects.get_live(s, oid)
        rows, _ = await objects.records.query_records(s, obj)
        assert rows[0].data["pesel"] == "90010112345"  # odczyt dla uprawnionego
        assert objects.records.masked(obj, rows[0].data)["pesel"] == "[POUFNE]"


async def test_sealed_value_is_bound_to_its_record_and_legacy_values_still_open(client, container):
    """Kontekst szyfrowania ma id rekordu: zaszyfrowanej wartości nie da się przenieść do innego rekordu w bazie.
    Wartość zapisana starszym kontekstem (bez id) nadal się otwiera."""
    from app.core import crypto
    from modules.objects.records import open_values

    oid = await _object(client, FIELDS)
    ids = []
    for name, pesel in (("Ala", "11111111111"), ("Ola", "22222222222")):
        r = await client.post(
            f"/api/objects/{oid}/records", json={"data": {"nazwa": name, "pesel": pesel}}
        )
        ids.append(r.json()["id"])
    sealed = json.loads(await _raw(container, ids[0]))["pesel"]
    assert open_values(oid, {"pesel": sealed}, ids[0]) == {"pesel": "11111111111"}
    with pytest.raises(ValueError):
        open_values(oid, {"pesel": sealed}, ids[1])
    legacy = crypto.seal("33333333333", f"object:{oid}:pesel")
    assert open_values(oid, {"pesel": legacy}, ids[1]) == {"pesel": "33333333333"}
