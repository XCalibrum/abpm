# SPDX-License-Identifier: LicenseRef-ABPM
"""Czat w edytorze procesu: wybór agenta, rozmowa przy procesie, zmiany tylko w szkicu otwartego procesu."""

from __future__ import annotations

import json

import pytest

from app.core.errors import DomainError
from modules import agents, builder, chat, identity, mcp_gateway, runtime
from modules.builder.guide_prompt import PROCESS_PROMPT
from modules.builder.process_edit import apply_changes
from modules.builder.service import GUIDE_SCOPES

ALL = sorted(GUIDE_SCOPES)


async def _agent(container, name: str, scopes: list[str]) -> str:
    async with container.db.sessionmaker() as s:
        p = await identity.resolve_principal(s)
        skill = await agents.create_skill(
            s, p, agents.SkillIn(name=f"Skill {name}", builder=scopes)
        )
        agent = await agents.create_agent(s, p, agents.AgentSpec(name=name, skills=[skill.id]))
        await s.commit()
        return agent.id


def _spec(agent_id: str, name: str = "Wnioski") -> dict:
    return {
        "name": name,
        "pools": [{"id": "p1", "agent_id": agent_id}],
        "steps": [
            {
                "id": "t1",
                "pool": "p1",
                "kind": "task",
                "title": "Oceń",
                "instructions": "Oceń wniosek",
            },
            {"id": "end", "pool": "p1", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e1", "source": "t1", "target": "end"}],
        "start": "t1",
    }


async def _process(client, agent_id: str, name: str = "Wnioski") -> str:
    r = await client.post("/api/processes", json={"name": name})
    pid = r.json()["id"]
    saved = await client.put(f"/api/processes/{pid}", json=_spec(agent_id, name))
    assert saved.status_code == 200, saved.text
    return pid


async def _grant(container, conv_id: str) -> tuple[dict[str, str], str]:
    """Przebieg w rozmowie i nagłówki z przepustką przewodnika."""
    async with container.db.sessionmaker() as s:
        p = await identity.resolve_principal(s)
        conv = await chat.get(s, conv_id)
        run = runtime.AgentRun(
            agent_id=conv.agent_id,
            agent_version=1,
            conversation_id=conv.id,
            owner_id=p.user_id,
            prompt="x",
            workdir="w",
            session_id=conv.session_id,
            status="running",
        )
        s.add(run)
        await s.flush()
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=builder.tools_for(agents.ResolvedAgentSpec(name="Architekt", builder=ALL)),
            run_id=run.id,
            agent_id=conv.agent_id,
            user_id=p.user_id,
        )
        await s.commit()
        return {"Authorization": f"Bearer {token}"}, run.id


async def _call(client, h, tool, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    r = (await client.post("/api/mcp", json=body, headers=h)).json()["result"]
    return r["isError"], r["content"][0]["text"]


async def test_only_agents_with_every_scope_are_offered(client, container):
    await client.get("/api/agents")
    weak = await _agent(container, "Częściowy", ["processes"])
    pid = await _process(client, weak)
    url = f"/api/processes/{pid}/assistant"
    assert (await client.get(url)).json() == {"agent": None, "total": 0, "busy": False}
    assert (await client.post(url, json={"agent_id": weak})).status_code == 422

    strong = await _agent(container, "Architekt", ALL)
    found = (await client.get(url)).json()
    assert found["agent"]["agent_id"] == strong and found["total"] == 1

    await _agent(container, "Budowniczy", ALL)
    page = (await client.get(f"{url}/agents?limit=1&offset=1")).json()
    assert page["total"] == 2 and [a["name"] for a in page["items"]] == ["Budowniczy"]
    page = (await client.get(f"{url}/agents?q=ARCHI")).json()
    assert [a["agent_id"] for a in page["items"]] == [strong]


async def test_conversation_is_reused_and_can_start_fresh(client, container):
    await client.get("/api/agents")
    first, second = await _agent(container, "Alfa", ALL), await _agent(container, "Beta", ALL)
    pid, other = await _process(client, first), await _process(client, first, "Inny")
    url = f"/api/processes/{pid}/assistant"
    conv = (await client.post(url, json={"agent_id": second})).json()
    assert conv["process_id"] == pid and conv["title"] == "Proces: Wnioski"
    assert (await client.post(url, json={"agent_id": second})).json()["id"] == conv["id"]
    fresh = (await client.post(url, json={"agent_id": second, "fresh": True})).json()
    assert fresh["id"] != conv["id"]
    # inny proces: ten sam agent co ostatnio, ale osobna rozmowa
    seen = (await client.get(f"/api/processes/{other}/assistant")).json()
    assert seen["agent"]["agent_id"] == second
    there = (
        await client.post(f"/api/processes/{other}/assistant", json={"agent_id": second})
    ).json()
    assert there["id"] not in (conv["id"], fresh["id"])

    await _grant(container, there["id"])
    assert (await client.get(f"/api/processes/{other}/assistant")).json()["busy"] is True
    assert (await client.get(url)).json()["busy"] is False


async def test_agent_changes_only_the_draft_of_the_open_process(client, container):
    await client.get("/api/agents")
    agent = await _agent(container, "Architekt", ALL)
    pid, other = await _process(client, agent), await _process(client, agent, "Inny")
    conv = (await client.post(f"/api/processes/{pid}/assistant", json={"agent_id": agent})).json()
    h, run_id = await _grant(container, conv["id"])

    change = {
        "steps": [
            {"id": "t1", "title": "Oceń ryzyko"},
            {
                "id": "t2",
                "pool": "p1",
                "kind": "task",
                "title": "Opisz",
                "instructions": "Opisz decyzję",
            },
        ],
        "edges": [
            {"id": "e1", "target": "t2"},
            {"id": "e2", "source": "t2", "target": "end"},
        ],
    }
    err, text = await _call(client, h, "builder_edit_process", id=pid, **change)
    assert not err, text
    assert json.loads(text)["ready"], text
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    assert [(x["id"], x["title"]) for x in spec["steps"]] == [
        ("t1", "Oceń ryzyko"),
        ("end", "Koniec"),
        ("t2", "Opisz"),
    ]
    assert spec["steps"][0]["instructions"] == "Oceń wniosek"

    err, text = await _call(client, h, "builder_edit_process", id=other, **change)
    assert err and "nie powstał w tej rozmowie" in text
    for tool in ("builder_publish_process", "builder_delete_process"):
        err, text = await _call(client, h, tool, id=pid)
        assert err and "nie powstał w tej rozmowie" in text, tool
    err, text = await _call(
        client, h, "builder_set_visibility", kind="process", id=pid, visibility="public"
    )
    assert err, text

    async with container.db.sessionmaker() as s:
        prompt = await builder.guide_prompt_for(
            s, agents.ResolvedAgentSpec(name="Architekt", builder=ALL), run_id
        )
    assert pid in prompt and "„Wnioski”" in prompt and builder.GUIDE_PROMPT not in prompt


async def test_ordinary_guide_conversation_still_cannot_touch_the_process(client, container):
    await client.get("/api/agents")
    agent = await _agent(container, "Architekt", ALL)
    pid = await _process(client, agent)
    conv = (await client.post(f"/api/agents/{agent}/conversations", json={})).json()
    h, _ = await _grant(container, conv["id"])
    err, text = await _call(
        client, h, "builder_edit_process", id=pid, set={"description": "Zmiana"}
    )
    assert err and "nie powstał w tej rozmowie" in text


def test_apply_changes_merges_and_removes():
    spec = _spec("a1")
    out = apply_changes(spec, {"remove_steps": ["t1"], "set": {"description": "Opis"}})
    assert [x["id"] for x in out["steps"]] == ["end"]
    assert out["edges"] == [] and out["start"] is None and out["description"] == "Opis"
    assert len(spec["steps"]) == 2  # wejście bez zmian
    for bad in (
        {},
        {"remove_steps": ["nie_ma"]},
        {"steps": [{"title": "bez id"}]},
        {"set": {"steps": []}},
    ):
        with pytest.raises(DomainError):
            apply_changes(spec, bad)


def test_process_prompt_style():
    assert "—" not in PROCESS_PROMPT and ";" not in PROCESS_PROMPT
