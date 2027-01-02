# SPDX-License-Identifier: LicenseRef-ABPM
"""Trasy dodatku w API aplikacji (``/api/ext/v1/addons/pilot``): zakres, włączenie, uprawnienie, reguły kanału."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from modules import identity
from modules.audit.models import AuditLog
from modules.engine import ProcessRun
from modules.external_api.tests.helpers import agent, bearer, enable, login, process
from modules.identity import sessions
from modules.runtime import ClaudeCliRuntime

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
PILOT = "processes.read runs.start runs.read pilots.use"
BASE = "/api/ext/v1/addons/pilot"

CODE = """
from fastapi import APIRouter, Depends

def create(host):
    router, client = APIRouter(), APIRouter()

    @router.get("/pilots")
    async def author_only(actor=Depends(host.current_user)):
        return {"authoring": True}

    @router.post("/pilots")
    async def author(actor=Depends(host.current_user)):
        return {"authoring": True}

    @client.get("/pilots")
    async def listing(actor=Depends(host.client_actor)):
        return {"user": actor.username}

    @client.get("/process/{pid}")
    async def one(pid: str, actor=Depends(host.client_actor), s=Depends(host.db_session)):
        return await host.process(s, actor, pid)

    @client.post("/start/{pid}")
    async def start(pid: str, actor=Depends(host.client_actor), s=Depends(host.db_session)):
        return {"run_id": await host.start_process(s, actor, pid, values={"tekst": "x"}, label="Pilot: Salon")}

    @client.post("/agent/{aid}")
    async def run_agent(aid: str, actor=Depends(host.client_actor), s=Depends(host.db_session)):
        return {"run_id": await host.run_agent(s, actor, aid, "Zrób to")}

    @client.get("/activity/{kind}/{run_id}")
    async def activity(kind: str, run_id: str, actor=Depends(host.client_actor), s=Depends(host.db_session)):
        read = host.process_activity if kind == "process" else host.agent_activity
        return {"activity": await read(s, actor, run_id)}

    router.client_api = client
    return router
"""


def package(addon_id: str = "pilot", module: str = "fake_pilot_addon") -> bytes:
    data = {"id": addon_id, "module": module, "api_version": 1, "version": "1"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(data))
        z.writestr(f"python/{module}/__init__.py", CODE)
        z.writestr("web/index.js", "export const Page = () => null;")
    return out.getvalue()


@pytest.fixture(autouse=True)
def data_dir(settings, tmp_path: Path):
    settings.data_dir = str(tmp_path / "var")
    sys.modules.pop("fake_pilot_addon", None)


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _install(client) -> None:
    r = await client.post("/api/addons/upload", content=package())
    assert r.status_code == 200, r.text


async def _head(client, scope: str = PILOT) -> dict[str, str]:
    await enable(client)
    return bearer(await login(client, scope=scope))


async def _feature(client, head) -> bool:
    return bool((await client.get("/api/ext/v1/me", headers=head)).json()["features"]["pilot"])


async def test_feature_follows_install_and_switch(client):
    head = await _head(client)
    assert await _feature(client, head) is False
    assert (await client.get(f"{BASE}/pilots", headers=head)).status_code == 404
    await _install(client)
    assert await _feature(client, head) is True
    assert (await client.get(f"{BASE}/pilots", headers=head)).status_code == 200
    assert (await client.post("/api/addons/pilot/disable")).status_code == 200
    assert await _feature(client, head) is False
    assert (await client.get(f"{BASE}/pilots", headers=head)).status_code == 404
    assert (await client.post("/api/addons/pilot/enable")).status_code == 200
    assert await _feature(client, head) is True


async def test_scope_and_token_are_required_and_authoring_is_closed(client, container):
    await _install(client)
    old = await _head(client, "processes.read runs.start runs.read")
    r = await client.get(f"{BASE}/pilots", headers=old)
    assert r.status_code == 403 and r.json()["error"]["code"] == "ext.scope"
    assert (await client.get(f"{BASE}/pilots")).status_code == 401
    head = await _head(client)
    # trasa autora istnieje tylko pod /api/x, w API aplikacji nie ma metody ani adresu
    r = await client.get(f"{BASE}/pilots", headers=head)
    assert "authoring" not in r.json()
    assert (await client.post(f"{BASE}/pilots", headers=head)).status_code == 405
    assert (await client.get("/api/ext/v1/addons/udm/devices", headers=head)).status_code == 404
    # z włączonym logowaniem token aplikacji nie jest sesją XBPM
    container.settings.auth_enabled = True
    client.cookies.clear()
    assert (await client.get("/api/x/pilot/pilots", headers=head)).status_code == 401
    assert (await client.post("/api/x/pilot/pilots", headers=head)).status_code == 401


async def test_role_without_remote_view_has_no_pilot(client, container):
    await _install(client)
    head = await _head(client)
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "tylko", "Tylko", [])
        await sessions.set_password(s, user, "Atrapa-Testowa#3x9-test")
        await s.commit()
    container.settings.auth_enabled = True
    client.cookies.clear()
    body = {"username": "tylko", "password": "Atrapa-Testowa#3x9-test"}
    assert (await client.post("/api/auth/login", json=body)).status_code == 200
    token = bearer(await login(client, scope=PILOT))
    assert await _feature(client, token) is False
    assert (await client.get(f"{BASE}/pilots", headers=token)).status_code == 403
    assert head


async def test_process_follows_channel_rules(client, container, fake_cli):
    await _install(client)
    shown = await process(client, "Widoczny", [{"kind": "desktop"}])
    hidden = await process(client, "Tylko telefon", [{"kind": "mobile"}])
    head = await _head(client)

    info = (await client.get(f"{BASE}/process/{hidden}", headers=head)).json()
    assert info["startable"] is False and info["blocked"] == "not_in_app"
    r = await client.post(f"{BASE}/start/{hidden}", headers=head)
    assert r.status_code == 404 and r.json()["error"]["code"] == "ext.channel"

    started = await client.post(f"{BASE}/start/{shown}", headers=head)
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        assert run.state["source"]["kind"] == "app"
        actions = list(await s.scalars(select(AuditLog.action)))
    assert "ext.run_start" in actions and "ext.addon_call" in actions
    seen = (await client.get(f"{BASE}/activity/process/{run_id}", headers=head)).json()
    assert seen["activity"]["id"] == run_id and isinstance(seen["activity"]["steps"], list)
    other = (await client.get(f"{BASE}/activity/process/{'0' * 36}", headers=head)).json()
    assert other["activity"] is None

    # wyłączona integracja chowa procesy przed aplikacją, także z pilota
    await enable(client, **{"external_api.channels.desktop": False})
    r = await client.post(f"{BASE}/start/{shown}", headers=head)
    assert r.status_code == 404


async def test_agent_follows_app_switches(client, container, fake_cli):
    await _install(client)
    aid = await agent(client, "Doradca")
    head = await _head(client)
    r = await client.post(f"{BASE}/agent/{aid}", headers=head)
    assert r.status_code == 404 and r.json()["error"]["code"] == "ext.channel"
    await enable(client, **{"external_api.desktop.agents": True})
    r = await client.put(
        f"/api/agents/{aid}", json={"name": "Doradca", "role": "D", "desktop": True}
    )
    assert r.status_code == 200, r.text
    r = await client.post(f"{BASE}/agent/{aid}", headers=head)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    seen = (await client.get(f"{BASE}/activity/agent/{run_id}", headers=head)).json()["activity"]
    assert seen["id"] == run_id and "tools" in seen and json.dumps(seen)


async def test_tester_needs_its_own_scope_and_run_permission(client, container):
    """Zakres Kontroli jest osobny: zwykłe logowanie aplikacji nie otwiera tras maszyny testowej."""
    r = await client.post("/api/addons/upload", content=package("tester"))
    assert r.status_code == 200, r.text
    url = "/api/ext/v1/addons/tester/pilots"
    usual = await _head(client)
    assert (await client.get(url, headers=usual)).json()["error"]["code"] == "ext.scope"
    head = await _head(client, f"{PILOT} tester.control")
    assert (await client.get("/api/ext/v1/me", headers=head)).json()["features"]["tester"] is True
    assert (await client.get(url, headers=head)).status_code == 200
