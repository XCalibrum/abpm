# SPDX-License-Identifier: LicenseRef-ABPM
"""Pulpit: rozmowy z agentami (funkcja administratora i przełącznik „Dostępny w aplikacji desktop” na agencie)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from modules.audit.models import AuditLog
from modules.external_api.tests.helpers import bearer, enable, login
from modules.runtime import AiUsage, ClaudeCliRuntime

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
CHAT = "processes.read runs.start runs.read files.write agents.chat"
ON = {"external_api.desktop.agents": True}


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _agent(client, name: str, desktop: bool = True, files: bool = False, **spec) -> str:
    body = {"name": name, "role": spec.pop("role", "Pomocnik"), "desktop": desktop, **spec}
    if files:
        skill = await client.post(
            "/api/skills", json={"name": f"Czytelnik {name}", "builtin_tools": ["files_read"]}
        )
        body["skills"] = [skill.json()["id"]]
    r = await client.post("/api/agents", json=body)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def _ready(client, **extra) -> dict[str, str]:
    await enable(client, **ON, **extra)
    return bearer(await login(client, scope=CHAT))


async def test_feature_and_agent_switch_both_needed(client):
    await enable(client)
    h = bearer(await login(client, scope=CHAT))
    me = (await client.get("/api/ext/v1/me", headers=h)).json()
    assert me["features"]["agents"] is False
    assert (await client.get("/api/ext/v1/agents", headers=h)).status_code == 404
    shown = await _agent(client, "Doradca", description="Pomaga w umowach")
    hidden = await _agent(client, "Ukryty", desktop=False)
    await enable(client, **ON)
    assert (await client.get("/api/ext/v1/me", headers=h)).json()["features"]["agents"] is True
    r = await client.get("/api/ext/v1/agents", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [a["id"] for a in body["items"]] == [shown] and body["total"] == 1
    assert body["items"][0]["description"] == "Pomaga w umowach"
    assert body["items"][0]["avatar"]["color"]
    # szukanie w nazwie, roli i opisie, strony
    assert (await client.get("/api/ext/v1/agents?q=umow", headers=h)).json()["total"] == 1
    assert (await client.get("/api/ext/v1/agents?q=faktury", headers=h)).json()["total"] == 0
    await _agent(client, "Drugi doradca")
    page = (await client.get("/api/ext/v1/agents?limit=1&offset=1", headers=h)).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    # agent bez przełącznika wygląda jak nieistniejący
    r = await client.post(f"/api/ext/v1/agents/{hidden}/conversations", json={}, headers=h)
    assert r.status_code == 404


async def test_scope_is_required(client):
    await enable(client, **ON)
    h = bearer(await login(client))
    r = await client.get("/api/ext/v1/agents", headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "ext.scope"


async def test_chat_streams_answer_and_shows_in_history(client, container, fake_cli):
    h = await _ready(client)
    agent = await _agent(client, "Rozmówca")
    r = await client.post(f"/api/ext/v1/agents/{agent}/conversations", json={}, headers=h)
    assert r.status_code == 201, r.text
    conv = r.json()
    assert conv["messages"] == [] and conv["agent"]["name"] == "Rozmówca"
    r = await client.post(
        f"/api/ext/v1/conversations/{conv['id']}/messages", json={"text": "Cześć"}, headers=h
    )
    assert r.status_code == 201, r.text
    msg = r.json()
    assert msg["text"] == "Cześć" and msg["status"] in ("queued", "running")
    await fake_cli.wait(msg["id"])
    r = await client.get(
        f"/api/ext/v1/conversations/{conv['id']}/messages/{msg['id']}/events", headers=h
    )
    assert r.status_code == 200
    events = [
        (block.split("\n")[0][7:], json.loads(block.split("\n")[1][6:]))
        for block in r.text.strip().split("\n\n")
        if block.startswith("event:")
    ]
    assert events[0][0] == "ready" and events[-1][0] == "done"
    assert events[-1][1]["status"] == "succeeded" and events[-1][1]["answer"]
    detail = (await client.get(f"/api/ext/v1/conversations/{conv['id']}", headers=h)).json()
    assert detail["title"] == "Cześć" and detail["active_run_id"] is None
    assert detail["messages"][0]["answer"] == events[-1][1]["answer"]
    # ta sama rozmowa jest w czacie XBPM
    web = (await client.get(f"/api/conversations/{conv['id']}")).json()
    assert web["messages"][0]["id"] == msg["id"]
    # historia: z agentem i ogólnie
    mine = (await client.get(f"/api/ext/v1/conversations?agent_id={agent}", headers=h)).json()
    assert [c["id"] for c in mine["items"]] == [conv["id"]] and mine["total"] == 1
    assert mine["items"][0]["agent_name"] == "Rozmówca"
    every = (await client.get("/api/ext/v1/conversations?q=cze", headers=h)).json()
    assert every["total"] == 1
    # gwiazdka i tagi
    r = await client.patch(
        f"/api/ext/v1/conversations/{conv['id']}",
        json={"favorite": True, "tags": ["Pilne"]},
        headers=h,
    )
    assert r.json()["favorite"] is True and r.json()["tags"] == ["Pilne"]
    assert (
        await client.get("/api/ext/v1/conversations?favorite=true&tag=pilne", headers=h)
    ).json()["total"] == 1
    async with container.db.sessionmaker() as s:
        usage = await s.scalar(select(AiUsage).where(AiUsage.run_id == msg["id"]))
        actions = set(await s.scalars(select(AuditLog.action)))
    assert usage is not None and usage.source == "desktop"
    assert {"ext.chat_start", "ext.chat_message", "chat.message"} <= actions
    # wyłączony agent znika z aplikacji razem z historią
    spec = (await client.get(f"/api/agents/{agent}")).json()["spec"]
    assert (
        await client.put(f"/api/agents/{agent}", json={**spec, "desktop": False})
    ).status_code == 200
    assert (
        await client.get(f"/api/ext/v1/conversations/{conv['id']}", headers=h)
    ).status_code == 404
    assert (await client.get("/api/ext/v1/conversations", headers=h)).json()["total"] == 0


async def test_cancel_and_delete(client, fake_cli):
    h = await _ready(client)
    agent = await _agent(client, "Powolny")
    conv = (
        await client.post(f"/api/ext/v1/agents/{agent}/conversations", json={}, headers=h)
    ).json()
    url = f"/api/ext/v1/conversations/{conv['id']}"
    msg = (await client.post(f"{url}/messages", json={"text": "SLEEP"}, headers=h)).json()
    busy = await client.post(f"{url}/messages", json={"text": "Jeszcze"}, headers=h)
    assert busy.status_code == 409
    assert (await client.get(url, headers=h)).json()["active_run_id"] == msg["id"]
    r = await client.post(f"{url}/cancel", headers=h)
    assert r.json()["cancelled"] == msg["id"]
    await fake_cli.wait(msg["id"])
    assert (await client.post(f"{url}/cancel", headers=h)).json()["cancelled"] is None
    assert (await client.delete(url, headers=h)).status_code == 204
    assert (await client.get(url, headers=h)).status_code == 404


async def test_files_from_the_prompt_become_attachments(client, container, fake_cli):
    h = await _ready(client, **{"external_api.desktop.files": True})
    agent = await _agent(client, "Czytacz", files=True)
    conv = (
        await client.post(f"/api/ext/v1/agents/{agent}/conversations", json={}, headers=h)
    ).json()
    assert conv["can_attach"] is True
    up = await client.post(
        "/api/ext/v1/files", files={"file": ("notatka.txt", b"tresc", "text/plain")}, headers=h
    )
    assert up.status_code == 201, up.text
    r = await client.post(
        f"/api/ext/v1/conversations/{conv['id']}/messages",
        json={"text": "Przeczytaj", "files": [up.json()["id"]]},
        headers=h,
    )
    assert r.status_code == 201, r.text
    msg = r.json()
    assert msg["attachments"] == ["notatka.txt"] and msg["text"] == "Przeczytaj"
    await fake_cli.wait(msg["id"])
    saved = Path(container.settings.data_dir) / "runs" / conv["id"] / "attachments" / "notatka.txt"
    assert saved.read_bytes() == b"tresc"
    # cudzy albo nieznany plik: 404
    r = await client.post(
        f"/api/ext/v1/conversations/{conv['id']}/messages",
        json={"text": "Jeszcze", "files": ["nie-ma-takiego"]},
        headers=h,
    )
    assert r.status_code == 404
