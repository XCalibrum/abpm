# SPDX-License-Identifier: LicenseRef-ABPM
"""Powiązania z elementami XBPM (przebieg, rozmowa, plik, rekord) i wiedza przy wyniku przebiegu.

Najważniejsze: powiązanie nie zdradza nazwy ani istnienia elementu osobie, która nie może go otworzyć.
"""

from __future__ import annotations

import json

from sqlalchemy import delete, select

from app.core.db import utcnow
from modules.chat import Conversation
from modules.engine import ProcessRun
from modules.library import LibraryFile
from modules.runtime import AgentRun
from modules.sources import SourceDocument
from modules.sources.tests import test_relations
from modules.sources.tests.test_relations import _add, _list, _shared_source
from modules.sources.tests.test_sources import _grant

people = test_relations.people


async def _rows(container, *rows) -> list[str]:
    async with container.db.sessionmaker() as s:
        s.add_all(rows)
        await s.commit()
        return [r.id for r in rows]


def _process_run(owner: str, **extra) -> ProcessRun:
    values = {"status": "succeeded", "finished_at": utcnow(), **extra}
    return ProcessRun(
        name="Rozliczenie marca", process_version=1, spec={}, owner_id=owner, **values
    )


async def _agent(client, head, kid: str) -> str:
    skill = await client.post(
        "/api/skills", json={"name": "W", "instructions": "x", "knowledge": [kid]}, headers=head
    )
    agent = await client.post(
        "/api/agents",
        json={"name": "Analityk", "role": "A", "skills": [skill.json()["id"]]},
        headers=head,
    )
    assert agent.status_code == 201, agent.text
    return agent.json()["id"]


async def _document(client, container, head, kid: str) -> SourceDocument:
    r = await client.post(f"/api/knowledge/{kid}/check", headers=head)
    assert r.status_code == 200, r.text
    async with container.db.sessionmaker() as s:
        return await s.scalar(select(SourceDocument).where(SourceDocument.knowledge_id == kid))


async def test_element_is_named_only_for_people_who_can_open_it(client, container, people):
    head, ids = people
    kid = await _shared_source(client, head["ola"])
    agent = await _agent(client, head["ola"], kid)
    [run] = await _rows(container, _process_run(ids["jan"]))
    [talk] = await _rows(
        container, Conversation(agent_id=agent, title="Tajna rozmowa", owner_id=ids["jan"])
    )
    [file] = await _rows(container, LibraryFile(name="umowa.pdf", owner_id=ids["jan"]))
    for kind, value, title, url in (
        ("process_run", run, "Rozliczenie marca", f"/runs/{run}"),
        ("conversation", talk, "Tajna rozmowa", f"/agents/{agent}/chat/{talk}"),
        ("library_file", file, "umowa.pdf", f"/library/{file}"),
    ):
        row = await _add(client, kid, value, headers=head["jan"], kind=kind)
        assert row["element"] == {"title": title, "url": url}
        # ktoś bez dostępu nie wskaże cudzego elementu, a odpowiedź nie zdradza, że on istnieje
        answers = []
        for wanted in (value, "nie-ma-takiego"):
            r = await client.post(
                f"/api/knowledge/{kid}/relations",
                json={"kind": kind, "value": wanted},
                headers=head["iza"],
            )
            assert r.status_code == 422, r.text
            answers.append(r.json()["error"]["message"])
        assert answers[0] == answers[1]
    # osoba trzecia nie widzi nic, właściciel źródła wie tylko, że wpis jest, i może go usunąć
    assert (await _list(client, kid, headers=head["iza"]))["total"] == 0
    theirs = (await _list(client, kid, headers=head["ola"]))["items"]
    assert len(theirs) == 3
    assert all(x["hidden"] and x["element"] is None and x["value"] == "" for x in theirs)
    assert "umowa" not in json.dumps(theirs) and talk not in json.dumps(theirs)
    # szukanie po nazwie elementu działa u uprawnionej osoby i niczego nie zdradza innym
    assert (await _list(client, kid, headers=head["jan"], q="umowa.pdf"))["total"] == 1
    assert (await _list(client, kid, headers=head["ola"], q="umowa.pdf"))["total"] == 0
    path = f"/api/knowledge/{kid}/relations/{theirs[0]['id']}"
    body = {"kind": "other", "value": "podmiana"}
    assert (await client.put(path, json=body, headers=head["ola"])).status_code == 404
    assert (await client.delete(path, headers=head["iza"])).status_code == 404
    assert (await client.delete(path, headers=head["ola"])).status_code == 204
    # element usunięty: autor nadal może sprzątnąć wpis
    async with container.db.sessionmaker() as s:
        await s.execute(delete(Conversation).where(Conversation.id == talk))
        await s.commit()
    left = (await _list(client, kid, headers=head["jan"]))["items"]
    assert any(x["hidden"] and x["kind"] == "conversation" and x["can_change"] for x in left)


async def test_record_element_and_picker(client, container):
    kid = (
        await client.post("/api/knowledge", json={"kind": "text", "title": "W", "value": "# A\nb"})
    ).json()["id"]
    spec = {
        "name": "Firma",
        "fields": [
            {"key": "nazwa", "label": "Nazwa", "type": "text", "required": True},
        ],
    }
    r = await client.post("/api/objects", json=spec)
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    await client.post(f"/api/objects/{oid}/publish")
    for name in ("Acme", "Beta"):
        r = await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa": name}})
        assert r.status_code == 201, r.text

    async def pick(**params) -> dict:
        r = await client.get("/api/knowledge-elements", params=params)
        assert r.status_code == 200, r.text
        return r.json()

    objects = (await pick(kind="object", q="firm"))["items"]
    assert [o["id"] for o in objects] == [oid]
    assert (await pick(kind="record", object_id=oid))["total"] == 2
    found = (await pick(kind="record", object_id=oid, q="acm"))["items"]
    assert [x["title"] for x in found] == ["Firma: Acme"]
    row = await _add(client, kid, found[0]["id"], kind="record")
    assert row["element"]["title"] == "Firma: Acme"
    assert row["element"]["url"] == f"/config/objects/{oid}/data/{found[0]['id'].split('/')[1]}"
    for kind in ("process_run", "conversation", "library_file", "record", "zmyślony"):
        assert (await pick(kind=kind))["total"] == 0


async def test_agent_links_element_with_rights_of_the_person(client, container, people):
    head, ids = people
    kid = await _shared_source(client, head["ola"])
    agent = await _agent(client, head["ola"], kid)
    [run] = await _rows(container, _process_run(ids["jan"]))
    tools = container.knowledge_tools
    out = await tools.relation_add(
        _grant(agent, ids["jan"], "r-1"), {"kind": "process_run", "value": run}
    )
    assert out["note"].startswith("Zapisano")
    found = await tools.relation_search(_grant(agent, ids["jan"], "r-2"), {"query": "marca"})
    assert found["wyniki"][0]["name"] == "Rozliczenie marca"
    assert found["wyniki"][0]["element_url"] == f"/runs/{run}"
    # nazwa elementu to treść zawężona: przebieg, który ją poznał, nie rozgłasza jej dalej
    assert await container.sources.knows_restricted("r-2")
    other = await tools.relation_search(_grant(agent, ids["iza"], "r-3"), {"query": "marca"})
    assert other == "Nie znaleziono powiązań."


async def test_knowledge_behind_a_result(client, container, people):
    head, ids = people
    kid = await _shared_source(client, head["ola"])
    doc = await _document(client, container, head["ola"], kid)
    agent = await _agent(client, head["ola"], kid)
    [run] = await _rows(container, _process_run(ids["jan"]))
    [branch] = await _rows(container, _process_run(ids["jan"], parent_run_id=run))

    def agent_run(**extra) -> AgentRun:
        return AgentRun(
            agent_id=agent, agent_version=1, owner_id=ids["jan"], prompt="p", workdir="x",
            session_id="s", status="succeeded", kind="agent", **extra,
        )  # fmt: skip

    [step] = await _rows(container, agent_run(context_ref=branch))
    [delegated] = await _rows(container, agent_run(parent_run_id=step))
    await container.sources.record_use(step, [(kid, "tylko-znaleziony")], read=False)
    await container.sources.record_use(delegated, [(kid, doc.external_id)], read=True)
    await _add(client, kid, "DEMO-7", headers=head["jan"])  # niezwiązane z przebiegiem
    await _add(client, kid, run, headers=head["jan"], kind="process_run")
    await container.knowledge_tools.relation_add(
        _grant(agent, ids["jan"], delegated), {"kind": "issue", "value": "DEMO-8"}
    )
    r = await client.get(f"/api/knowledge-work/{run}", headers=head["jan"])
    assert r.status_code == 200, r.text
    assert [(d["id"], d["knowledge_title"]) for d in r.json()["documents"]] == [
        (doc.id, "Płatności")
    ]
    assert {x["value"] for x in r.json()["relations"]} == {run, "DEMO-8"}
    # cudzy przebieg i przebieg, którego nie ma, wyglądają tak samo
    for wanted in (run, "nie-ma"):
        r = await client.get(f"/api/knowledge-work/{wanted}", headers=head["iza"])
        assert r.status_code == 404
    # osoba, która widzi przebieg, a nie widzi już źródła, nie dostaje jego tytułów
    r = await client.patch(
        f"/api/knowledge/{kid}/meta", json={"visibility": "private"}, headers=head["ola"]
    )
    assert r.status_code == 200, r.text
    r = await client.get(f"/api/knowledge-work/{run}", headers=head["jan"])
    assert r.json() == {"documents": [], "relations": []}
