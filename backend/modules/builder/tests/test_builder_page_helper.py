# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomocnik w edytorze strony: agent systemowy, dostęp, narzędzia tylko dla jego rozmowy i granice zmian."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.core.errors import DomainError
from modules import agents, builder, chat, identity, mcp_gateway, runtime
from modules.builder import page_helper
from modules.builder.page_edit import apply_changes


async def _page(client, name="Wizyty", **extra):
    client.headers["x-test-draft"] = "1"  # fixtura nie publikuje sama
    r = await client.post("/api/pages", json={"name": name, "components": [], **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _grant(container, conv_id):
    """Przepustka dokładnie taka, jaką dostałby przebieg tej rozmowy."""
    async with container.db.sessionmaker() as s:
        conv = await chat.get(s, conv_id)
        run = runtime.AgentRun(
            agent_id=conv.agent_id,
            agent_version=1,
            conversation_id=conv.id,
            owner_id=conv.owner_id,
            prompt="x",
            workdir="w",
            session_id=conv.session_id,
            status="running",
        )
        s.add(run)
        await s.flush()
        tools = await page_helper.tools_for_run(s, run)
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=tools,
            run_id=run.id,
            agent_id=conv.agent_id,
            user_id=conv.owner_id,
        )
        prompt = await builder.guide_prompt_for(
            s, agents.ResolvedAgentSpec(name="Pomocnik stron"), run.id
        )
        await s.commit()
        return {"Authorization": f"Bearer {token}"}, tools, prompt


async def _call(client, h, tool, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    answer = (await client.post("/api/mcp", json=body, headers=h)).json()
    if "result" not in answer:  # narzędzie spoza przepustki
        return True, json.dumps(answer["error"], ensure_ascii=False)
    r = answer["result"]
    return r["isError"], r["content"][0]["text"]


async def _ok(client, h, tool, **arguments):
    err, text = await _call(client, h, tool, **arguments)
    assert not err, text
    return json.loads(text)


async def _open(client, page_id, **body):
    r = await client.post(f"/api/page-helper/{page_id}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


async def test_system_agent_is_hidden_and_follows_settings(client, container):
    page = await _page(client)
    info = (await client.get(f"/api/page-helper?page_id={page}")).json()
    assert info["agent"]["name"] == "Pomocnik stron" and info["busy"] is False

    conv = await _open(client, page)
    agent_id = conv["agent_id"]
    assert (await _open(client, page))["id"] == conv["id"]
    assert (await _open(client, page, fresh=True))["id"] != conv["id"]

    listed = (await client.get("/api/agents")).json()
    assert "Pomocnik stron" not in json.dumps(listed, ensure_ascii=False)
    assert (await client.get(f"/api/agents/{agent_id}")).status_code == 404
    assert (await client.delete(f"/api/agents/{agent_id}")).status_code == 404
    assert (await client.post(f"/api/agents/{agent_id}/conversations", json={})).status_code == 404

    r = await client.put("/api/settings/pages.helper_runtime", json={"value": "claude-cli"})
    assert r.status_code == 200, r.text
    await client.put("/api/settings/pages.helper_model", json={"value": "sonnet"})
    assert (await _open(client, page))["agent_id"] == agent_id
    async with container.db.sessionmaker() as s:
        row = await s.get(agents.Agent, agent_id)
        assert row.spec["model"] == "sonnet" and row.spec["skills"] == [] and row.version == 2


async def test_two_openings_at_once_both_work(client, container):
    page = await _page(client)
    url = f"/api/page-helper/{page}"
    first, second = await asyncio.gather(client.post(url, json={}), client.post(url, json={}))
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["agent_id"] == second.json()["agent_id"]


async def test_message_runs_the_helper_and_only_its_conversation_gets_tools(client, container):
    page = await _page(client)
    conv = await _open(client, page)
    r = await client.post(f"/api/conversations/{conv['id']}/messages", json={"text": "Dodaj tekst"})
    assert r.status_code == 201, r.text
    await container.runs.wait(r.json()["id"])
    h, tools, prompt = await _grant(container, conv["id"])
    assert set(tools) == set(page_helper.TOOLS) and "builder_publish_page" not in tools
    assert page in prompt and "Wizyty" in prompt
    assert "—" not in page_helper.PROMPT and ";" not in page_helper.PROMPT
    async with container.db.sessionmaker() as s:
        plain = runtime.AgentRun(conversation_id=None, owner_id="x")
        assert await page_helper.tools_for_run(s, plain) == []
    err, text = await _call(client, h, "builder_publish_page", id=page)
    assert err, text
    err, text = await _call(client, h, "builder_create_agent", spec={"name": "Obcy"})
    assert err, text


async def test_changes_only_the_open_page_and_its_new_subpages(client, container):
    other = await _page(client, "Cudza")
    page = await _page(client)
    conv = await _open(client, page)
    h, _, _ = await _grant(container, conv["id"])

    out = await _ok(
        client,
        h,
        "builder_edit_page",
        id=page,
        components=[{"id": "opis", "type": "markdown", "text": "Witaj"}],
    )
    assert out["components"] == ["opis"] and out["layout"][0]["type"] == "markdown"
    err, text = await _call(client, h, "builder_edit_page", id=other, name="Przejęta")
    assert err and "nie powstał w tej rozmowie" in text
    err, text = await _call(client, h, "builder_set_page_style", id=other, css="body{color:red}")
    assert err and "nie powstał w tej rozmowie" in text

    sub = await _ok(client, h, "builder_create_page", spec={"name": "Lekarz", "components": []})
    got = (await client.get(f"/api/pages/{sub['id']}?draft=true")).json()
    assert got["parent_id"] == page
    await _ok(
        client,
        h,
        "builder_edit_page",
        id=sub["id"],
        components=[{"id": "t", "type": "markdown", "text": "Terminy"}],
    )
    err, text = await _call(
        client,
        h,
        "builder_create_page",
        spec={"name": "Obok", "parent_id": other, "components": []},
    )
    assert err and "podstroną otwartej strony" in text
    err, text = await _call(client, h, "builder_edit_page", id=page, parent_id=other)
    assert err and "menu" in text

    # nic nie jest opublikowane
    assert (await client.get(f"/api/pages/{page}?draft=true")).json()["published_version"] is None


async def test_published_name_stays_and_draft_is_the_only_thing_changed(client, container):
    page = await _page(client)
    r = await client.put(
        f"/api/pages/{page}",
        json={"name": "Wizyty", "components": [{"id": "a", "type": "markdown", "text": "A"}]},
    )
    assert r.status_code == 200, r.text
    assert (await client.post(f"/api/pages/{page}/publish", json={})).status_code == 200
    conv = await _open(client, page)
    h, _, _ = await _grant(container, conv["id"])
    err, text = await _call(client, h, "builder_edit_page", id=page, name="Nowa nazwa")
    assert err and "opublikowana" in text
    await _ok(client, h, "builder_edit_page", id=page, components=[{"id": "a", "text": "B"}])
    live = (await client.get(f"/api/pages/{page}")).json()
    assert live["components"][0]["text"] == "A"


async def test_data_only_in_own_objects(client, container):
    client.headers["x-test-draft"] = "1"
    existing = await client.post(
        "/api/objects", json={"name": "Klienci", "fields": [{"label": "Nazwa", "type": "text"}]}
    )
    assert existing.status_code == 201, existing.text
    old = existing.json()["id"]
    await client.post(f"/api/objects/{old}/publish", json={})
    page = await _page(client)
    conv = await _open(client, page)
    h, _, _ = await _grant(container, conv["id"])

    err, text = await _call(client, h, "builder_save_record", id=old, data={"nazwa": "x"})
    assert err and "w tej rozmowie" in text
    err, text = await _call(
        client, h, "builder_update_object", id=old, spec={"name": "Klienci", "fields": []}
    )
    assert err and "nie powstał" in text

    doctors = await _ok(
        client,
        h,
        "builder_create_object",
        spec={"name": "Lekarze", "fields": [{"label": "Nazwisko", "type": "text"}]},
    )
    await _ok(client, h, "builder_publish_object", id=doctors["id"])
    await _ok(client, h, "builder_save_record", id=doctors["id"], data={"nazwisko": "Kowalska"})


async def test_needs_page_editing_rights(client, container, monkeypatch):
    page = await _page(client)
    conv = await _open(client, page)
    real = identity.Principal.can

    def can(self, permission):
        return permission != identity.Permission.OBJECT_MANAGE and real(self, permission)

    monkeypatch.setattr(identity.Principal, "can", can)
    assert (await client.get(f"/api/page-helper?page_id={page}")).json()["agent"] is None
    assert (await client.post(f"/api/page-helper/{page}", json={})).status_code == 403
    r = await client.post(f"/api/conversations/{conv['id']}/messages", json={"text": "hej"})
    assert r.status_code == 403
    _, tools, _ = await _grant(container, conv["id"])
    assert tools == []


def test_apply_changes_places_merges_and_removes():
    spec = {
        "name": "S",
        "components": [
            {"id": "a", "type": "markdown", "text": "1"},
            {"id": "b", "type": "markdown", "text": "2"},
        ],
    }
    out = apply_changes(
        spec,
        {
            "components": [
                {"id": "c", "type": "clock", "after": ""},
                {"id": "a", "text": "9"},
                {"id": "b", "before": "a"},
            ]
        },
    )
    assert [c["id"] for c in out["components"]] == ["c", "b", "a"]
    assert out["components"][2]["text"] == "9"
    assert [c["id"] for c in apply_changes(spec, {"remove": ["a"]})["components"]] == ["b"]
    assert spec["components"][0]["text"] == "1"
    for bad in ({}, {"remove": ["x"]}, {"components": [{"id": "n"}]}, {"components": [{}]}):
        with pytest.raises(DomainError):
            apply_changes(spec, bad)
