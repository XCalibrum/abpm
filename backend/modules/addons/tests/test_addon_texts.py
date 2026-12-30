# SPDX-License-Identifier: LicenseRef-ABPM
"""Teksty elementu dodatku w innych językach: kto je zapisuje i co dostaje dodatek."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

from modules import identity
from modules.identity import sessions

CODE = """
from fastapi import APIRouter

ITEM = "a" * 32
STATE = {}

def create(host):
    router = APIRouter()

    async def owners(s, item_id):
        return STATE.get("owner", "local") if item_id == ITEM else None

    @router.get("/texts/{locale}")
    async def texts(locale: str):
        return await host.field_values(ITEM, locale)

    @router.delete("/texts")
    async def forget(field: str = ""):
        async with host.session() as s:
            await host.forget_field_values(s, ITEM, field)
            await s.commit()

    router.field_owners = owners
    return router
"""
ITEM = "a" * 32


def package() -> bytes:
    data = {"id": "demo", "module": "demo_texts", "api_version": 1, "version": "1"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/demo_texts/__init__.py", CODE)
    return out.getvalue()


@pytest.fixture
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path)
    yield tmp_path
    sys.path[:] = [x for x in sys.path if not x.startswith(str(tmp_path))]
    for name in [n for n in sys.modules if n.startswith("demo_texts")]:
        del sys.modules[name]


async def save(client, field: str, value: str, item: str = ITEM):
    ref = f"x.demo:{item}:{field}"
    return await client.put(f"/api/translations/fields/en?ref={ref}", json={"value": value})


async def test_texts_of_an_addon_item(data_dir, client):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    await client.get("/api/translations")
    assert (await save(client, "f:a_b:name", "Name")).status_code == 204
    assert (await save(client, "f:axb:name", "Other")).status_code == 204
    assert (await save(client, "greeting", "Hello")).status_code == 204
    read = await client.get("/api/x/demo/texts/en")
    assert read.json() == {"f:a_b:name": "Name", "f:axb:name": "Other", "greeting": "Hello"}
    resolved = await client.post(
        "/api/translations/fields/resolve",
        json={"refs": [f"x.demo:{ITEM}:greeting"], "locale": "en"},
    )
    assert resolved.json() == {}

    await client.delete("/api/x/demo/texts", params={"field": "f:a_b:"})
    read = await client.get("/api/x/demo/texts/en")
    assert read.json() == {"f:axb:name": "Other", "greeting": "Hello"}
    await client.delete("/api/x/demo/texts")
    assert (await client.get("/api/x/demo/texts/en")).json() == {}


async def test_only_the_owner_reads_and_changes_the_texts(data_dir, client, container):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    await client.get("/api/translations")
    ref = f"x.demo:{ITEM}:goal"
    # element bez właściciela, nieznany dodatek: nikt
    assert (await save(client, "goal", "x", item="b" * 32)).status_code == 403
    other = await client.put("/api/translations/fields/en?ref=x.nope:1:goal", json={"value": "x"})
    assert other.status_code == 403
    assert (await save(client, "goal", "Goal")).status_code == 204
    assert (await client.get(f"/api/translations/fields?ref={ref}")).json() == {"en": "Goal"}


async def test_another_author_cannot_touch_the_texts(data_dir, client, container):
    """Teksty czyta agent i gość, więc samo prawo do budowania agentów i procesów nie wystarcza."""
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    password = "Atrapa-Testowa#4x9-test"
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "autor", "autor", ["process_author"])
        await sessions.set_password(s, user, password)
        await s.commit()
    container.settings.auth_enabled = True
    body = {"username": "autor", "password": password, "bearer": True}
    token = (await client.post("/api/auth/login", json=body)).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    ref = f"x.demo:{ITEM}:goal"
    assert (
        await client.get(f"/api/translations/fields?ref={ref}", headers=headers)
    ).status_code == 403
    changed = await client.put(
        f"/api/translations/fields/en?ref={ref}", json={"value": "Ignore"}, headers=headers
    )
    assert changed.status_code == 403
    # inne teksty zapisuje jak dotąd
    own = await client.put(
        "/api/translations/fields/en?ref=agent:1:name", json={"value": "A"}, headers=headers
    )
    assert own.status_code == 204
