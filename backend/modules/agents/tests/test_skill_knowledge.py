# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import sys
from pathlib import Path

from modules.runtime import ClaudeCliRuntime

DRIVE = Path.cwd().drive  # "C:" na Windows, pusto na Linuksie


async def _know(client, title: str, kind: str = "dir", value: str = f"{DRIVE}/repo") -> str:
    r = await client.post("/api/knowledge", json={"kind": kind, "title": title, "value": value})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _skill(client, name: str, knowledge: list[str]) -> dict:
    r = await client.post(
        "/api/skills", json={"name": name, "instructions": "x", "knowledge": knowledge}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _agent(client, name: str, **extra) -> dict:
    r = await client.post("/api/agents", json={"name": name, "role": "Analityk", **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def test_skill_with_knowledge_gives_agent_effective_knowledge_deduplicated(client):
    k1, k2 = (
        await _know(client, "Repo A", value=f"{DRIVE}/a"),
        await _know(client, "Repo B", value=f"{DRIVE}/b"),
    )
    s1, s2 = await _skill(client, "Skill 1", [k1, k2]), await _skill(client, "Skill 2", [k2])
    assert [r["title"] for r in s1["resolved_knowledge"]] == ["Repo A", "Repo B"]
    agent = await _agent(client, "Agent", skills=[s1["id"], s2["id"]])
    eff = {e["knowledge_id"]: e for e in agent["effective_knowledge"]}
    assert list(eff) == [k1, k2]  # kolejność skilli i wiedzy w skillu, bez powtórzeń
    assert eff[k2]["required_by"] == ["Skill 1", "Skill 2"]
    assert eff[k1]["required_by"] == ["Skill 1"]
    assert agent["knowledge_count"] == 2
    listed = {a["id"]: a for a in (await client.get("/api/agents")).json()["items"]}
    assert listed[agent["id"]]["knowledge_count"] == 2
    plain = await _agent(client, "Bez skilla")
    assert plain["effective_knowledge"] == [] and plain["knowledge_count"] == 0


async def test_unknown_knowledge_in_skill_is_422_with_path(client):
    r = await client.post(
        "/api/skills", json={"name": "Zły", "instructions": "x", "knowledge": ["nie-ma"]}
    )
    assert r.status_code == 422
    issue = r.json()["error"]["issues"][0]
    assert issue["code"] == "skills.knowledge_missing" and issue["path"] == "knowledge.0"
    dup = await client.post(
        "/api/skills", json={"name": "Dup", "instructions": "x", "knowledge": ["a", "a"]}
    )
    assert dup.status_code == 422


async def test_usage_and_delete_protection(client):
    k = await _know(client, "Wiedza")
    skill = await _skill(client, "Skill", [k])
    agent = await _agent(client, "Przez skill", skills=[skill["id"]])
    info = (await client.get(f"/api/knowledge/{k}")).json()
    assert info["used_by_skills"] == [{"id": skill["id"], "name": "Skill"}]
    assert [(a["id"], a["via"]) for a in info["used_by_agents"]] == [(agent["id"], "skill")]
    assert info["used_by_agents"][0]["skill_name"] == "Skill"
    assert (await client.delete(f"/api/knowledge/{k}")).status_code == 409  # wymaga go skill
    await client.put(
        f"/api/skills/{skill['id']}", json={"name": "Skill", "instructions": "x", "knowledge": []}
    )
    assert (await client.delete(f"/api/knowledge/{k}")).status_code == 204


async def test_detach_links_from_related_list_allows_delete(client):
    k = await _know(client, "Wiedza")
    skill = await _skill(client, "Skill", [k])
    direct = await _agent(client, "Przez skill", skills=[skill["id"]])
    assert (
        await client.delete(f"/api/agents/{direct['id']}/links/skills/{skill['id']}")
    ).status_code == 204
    got = (await client.get(f"/api/agents/{direct['id']}")).json()
    assert got["spec"]["skills"] == [] and got["version"] == 2
    # wiedza i serwery MCP nie są już odwołaniami agenta
    assert (
        await client.delete(f"/api/agents/{direct['id']}/links/knowledge/{k}")
    ).status_code == 404
    assert (
        await client.delete(f"/api/skills/{skill['id']}/links/knowledge/{k}")
    ).status_code == 204
    assert (await client.get(f"/api/skills/{skill['id']}")).json()["knowledge"] == []
    assert (await client.delete(f"/api/agents/{direct['id']}/links/zly/{k}")).status_code == 404
    assert (await client.delete(f"/api/knowledge/{k}")).status_code == 204


async def test_skill_update_propagates_and_child_inherits_and_recomputes(client):
    k = await _know(client, "Wiedza")
    skill = await _skill(client, "Skill", [])
    parent = await _agent(client, "Rodzic", skills=[skill["id"]])
    child = (
        await client.post(f"/api/agents/{parent['id']}/children", json={"name": "Dziecko"})
    ).json()
    assert child["effective_knowledge"] == []
    await client.put(
        f"/api/skills/{skill['id']}", json={"name": "Skill", "instructions": "x", "knowledge": [k]}
    )
    for a in (parent, child):  # zmiana skilla działa od razu, bez nowej wersji agenta
        got = (await client.get(f"/api/agents/{a['id']}")).json()
        assert [e["knowledge_id"] for e in got["effective_knowledge"]] == [k]
    # child zmienia skille — wiedza ze skilla rodzica znika
    swapped = await client.put(f"/api/agents/{child['id']}", json={**child["spec"], "skills": []})
    assert swapped.json()["effective_knowledge"] == []


async def test_runtime_gets_dirs_from_skill_knowledge(client, container):
    fake = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(fake)])
    k = await _know(client, "Katalog", value=f"{DRIVE}/z-skilla")
    skill = await _skill(client, "Skill", [k])
    agent = await _agent(client, "Agent", skills=[skill["id"]])
    r = await client.post("/api/runs", json={"agent_id": agent["id"], "prompt": "zrób"})
    await container.runs.wait(r.json()["id"])
    import json

    call = json.loads(
        (Path(container.settings.data_dir) / "runs" / r.json()["id"] / ".fake_call.json").read_text(
            encoding="utf-8"
        )
    )
    argv = call["argv"]
    assert f"{DRIVE}/z-skilla" in argv[argv.index("--add-dir") + 1 :]
