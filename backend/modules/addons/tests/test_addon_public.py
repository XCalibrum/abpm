# SPDX-License-Identifier: LicenseRef-ABPM
"""Publiczna strona dodatku: tylko ``router.public_api``, jeden 404 na każdą odmowę, most za osobną zgodą."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

from app.core.access_log import redact_path

CODE = """
from fastapi import APIRouter, Depends, Request

TOKEN = "t" * 24
OUT = "e" * 24

def create(host):
    router = APIRouter()
    public = APIRouter()

    @router.get("/secret")
    async def secret(p=Depends(host.current_user)):
        return {"ok": True}

    @public.get("/{token}")
    async def info(token: str, request: Request):
        if token not in (TOKEN, OUT):
            raise host.error("Nie ma takiej strony.", 404)
        return {"bridge": request.state.via_bridge}

    @public.post("/{token}/say")
    async def say(token: str, body: dict):
        return body

    async def external(token):
        return token == OUT

    router.public_api = public
    router.public_external = external
    return router
"""
TOKEN, OUT = "t" * 24, "e" * 24


def package(**manifest: object) -> bytes:
    data = {"id": "demo", "module": "demo_public", "api_version": 1, "version": "1", **manifest}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr("python/demo_public/__init__.py", CODE)
        z.writestr("web/index.js", "export const Page = () => null;")
        z.writestr("web/public.js", "export const mount = () => {};")
    return out.getvalue()


@pytest.fixture
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path)
    yield tmp_path
    sys.path[:] = [x for x in sys.path if not x.startswith(str(tmp_path))]
    for name in [n for n in sys.modules if n.startswith("demo_public")]:
        del sys.modules[name]


async def _install(client, **manifest):
    done = await client.post("/api/addons/upload", content=package(**manifest))
    assert done.status_code == 200, done.text


async def test_public_page_opens_only_public_routes(data_dir, client):
    await _install(client, public=True)
    assert (await client.get(f"/api/public-x/demo/{TOKEN}")).json() == {"bridge": False}
    said = await client.post(f"/api/public-x/demo/{TOKEN}/say", json={"a": 1})
    assert said.json() == {"a": 1}
    script = await client.get("/api/public-x/demo/public.js")
    assert script.status_code == 200 and "mount" in script.text
    for path in ("secret", "index.js", "short", f"{'x' * 24}", ""):
        assert (await client.get(f"/api/public-x/demo/{path}")).status_code == 404, path
    assert (await client.get(f"/api/public-x/inny/{TOKEN}")).status_code == 404


async def test_public_page_needs_manifest_and_enabled_addon(data_dir, client):
    await _install(client)
    assert (await client.get(f"/api/public-x/demo/{TOKEN}")).status_code == 404
    assert (await client.get("/api/public-x/demo/public.js")).status_code == 404
    await _install(client, public=True, version="2")
    assert (await client.get(f"/api/public-x/demo/{TOKEN}")).status_code == 200
    assert (await client.post("/api/addons/demo/disable")).status_code == 200
    assert (await client.get(f"/api/public-x/demo/{TOKEN}")).status_code == 404
    assert (await client.get("/api/public-x/demo/public.js")).status_code == 404


async def test_bridge_needs_consent_of_the_addon(data_dir, client):
    await _install(client, public=True)
    assert (await client.get(f"/api/bridge/public-x/demo/{TOKEN}")).status_code == 404
    assert (await client.get(f"/api/bridge/public-x/demo/{OUT}")).json() == {"bridge": True}


def test_public_tokens_are_not_logged():
    assert redact_path(f"/api/public-x/demo/{TOKEN}/say") == "/api/public-x/demo/***/say"
    assert redact_path(f"/api/bridge/public-x/demo/{TOKEN}") == "/api/bridge/public-x/demo/***"
    assert redact_path(f"/public/x/demo/{TOKEN}") == "/public/x/demo/***"
    assert redact_path("/api/public-x/demo/public.js") == "/api/public-x/demo/public.js"
