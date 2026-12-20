# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import io
import zipfile


async def _agent(client, runtime: str) -> dict:
    skill = (
        await client.post(
            "/api/skills",
            json={"name": "Analiza łódzka", "instructions": "Analizuj dane.\nKrok 2."},
        )
    ).json()
    r = await client.post(
        "/api/agents",
        json={
            "name": "Analityk",
            "role": "Analiza",
            "goal": "Zbadaj dane",
            "runtime": runtime,
            "skills": [skill["id"]],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _zip(resp) -> dict[str, str]:
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
        return {n: z.read(n).decode("utf-8") for n in z.namelist()}


async def test_claude_export_has_agent_and_skill_files(client):
    agent = await _agent(client, "claude-cli")
    files = _zip(await client.get(f"/api/transfer/agent/{agent['id']}/export/provider"))
    assert set(files) == {
        ".claude/agents/analityk.md",
        ".claude/skills/analiza-lodzka/SKILL.md",
        "README.md",
    }
    assert "skills: [analiza-lodzka]" in files[".claude/agents/analityk.md"]
    assert "Zbadaj dane" in files[".claude/agents/analityk.md"]
    assert "name: analiza-lodzka" in files[".claude/skills/analiza-lodzka/SKILL.md"]
    assert "Analizuj dane." in files[".claude/skills/analiza-lodzka/SKILL.md"]


async def test_provider_can_be_chosen_and_unknown_is_404(client):
    agent = await _agent(client, "claude-cli")
    files = _zip(
        await client.get(f"/api/transfer/agent/{agent['id']}/export/provider?provider=copilot-cli")
    )
    assert ".github/agents/analityk.agent.md" in files
    files = _zip(
        await client.get(
            f"/api/transfer/agent/{agent['id']}/export/provider?provider=openai-compatible"
        )
    )
    assert "AGENTS.md" in files
    bad = await client.get(f"/api/transfer/agent/{agent['id']}/export/provider?provider=nic")
    assert bad.status_code == 404
