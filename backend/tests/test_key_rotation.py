# SPDX-License-Identifier: LicenseRef-ABPM
"""Rotacja klucza: po przeszyfrowaniu sekrety czyta sam nowy klucz, stary można wycofać."""

from __future__ import annotations

from pathlib import Path

from app import key_rotation
from app.core import crypto
from app.core.config import Settings

OLD = "stary-klucz-" + "a" * 40
NEW = "nowy-klucz-" + "b" * 40


async def test_rotation_moves_secrets_to_the_new_key(client, container):
    crypto.configure(OLD)
    cred = (
        await client.post(
            "/api/credentials",
            json={"name": "Do rotacji", "kind": "bearer", "secret": {"token": "t-rot"}},
        )
    ).json()["id"]
    crypto.configure(NEW, [OLD])
    first = await key_rotation.rotate_all(container.db.sessionmaker)
    assert first["credentials"] == 1
    assert (await key_rotation.rotate_all(container.db.sessionmaker))["credentials"] == 0
    crypto.configure(NEW)
    assert (await container.credentials.resolve(cred)).secret["token"] == "t-rot"


def test_key_file_can_live_outside_data_dir(tmp_path: Path):
    key_file = tmp_path / "klucze" / "abpm.key"
    settings = Settings(data_dir=str(tmp_path / "dane"), secret_key_file=str(key_file))
    key = settings.resolved_secret_key()
    assert key_file.read_text(encoding="utf-8") == key
    assert not (tmp_path / "dane" / "secret.key").exists()


async def test_rotation_reseals_confidential_object_fields(client, container):
    import json as _json

    from sqlalchemy import text

    crypto.configure(OLD)
    fields = [
        {"label": "Nazwa", "type": "text"},
        {"label": "PESEL", "type": "text", "confidential": True},
    ]
    oid = (await client.post("/api/objects", json={"name": "Osoba", "fields": fields})).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    rid = (
        await client.post(
            f"/api/objects/{oid}/records", json={"data": {"nazwa": "A", "pesel": "123"}}
        )
    ).json()["id"]
    crypto.configure(NEW, [OLD])
    assert (await key_rotation.rotate_all(container.db.sessionmaker))["object_records"] == 1
    crypto.configure(NEW)
    async with container.db.sessionmaker() as s:
        raw = (
            await s.execute(text("SELECT data FROM object_records WHERE id = :i"), {"i": rid})
        ).scalar()
    sealed = (_json.loads(raw) if isinstance(raw, str) else raw)["pesel"]
    assert not crypto.needs_rotation(sealed)
    assert (await client.get(f"/api/objects/{oid}/records/{rid}")).json()["data"]["pesel"] == "123"
