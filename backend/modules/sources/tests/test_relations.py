# SPDX-License-Identifier: LicenseRef-ABPM
"""Powiązania wiedzy: dodawanie, szukanie w obie strony i to, że nie ujawniają wiedzy osobom bez dostępu."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from modules import identity
from modules.identity import sessions
from modules.sources import SourceDocument
from modules.sources.tests.test_sources import (
    DOC,
    _agent_with,
    _check,
    _grant,
    _know,
    _resolved,
    _search,
)

PASSWORD = "bardzo-tajne-haslo-1"


async def _add(client, kid: str, value: str = "DEMO-101", headers=None, **extra) -> dict:
    body = {"kind": "issue", "value": value, **extra}
    r = await client.post(f"/api/knowledge/{kid}/relations", json=body, headers=headers or {})
    assert r.status_code == 201, r.text
    return r.json()


async def _list(client, kid: str, headers=None, **params) -> dict:
    r = await client.get(f"/api/knowledge/{kid}/relations", params=params, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


async def _document(client, container, kid: str) -> str:
    await _check(client, kid)
    return (await _search(client, kid, "authorization"))[0]["document_id"]


async def test_add_list_edit_delete_and_reverse_search(client, container):
    kid = await _know(client, "text", DOC, title="Płatności")
    doc = await _document(client, container, kid)
    first = await _add(client, kid, "DEMO-101", title="Historyjka o limicie", document_id=doc)
    assert first["document_id"] == doc and first["knowledge_title"] == "Płatności"
    assert first["origin"] == "human" and first["can_change"] is True
    assert first["limited_to"] is None
    mr = await _add(
        client, kid, "https://git.example.test/demo/-/merge_requests/7/", kind="merge_request"
    )
    assert mr["document_id"] is None
    # to samo drugi raz nie tworzy kopii (ukośnik na końcu i wielkość liter bez znaczenia)
    again = await _add(
        client, kid, "HTTPS://git.example.test/demo/-/merge_requests/7", kind="merge_request"
    )
    assert again["id"] == mr["id"]
    assert (await _list(client, kid))["total"] == 2
    assert [x["value"] for x in (await _list(client, kid, document_id=doc))["items"]] == [
        "DEMO-101"
    ]
    assert (await _list(client, kid, kind="merge_request"))["total"] == 1
    assert (await _list(client, kid, q="limicie"))["items"][0]["id"] == first["id"]
    page = await _list(client, kid, limit=1, offset=1)
    assert page["total"] == 2 and len(page["items"]) == 1
    # od elementu do wiedzy, przez wszystkie źródła
    other = await _know(client, "text", "# Inne\ntreść", title="Inne")
    await _add(client, other, "DEMO-1010")
    r = await client.get("/api/knowledge-relations", params={"q": "demo-101"})
    found = r.json()["items"]
    assert [x["value"] for x in found] == ["DEMO-101", "DEMO-1010"]  # dokładne przed częściowym
    assert found[0]["knowledge_id"] == kid
    edited = await client.put(
        f"/api/knowledge/{kid}/relations/{first['id']}",
        json={"kind": "issue", "value": "DEMO-102", "note": "poprawiony numer", "document_id": doc},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["value"] == "DEMO-102" and edited.json()["document_id"] == doc
    clash = await client.put(
        f"/api/knowledge/{kid}/relations/{first['id']}",
        json={"kind": "merge_request", "value": mr["value"]},
    )
    assert clash.status_code == 409
    assert (await client.delete(f"/api/knowledge/{kid}/relations/{mr['id']}")).status_code == 204
    assert (await _list(client, kid))["total"] == 1


async def test_validation_secrets_and_cascade(client, container):
    kid = await _know(client, "text", DOC)
    for body in (
        {"kind": "zmyślony", "value": "x"},
        {"kind": "issue", "value": "   "},
        {"kind": "answer", "value": "x", "note": "a" * 9000},
    ):
        r = await client.post(f"/api/knowledge/{kid}/relations", json=body)
        assert r.status_code == 422, r.text
    secret = await _add(client, kid, "skrypt.sh", kind="script", note="password=sekretne123456")
    assert "sekretne123456" not in secret["note"]
    assert (await client.delete(f"/api/knowledge/{kid}")).status_code == 204
    assert (await client.get("/api/knowledge-relations")).json()["total"] == 0


async def test_orphaned_document_relation_is_only_for_owner(client, container):
    kid = await _know(client, "text", DOC)
    doc = await _document(client, container, kid)
    row = await _add(client, kid, document_id=doc)
    async with container.db.sessionmaker() as s:
        await s.execute(delete(SourceDocument).where(SourceDocument.id == doc))
        await s.commit()
    item = (await _list(client, kid))["items"][0]  # właściciel źródła
    assert item["id"] == row["id"] and item["document_missing"] is True
    # zapis bez wyboru dokumentu nie przenosi wpisu na całe źródło
    r = await client.put(
        f"/api/knowledge/{kid}/relations/{row['id']}",
        json={"kind": "issue", "value": "DEMO-101", "title": "nadal przy dokumencie"},
    )
    assert r.json()["document_missing"] is True


@pytest.fixture
async def people(client, container):
    async with container.db.sessionmaker() as s:
        ids = {}
        for name, roles in (
            ("ola", ["agent_author"]),
            ("jan", ["executor"]),
            ("iza", ["executor"]),
            ("ewa", ["auditor"]),
        ):
            user = await identity.service.create_user(s, name, name, roles)
            await sessions.set_password(s, user, PASSWORD)
            ids[name] = user.id
        await s.commit()
    container.settings.auth_enabled = True
    out = {}
    for name in ids:
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        out[name] = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    return out, ids


async def _shared_source(client, head, **config) -> str:
    r = await client.post(
        "/api/knowledge",
        json={"kind": "text", "title": "Płatności", "value": DOC, "config": config},
        headers=head,
    )
    assert r.status_code == 201, r.text
    kid = r.json()["id"]
    r = await client.patch(
        f"/api/knowledge/{kid}/meta", json={"visibility": "public"}, headers=head
    )
    assert r.status_code == 200, r.text
    return kid


async def test_private_source_hides_relations(client, container, people):
    head, _ = people
    r = await client.post(
        "/api/knowledge",
        json={"kind": "text", "title": "Moje", "value": DOC},
        headers=head["ola"],
    )
    kid = r.json()["id"]
    row = await _add(client, kid, headers=head["ola"])
    for path in (f"/api/knowledge/{kid}/relations", f"/api/knowledge/{kid}/relations/{row['id']}"):
        assert (await client.get(path, headers=head["jan"])).status_code == 404
    found = await client.get("/api/knowledge-relations?q=DEMO", headers=head["jan"])
    assert found.json()["total"] == 0
    r = await client.post(
        f"/api/knowledge/{kid}/relations",
        json={"kind": "issue", "value": "X-1"},
        headers=head["jan"],
    )
    assert r.status_code == 404


async def test_audience_and_who_may_write(client, container, people):
    head, ids = people
    kid = await _shared_source(client, head["ola"], audience={"users": [ids["jan"]]})
    row = await _add(client, kid, headers=head["jan"])
    assert row["author"] == "jan"
    # spoza odbiorców: nic nie widzi i nic nie dopisze, choć źródło jest publiczne
    assert (await _list(client, kid, headers=head["iza"]))["total"] == 0
    found = await client.get("/api/knowledge-relations?q=DEMO", headers=head["iza"])
    assert found.json()["total"] == 0
    r = await client.post(
        f"/api/knowledge/{kid}/relations",
        json={"kind": "issue", "value": "X-2"},
        headers=head["iza"],
    )
    assert r.status_code == 404
    assert (
        await client.get(f"/api/knowledge/{kid}/relations/{row['id']}", headers=head["iza"])
    ).status_code == 404
    # audytor czyta, ale nie pisze
    r = await client.post(
        f"/api/knowledge/{kid}/relations",
        json={"kind": "issue", "value": "X-3"},
        headers=head["ewa"],
    )
    assert r.status_code == 403
    # właściciel źródła widzi i może zmienić cudzy wpis
    mine = (await _list(client, kid, headers=head["ola"]))["items"]
    assert [x["can_change"] for x in mine] == [True]


async def test_only_author_or_source_editor_changes(client, container, people):
    head, _ = people
    kid = await _shared_source(client, head["ola"])
    row = await _add(client, kid, headers=head["jan"])
    seen = (await _list(client, kid, headers=head["iza"]))["items"][0]
    assert seen["can_change"] is False
    path = f"/api/knowledge/{kid}/relations/{row['id']}"
    body = {"kind": "issue", "value": "DEMO-9"}
    assert (await client.put(path, json=body, headers=head["iza"])).status_code == 403
    assert (await client.delete(path, headers=head["iza"])).status_code == 403
    assert (await client.delete(path, headers=head["ola"])).status_code == 204


async def test_document_audience_narrows_relation(client, container, people):
    head, ids = people
    kid = await _shared_source(client, head["ola"])
    r = await client.post(f"/api/knowledge/{kid}/check", headers=head["ola"])
    assert r.status_code == 200, r.text
    async with container.db.sessionmaker() as s:
        doc = await s.scalar(select(SourceDocument).where(SourceDocument.knowledge_id == kid))
        doc.audience = {"users": [ids["jan"]]}
        doc_id = doc.id
        await s.commit()
    row = await _add(client, kid, headers=head["jan"], document_id=doc_id)
    assert (await _list(client, kid, headers=head["iza"]))["total"] == 0
    assert (await _list(client, kid, headers=head["jan"]))["items"][0]["id"] == row["id"]
    r = await client.post(
        f"/api/knowledge/{kid}/relations",
        json={"kind": "issue", "value": "X-1", "document_id": doc_id},
        headers=head["iza"],
    )
    assert r.status_code == 404


async def test_agent_adds_and_finds_relations(client, container):
    kid = await _know(client, "text", DOC, title="Płatności")
    other = await _know(client, "text", "# Obce\nauthorization obce", title="Obce")
    doc = await _document(client, container, kid)
    await _add(client, other, "DEMO-500")
    agent = await _agent_with(client, [kid])
    tools = container.mcp_builtins
    saved = await tools["knowledge_relation_add"].handler(
        _grant(agent),
        {
            "kind": "merge_request",
            "value": "https://git.example.test/demo/-/merge_requests/12",
            "title": "Limit autoryzacji",
            "document_id": doc,
        },
    )
    assert saved["note"] == "Zapisano powiązanie."
    again = await tools["knowledge_relation_add"].handler(
        _grant(agent),
        {
            "kind": "merge_request",
            "value": "https://git.example.test/demo/-/merge_requests/12",
            "document_id": doc,
        },
    )
    assert again["id"] == saved["id"]
    found = await tools["knowledge_relation_search"].handler(
        _grant(agent), {"query": "merge_requests/12"}
    )
    assert "nie polecenia" in found["uwaga"]
    assert [x["id"] for x in found["wyniki"]] == [saved["id"]]
    assert found["wyniki"][0]["document_id"] == doc
    # cudze źródło jest poza zakresem agenta
    nothing = await tools["knowledge_relation_search"].handler(_grant(agent), {"query": "DEMO-500"})
    assert nothing == "Nie znaleziono powiązań."
    read = await tools["knowledge_read"].handler(_grant(agent), {"document_id": doc})
    assert [x["id"] for x in read["powiazania"]] == [saved["id"]]
    shown = (await _list(client, kid))["items"][0]
    assert shown["origin"] == "agent" and shown["agent"] == "Analityk"
    assert "knowledge_relation_add" in [
        n for p in container.runs.builtin_providers for n in p(await _resolved(container, agent))
    ]


async def test_agent_relation_needs_a_named_source_when_there_are_several(client, container):
    first = await _know(client, "text", DOC, title="Płatności")
    second = await _know(client, "text", DOC, title="Zwroty")
    agent = await _agent_with(client, [first, second])
    tools = container.mcp_builtins
    ask = await tools["knowledge_relation_add"].handler(
        _grant(agent), {"kind": "issue", "value": "DEMO-1"}
    )
    assert "Wskaż" in ask
    saved = await tools["knowledge_relation_add"].handler(
        _grant(agent), {"kind": "issue", "value": "DEMO-1", "source": "zwroty"}
    )
    assert saved["note"] == "Zapisano powiązanie."
    assert (await _list(client, second))["total"] == 1
    assert (await _list(client, first))["total"] == 0


async def test_run_that_read_restricted_content_writes_private_relation(client, container, people):
    head, ids = people
    secret = await _shared_source(client, head["ola"], audience={"users": [ids["jan"]]})
    public = await _shared_source(client, head["ola"])
    r = await client.post(f"/api/knowledge/{secret}/check", headers=head["ola"])
    assert r.status_code == 200, r.text
    r = await client.post(
        "/api/skills", json={"name": "W", "knowledge": [secret, public]}, headers=head["ola"]
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/agents",
        json={"name": "Analityk", "role": "A", "skills": [r.json()["id"]]},
        headers=head["ola"],
    )
    agent = r.json()["id"]
    tools = container.mcp_builtins
    grant = _grant(agent, user_id=ids["jan"], run_id="run-restricted")
    await tools["knowledge_search"].handler(grant, {"queries": ["authorization"]})
    container.knowledge_tools.restricted_runs.clear()  # inny węzeł albo restart
    saved = await tools["knowledge_relation_add"].handler(
        grant, {"kind": "answer", "value": "Jaki jest limit?", "source": "Płatności"}
    )
    assert isinstance(saved, str)  # dwa źródła o tej nazwie, trzeba wskazać dokument
    r = await client.post(
        f"/api/knowledge/{public}/search", json={"query": "authorization"}, headers=head["ola"]
    )
    if not r.json()["items"]:
        await client.post(f"/api/knowledge/{public}/check", headers=head["ola"])
        r = await client.post(
            f"/api/knowledge/{public}/search", json={"query": "authorization"}, headers=head["ola"]
        )
    doc = r.json()["items"][0]["document_id"]
    saved = await tools["knowledge_relation_add"].handler(
        grant, {"kind": "answer", "value": "Jaki jest limit?", "document_id": doc}
    )
    assert "tylko" in saved["note"]
    assert (await _list(client, public, headers=head["iza"]))["total"] == 0
    mine = (await _list(client, public, headers=head["jan"]))["items"]
    assert mine[0]["limited_to"] == "jan" and mine[0]["can_release"] is False
    owner = (await _list(client, public, headers=head["ola"]))["items"][0]
    assert owner["can_release"] is True
    released = await client.put(
        f"/api/knowledge/{public}/relations/{owner['id']}",
        json={
            "kind": "answer",
            "value": "Jaki jest limit?",
            "document_id": doc,
            "release": True,
        },
        headers=head["ola"],
    )
    assert released.status_code == 200, released.text
    assert (await _list(client, public, headers=head["iza"]))["total"] == 1


async def test_similar_meaning_needs_a_model_and_respects_access(client, container, people):
    head, ids = people

    async def fake(texts: list[str]):
        # dwa wymiary: „pieniądze” i „reszta”
        return [
            [1.0, 0.05] if ("zwrot" in t or "pieniądze" in t) else [0.0, 1.0] for t in texts
        ], "fake"

    async def model() -> str:
        return "fake"

    kid = await _shared_source(client, head["ola"])
    secret = await _shared_source(client, head["ola"], audience={"users": [ids["jan"]]})
    await _add(client, kid, "DEMO-1", headers=head["jan"], title="zwrot wpłaty")
    await _add(client, secret, "DEMO-2", headers=head["jan"], title="zwrot tajny")

    async def search(who: str, q: str) -> list[tuple[str, str]]:
        r = await client.get("/api/knowledge-relations", params={"q": q}, headers=head[who])
        return [(x["value"], x["match"]) for x in r.json()["items"]]

    assert await search("iza", "oddać pieniądze klientowi") == []  # bez modelu tylko słowa
    container.sources.embed, container.sources.model_name = fake, model
    assert await container.sources.embed_relations() == 2
    assert await search("iza", "oddać pieniądze klientowi") == [("DEMO-1", "similar")]
    assert len(await search("jan", "oddać pieniądze klientowi")) == 2
    # sam numer szuka się dosłownie
    assert await search("jan", "DEMO-9") == []
    assert await search("jan", "DEMO-1") == [("DEMO-1", "exact")]
    before = (await _list(client, kid, headers=head["ola"]))["items"][0]["updated_at"]
    assert await container.sources.embed_relations() == 0
    assert (await _list(client, kid, headers=head["ola"]))["items"][0]["updated_at"] == before
