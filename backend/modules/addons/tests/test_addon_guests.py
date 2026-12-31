# SPDX-License-Identifier: LicenseRef-ABPM
"""Goście z kodem przy elemencie dodatku: wspólny ekran właściciela i ``Host.guest_*`` na stronie publicznej."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

CODE = """
from fastapi import APIRouter, Request

ITEM = "a" * 32
STATE = {}

def create(host):
    router = APIRouter()
    public = APIRouter()

    async def subjects(s, item_id):
        if item_id != ITEM:
            return None
        return {"owner_id": STATE.get("owner", "local"), "name": "Rozmowa", "path": "/public/x/demo/t", "external": False}

    @public.post("/{token}/login")
    async def login(token: str, body: dict, request: Request):
        return {"token": await host.guest_login(body.get("item", ITEM), body["email"], body["code"], "1.2.3.4")}

    @public.get("/{token}")
    async def who(token: str, request: Request):
        item = request.query_params.get("item", ITEM)
        return {"guest": await host.guest_visitor(item, request.headers.get("x-xbpm-guest", "")),
                "can_send": await host.guest_can_request(item)}

    @public.post("/{token}/forget")
    async def forget(token: str):
        async with host.session() as s:
            await host.guest_forget(s, ITEM)
            await s.commit()
        sealed = host.seal("adres", ITEM)
        return {"back": host.unseal(sealed, ITEM), "other": host.unseal(sealed, "inny"), "sealed": sealed}

    router.public_api = public
    router.guest_subjects = subjects
    return router
"""
ITEM, TOKEN = "a" * 32, "t" * 24


def package() -> bytes:
    data = {"id": "demo", "module": "demo_guests", "api_version": 1, "version": "1", "public": True}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/demo_guests/__init__.py", CODE)
    return out.getvalue()


@pytest.fixture
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path)
    yield tmp_path
    sys.path[:] = [x for x in sys.path if not x.startswith(str(tmp_path))]
    for name in [n for n in sys.modules if n.startswith("demo_guests")]:
        del sys.modules[name]


async def test_guests_of_an_addon_item(data_dir, client):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    # bez własnego adresu w „Używane przez” jest link do widoku dodatku
    listed = await client.post(
        "/api/guest-catalog/people", json={"email": "ewa@example.test", "name": "Ewa"}
    )
    person = listed.json()["id"]
    await client.put(
        f"/api/guests/x.demo/{ITEM}/access", json={"people": [person], "groups": [], "prefill": {}}
    )
    used = (await client.get(f"/api/guest-catalog/people/{person}")).json()["used_by"]
    assert [u["to"] for u in used] == ["/addons/demo"]
    await client.put(
        f"/api/guests/x.demo/{ITEM}/access", json={"people": [], "groups": [], "prefill": {}}
    )
    base, page = f"/api/guests/x.demo/{ITEM}", f"/api/public-x/demo/{TOKEN}"
    guest = await client.post(
        "/api/guest-catalog/people", json={"email": "anna@firma.test", "name": "Anna"}
    )
    assert guest.status_code == 201, guest.text
    picked = await client.put(f"{base}/access", json={"people": [guest.json()["id"]]})
    assert picked.status_code == 200, picked.text
    assert (await client.post(f"{base}/sync")).json()["added"] == 1
    [row] = (await client.get(base)).json()["items"]
    code, guest_id = row["code"], row["id"]
    # nieistniejący element i zły rodzaj
    assert (await client.get(f"/api/guests/x.demo/{'b' * 32}")).status_code == 404
    assert (await client.get(f"/api/guests/x.nie-ma/{ITEM}")).status_code == 404
    assert (await client.get(f"/api/guests/inny/{ITEM}")).status_code == 422

    bad = await client.post(f"{page}/login", json={"email": "anna@firma.test", "code": "zzzzzzzz"})
    assert bad.status_code == 401
    logged = await client.post(f"{page}/login", json={"email": "anna@firma.test", "code": code})
    assert logged.status_code == 200, logged.text
    session = {"X-XBPM-Guest": logged.json()["token"]}
    seen = (await client.get(page, headers=session)).json()
    assert seen["guest"]["email"] == "anna@firma.test" and seen["guest"]["id"] == guest_id
    assert seen["can_send"] is False  # bez poczty nie ma „Wyślij mi kod”
    # sesja nie działa dla innego elementu ani bez tokenu
    assert (await client.get(f"{page}?item={'b' * 32}", headers=session)).json()["guest"] is None
    assert (await client.get(page)).json()["guest"] is None

    assert (await client.patch(f"{base}/{guest_id}", json={"active": False})).status_code == 200
    assert (await client.get(page, headers=session)).json()["guest"] is None

    forgotten = (await client.post(f"{page}/forget")).json()
    assert forgotten["back"] == "adres" and forgotten["other"] == ""
    assert "adres" not in forgotten["sealed"]
    assert (await client.get(base)).json()["total"] == 0


async def test_only_the_owner_manages_the_guests(data_dir, client, container, monkeypatch):
    assert (await client.post("/api/addons/upload", content=package())).status_code == 200
    base = f"/api/guests/x.demo/{ITEM}"
    assert (await client.get(base)).status_code == 200
    monkeypatch.setattr(container.settings, "auth_enabled", True)
    assert (await client.get(base)).status_code == 401
