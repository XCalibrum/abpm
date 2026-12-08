# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

from modules import identity

DOC = """# Payments

## Acceptance criteria

The payment must finish in 30 seconds.

## Background

Payment history of the project.

## Change log

2025 payment v1.
"""

DIMENSIONS = [
    {
        "key": "type",
        "label": "Typ",
        "level": "section",
        "values": [
            {"value": "wymaganie", "heading": ["acceptance"]},
            {"value": "tło"},
            {"value": "historia", "heading": ["change log"], "hidden": True},
        ],
    },
    {"key": "system", "label": "System", "level": "document", "values": []},
]


class FakeModel:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, prompt: str, system: str) -> str:
        self.calls += 1
        return json.dumps(
            {
                "document": {"system": "Bramka"},
                # wartość spoza listy jest odrzucana
                "sections": {"1": {"type": "tło"}, "0": {"type": "zmyślona"}},
            }
        )


async def _source(client, **config) -> str:
    r = await client.post(
        "/api/knowledge", json={"kind": "text", "title": "W", "value": DOC, "config": config}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hits(client, kid: str, **body) -> list[dict]:
    r = await client.post(f"/api/knowledge/{kid}/search", json={"query": "payment", **body})
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def test_rules_then_one_model_call_noise_hidden_and_manual_fix_survives(client, container):
    model = FakeModel()
    container.sources.complete = model
    kid = await _source(client, categories=DIMENSIONS)
    await client.post(f"/api/knowledge/{kid}/check")
    assert model.calls == 1
    by_heading = {h["heading"].split(" > ")[-1]: h["categories"] for h in await _hits(client, kid)}
    assert by_heading["Acceptance criteria"] == {"type": "wymaganie", "system": "Bramka"}
    assert by_heading["Background"] == {"type": "tło", "system": "Bramka"}
    assert "Change log" not in by_heading
    only = await _hits(client, kid, filters={"type": "wymaganie"})
    assert [h["heading"].split(" > ")[-1] for h in only] == ["Acceptance criteria"]

    await client.post(f"/api/knowledge/{kid}/check")
    assert model.calls == 1  # nic się nie zmieniło

    doc = (await client.get(f"/api/knowledge/{kid}/documents")).json()["items"][0]
    detail = (await client.get(f"/api/knowledge/{kid}/documents/{doc['id']}")).json()
    section = next(x for x in detail["sections"] if x["heading_path"][-1] == "Background")
    r = await client.put(
        f"/api/knowledge/{kid}/documents/{doc['id']}/categories",
        json={"section_id": section["id"], "categories": {"type": "wymaganie"}},
    )
    assert r.status_code == 200, r.text
    await client.put(
        f"/api/knowledge/{kid}",
        json={"kind": "text", "title": "W", "value": DOC.replace("history of", "story of")},
    )
    await client.post(f"/api/knowledge/{kid}/check")
    detail = (await client.get(f"/api/knowledge/{kid}/documents/{doc['id']}")).json()
    section = next(x for x in detail["sections"] if x["heading_path"][-1] == "Background")
    assert section["manual"] and section["categories"] == {"type": "wymaganie"}


async def test_audience_by_role_and_unknown_role_rejected(client, container):
    bad = await client.post(
        "/api/knowledge",
        json={
            "kind": "text",
            "title": "x",
            "value": "y",
            "config": {"audience": {"roles": ["krol"]}},
        },
    )
    assert bad.status_code == 422 and "krol" in bad.text
    kid = await _source(client, audience={"roles": ["auditor"]})
    await client.post(f"/api/knowledge/{kid}/check")
    async with container.db.sessionmaker() as s:
        user = identity.User(username="ala", display_name="Ala")
        s.add(user)
        await s.flush()
        s.add(identity.UserRole(user_id=user.id, role="auditor"))
        await s.commit()
        viewer = await container.knowledge_tools.viewer_for(s, user.id)
        other = await container.knowledge_tools.viewer_for(s, "ktos")
        assert await container.sources.search(s, [kid], ["payment"], viewer=viewer)
        assert await container.sources.search(s, [kid], ["payment"], viewer=other) == []
    options = (await client.get("/api/knowledge-options")).json()
    assert "auditor" in options["roles"] and set(options) == {"roles"}
    found = (await client.get("/api/knowledge-options/users", params={"q": "AL"})).json()
    assert [u["name"] for u in found["items"]] == ["Ala"] and found["total"] == 1
    named = await client.get("/api/knowledge-options/users", params={"ids": user.id})
    assert named.json()["items"] == [{"id": user.id, "name": "Ala"}]
    none = await client.get("/api/knowledge-options/users", params={"q": "%"})
    assert none.json()["total"] == 0
