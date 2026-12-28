# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent w tle: co czyta, do czego dopisuje, kto to widzi i ile kosztuje."""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import select

from app.core.db import utcnow
from modules.chat import Conversation
from modules.engine import ProcessRun, StepRun
from modules.harvester import KnowledgeHarvest, extract
from modules.runtime import AgentRun, AiCall, LimitExceeded
from modules.sources import KnowledgeRelation, KnowledgeUse, SourceDocument
from modules.sources.tests import test_relations
from modules.sources.tests.test_relations import PASSWORD, _list, _shared_source
from modules.sources.tests.test_sources import _grant

MR = "https://git.example.test/demo/-/merge_requests/7"
#: użytkownicy ola, jan, iza i ewa (ta sama fikstura co w testach powiązań)
people = test_relations.people


class FakeAi:
    """Udaje model: zapamiętuje polecenia i oddaje kolejne przygotowane odpowiedzi."""

    def __init__(self, container) -> None:
        self.prompts: list[str] = []
        self.choices: list[tuple[str, str | None] | None] = []
        self.answers: list[str] = []
        container.harvester.ask = self

    async def __call__(self, prompt, system, choice):
        self.prompts.append(prompt)
        self.choices.append(choice)
        return self.answers.pop(0) if self.answers else '{"powiazania": []}'


def _answer(*rows) -> str:
    return "```json\n" + json.dumps({"powiazania": list(rows)}) + "\n```"


async def _enable(client, head, **values) -> None:
    for key, value in {"agent_enabled": True, **values}.items():
        r = await client.put(f"/api/settings/relations.{key}", json={"value": value}, headers=head)
        assert r.status_code == 200, r.text


async def _admin(container, client) -> dict[str, str]:
    """Ustawienia zmienia i historię czyta administrator."""
    from modules import identity
    from modules.identity import sessions

    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "adam", "adam", ["administrator"])
        await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    r = await client.post(
        "/api/auth/login", json={"username": "adam", "password": PASSWORD, "bearer": True}
    )
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def _setup(client, container, head):
    """Źródło ola (publiczne) i agent, który z niego korzysta. Zwraca (źródło, dokument, agent)."""
    kid = await _shared_source(client, head["ola"])
    r = await client.post(f"/api/knowledge/{kid}/check", headers=head["ola"])
    assert r.status_code == 200, r.text
    async with container.db.sessionmaker() as s:
        doc = await s.scalar(select(SourceDocument).where(SourceDocument.knowledge_id == kid))
    skill = await client.post(
        "/api/skills",
        json={"name": "Wiedza", "instructions": "x", "knowledge": [kid]},
        headers=head["ola"],
    )
    agent = await client.post(
        "/api/agents",
        json={"name": "Analityk", "role": "A", "skills": [skill.json()["id"]]},
        headers=head["ola"],
    )
    assert agent.status_code == 201, agent.text
    return kid, doc, agent.json()["id"]


async def _run(container, agent_id: str, owner: str, prompt: str, result: str, **extra) -> str:
    async with container.db.sessionmaker() as s:
        values = {
            "status": "succeeded",
            "kind": "agent",
            "created_at": utcnow() - timedelta(hours=1),
            "finished_at": utcnow() - timedelta(hours=1),
            **extra,
        }
        run = AgentRun(
            agent_id=agent_id,
            agent_version=1,
            owner_id=owner,
            prompt=prompt,
            result_text=result,
            workdir="x",
            session_id="s",
            **values,
        )
        s.add(run)
        await s.commit()
        return run.id


async def _conversation(container, agent_id: str, owner: str) -> str:
    async with container.db.sessionmaker() as s:
        row = Conversation(agent_id=agent_id, title="Rozmowa", owner_id=owner)
        s.add(row)
        await s.commit()
        return row.id


async def _use(container, run_id: str, kid: str, ref: str, read: bool = True) -> None:
    await container.sources.record_use(run_id, [(kid, ref)], read=read)


async def _rows(container) -> list[KnowledgeRelation]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(KnowledgeRelation).order_by(KnowledgeRelation.value)))


async def _jobs(container) -> list[KnowledgeHarvest]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(KnowledgeHarvest)))


def test_references_and_answer_checks():
    text = (
        f"Gotowe: {MR}. Zgłoszenie https://jira.example.test/browse/DEMO-12, "
        "kodowanie UTF-8, skrypt raport.sql"
    )
    assert extract.references(text) == [
        ("merge_request", MR),
        ("issue", "https://jira.example.test/browse/DEMO-12"),
    ]
    answer = _answer(
        {"dokument": 1, "rodzaj": "file", "wartosc": "raport.sql", "nazwa": "Raport"},
        {"dokument": 1, "rodzaj": "issue", "wartosc": "DEMO-999"},  # nie ma w tekście
        {"dokument": 2, "rodzaj": "answer", "wartosc": "limit"},  # nie ma takiego dokumentu
        {"dokument": 1, "rodzaj": "inne", "wartosc": "x"},
        {"dokument": 1, "rodzaj": "answer", "wartosc": "Jak liczyć limit"},
    )
    assert [(e.kind, e.value) for e in extract.parse(answer, text, 1)] == [
        ("file", "raport.sql"),
        ("answer", "Jak liczyć limit"),
    ]
    assert extract.parse('{"powiazania": []}', text, 1) == []
    assert extract.parse("Nie wiem.", text, 1) is None
    assert extract.parse('{"inne": 1}', text, 1) is None


def test_certain_reference_gets_description_from_the_model():
    certain = [extract.Entry(1, "merge_request", MR)]
    proposed = [
        extract.Entry(0, "answer", "Ile trwa limit"),
        extract.Entry(0, "merge_request", MR, "Limit autoryzacji", "Skrócony do 30 s"),
    ]
    assert extract.merge(certain, proposed) == [
        extract.Entry(1, "merge_request", MR, "Limit autoryzacji", "Skrócony do 30 s"),
        proposed[0],
    ]
    assert extract.merge(certain, []) == certain


async def test_knowledge_tools_record_what_was_used(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    grant = _grant(agent, ids["jan"], "run-1")
    await container.knowledge_tools.search(grant, {"queries": ["authorization"]})
    async with container.db.sessionmaker() as s:
        use = await s.scalar(select(KnowledgeUse))
    assert (use.run_id, use.knowledge_id, use.document_ref, use.read) == (
        "run-1",
        kid,
        doc.external_id,
        False,
    )
    await container.knowledge_tools.read(grant, {"document_id": doc.id})
    async with container.db.sessionmaker() as s:
        uses = list(await s.scalars(select(KnowledgeUse)))
    assert [u.read for u in uses] == [True]


async def test_disabled_by_default(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    ai = FakeAi(container)
    run = await _run(container, agent, ids["jan"], "zrób", f"MR {MR}")
    await _use(container, run, kid, doc.external_id)
    assert await container.harvester.tick() == 0
    assert ai.prompts == [] and await _rows(container) == []


async def test_conversation_is_read_once_and_stays_private(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    admin = await _admin(container, client)
    await _enable(client, admin, agent_runtime="openai-compatible", agent_model="maly-model")
    ai = FakeAi(container)
    talk = await _conversation(container, agent, ids["jan"])
    run = await _run(
        container, agent, ids["jan"], "Popraw limit", f"Zrobione: {MR}",
        kind="chat", conversation_id=talk,
    )  # fmt: skip
    await _use(container, run, kid, doc.external_id)
    ai.answers = [
        _answer(
            {"dokument": 1, "rodzaj": "answer", "wartosc": "Limit autoryzacji", "notatka": "30 s"},
            {"dokument": 1, "rodzaj": "merge_request", "wartosc": MR},
        )
    ]
    assert await container.harvester.tick() == 1
    assert ai.choices == [("openai-compatible", "maly-model")]
    assert "Popraw limit" in ai.prompts[0] and "zapiszemy na pewno" in ai.prompts[0]
    rows = await _rows(container)
    assert [(r.kind, r.origin, r.limited_to, r.created_by) for r in rows] == [
        ("answer", "system", ids["jan"], ids["jan"]),
        ("merge_request", "system", ids["jan"], ids["jan"]),
    ]
    assert rows[0].document_ref == doc.external_id and rows[0].run_id == talk
    # właściciel rozmowy widzi treść, osoba trzecia nic
    mine = (await _list(client, kid, headers=head["jan"]))["items"]
    assert {x["value"] for x in mine} == {MR, "Limit autoryzacji"}
    assert (await _list(client, kid, headers=head["iza"]))["total"] == 0
    # właściciel źródła wie, że coś jest, nie widzi treści i nie da się tego wysondować szukaniem
    theirs = (await _list(client, kid, headers=head["ola"]))["items"]
    assert [(x["hidden"], x["value"], x["note"], x["author"]) for x in theirs] == [
        (True, "", "", ""),
        (True, "", "", ""),
    ]
    assert (await _list(client, kid, headers=head["ola"], q="Limit"))["total"] == 0
    found = await client.get("/api/knowledge-relations?q=merge", headers=head["ola"])
    assert found.json()["total"] == 0
    path = f"/api/knowledge/{kid}/relations/{theirs[0]['id']}"
    assert (await client.get(path, headers=head["ola"])).json()["hidden"] is True
    body = {"kind": "answer", "value": "podmiana", "release": True}
    assert (await client.put(path, json=body, headers=head["ola"])).status_code == 404
    assert (await client.delete(path, headers=head["iza"])).status_code == 404
    # agent właściciela źródła też nie dostaje treści
    out = await container.knowledge_tools.read(
        _grant(agent, ids["ola"], "run-ola"), {"document_id": doc.id}
    )
    assert MR not in json.dumps(out)

    # nic nowego: bez pytania AI
    assert await container.harvester.tick() == 0
    assert len(ai.prompts) == 1
    # usunięte nie wraca, a z nowej wiadomości czytana jest tylko ona
    assert (await client.delete(path, headers=head["ola"])).status_code == 204
    await _run(
        container, agent, ids["jan"], "I co dalej?", f"Nadal {MR}", kind="chat",
        conversation_id=talk, created_at=utcnow() - timedelta(minutes=30),
        finished_at=utcnow() - timedelta(minutes=30),
    )  # fmt: skip
    assert await container.harvester.tick() == 1
    assert "I co dalej?" in ai.prompts[1] and "Popraw limit" not in ai.prompts[1]
    assert len(await _rows(container)) == 1
    job = (await _jobs(container))[0]
    assert (job.unit_kind, job.unit_id, job.status, job.added) == (
        "conversation",
        talk,
        "succeeded",
        2,
    )
    # autor udostępnia swój wpis: od teraz widzą go wszyscy z dostępem do dokumentu
    left = (await _list(client, kid, headers=head["jan"]))["items"][0]
    assert left["can_release"] is True
    body = {k: left[k] for k in ("kind", "value", "title", "note", "document_id")}
    path = f"/api/knowledge/{kid}/relations/{left['id']}"
    shared = await client.put(path, json={**body, "release": True}, headers=head["jan"])
    assert shared.status_code == 200, shared.text
    assert [x["value"] for x in (await _list(client, kid, headers=head["iza"]))["items"]] == [
        left["value"]
    ]


async def test_active_conversation_waits(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    await _enable(client, await _admin(container, client))
    ai = FakeAi(container)
    talk = await _conversation(container, agent, ids["jan"])
    run = await _run(
        container, agent, ids["jan"], "a", "b", kind="chat", conversation_id=talk,
        created_at=utcnow(), finished_at=utcnow(),
    )  # fmt: skip
    await _use(container, run, kid, doc.external_id)
    assert await container.harvester.tick() == 0
    assert ai.prompts == []


async def test_process_run_and_trial_run(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    admin = await _admin(container, client)
    await _enable(client, admin)
    ai = FakeAi(container)
    async with container.db.sessionmaker() as s:
        runs = [
            ProcessRun(
                process_version=1,
                name="Wdrożenie",
                spec={},
                status="succeeded",
                input="Zgłoszenie DEMO-5",
                owner_id=ids["jan"],
                world_id=world,
                finished_at=utcnow(),
            )
            for world in (None, "próba")
        ]
        s.add_all(runs)
        await s.flush()
        for run in runs:
            s.add(StepRun(run_id=run.id, seq=1, step_id="a", title="MR", kind="agent", output=MR))
        await s.commit()
        real, trial = [r.id for r in runs]
    for context in (real, trial):
        step = await _run(
            container, agent, ids["jan"], "krok", "ok", kind="process", context_ref=context
        )
        # delegacja korzysta z wiedzy za krok procesu
        child = await _run(
            container, agent, ids["jan"], "pomóż", "ok", kind="delegation", parent_run_id=step
        )
        await _use(container, child, kid, doc.external_id)
    assert await container.harvester.tick() == 1
    assert "Krok „MR”" in ai.prompts[0] and "DEMO-5" in ai.prompts[0]
    assert ai.choices == [None]
    assert [(r.value, r.run_id, r.limited_to) for r in await _rows(container)] == [
        (MR, real, ids["jan"])
    ]
    r = await client.get("/api/knowledge-agent/jobs", headers=admin)
    item = r.json()["items"][0]
    assert (item["unit_kind"], item["run_id"], item["owner"], item["added"]) == (
        "process",
        real,
        "jan",
        1,
    )
    assert "Wdrożenie" not in r.text
    assert (await client.get("/api/knowledge-agent/jobs", headers=head["jan"])).status_code == 403


async def test_limits_and_failed_answers(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    await _enable(client, await _admin(container, client), agent_per_round=1, agent_daily_limit=2)
    ai = FakeAi(container)
    for n in range(3):
        run = await _run(container, agent, ids["jan"], f"zadanie {n}", "wynik")
        await _use(container, run, kid, doc.external_id)
    ai.answers = ["to nie jest JSON"] * 10
    assert await container.harvester.tick() == 1
    assert len(ai.prompts) == 1
    job = (await _jobs(container))[0]
    assert (job.status, job.attempts, job.mark) == ("failed", 1, "")
    # ta sama praca najwyżej trzy razy
    await container.harvester.tick()
    await container.harvester.tick()
    await container.harvester.tick()
    assert [p.count("zadanie 0") for p in ai.prompts] == [1, 1, 1, 0]
    # dobowy limit liczony z dziennika AI
    async with container.db.sessionmaker() as s:
        s.add_all(AiCall(kind="relations", status="succeeded", duration_ms=1) for _ in range(2))
        await s.commit()
    assert await container.harvester.tick() == 0
    assert len(ai.prompts) == 4


async def test_unit_owner_outside_document_audience_gets_nothing(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    await _enable(client, await _admin(container, client))
    ai = FakeAi(container)
    run = await _run(container, agent, ids["iza"], "zrób", MR)
    await _use(container, run, kid, doc.external_id)
    async with container.db.sessionmaker() as s:
        row = await s.get(SourceDocument, doc.id)
        row.audience = {"users": [ids["jan"]]}
        await s.commit()
    assert await container.harvester.tick() == 0
    assert ai.prompts == []


async def test_question_goes_to_the_journal(client, container, people, monkeypatch):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    await _enable(client, await _admin(container, client))
    seen = {}

    async def complete(prompt, system="", timeout=90.0, **kw):
        seen.update(kw)
        return '{"powiazania": []}'

    monkeypatch.setattr(container.runs, "complete", complete)
    run = await _run(container, agent, ids["jan"], "zrób", "wynik")
    await _use(container, run, kid, doc.external_id)
    assert await container.harvester.tick() == 1
    assert seen == {"kind": "relations", "choice": None}


async def test_token_limit_waits_without_using_an_attempt(client, container, people):
    head, ids = people
    kid, doc, agent = await _setup(client, container, head)
    await _enable(client, await _admin(container, client))
    run = await _run(container, agent, ids["jan"], "zrób", MR)
    await _use(container, run, kid, doc.external_id)

    async def over(prompt, system, choice):
        raise LimitExceeded("Limit tokenów systemu wyczerpany.")

    container.harvester.ask = over
    assert await container.harvester.tick() == 0
    job = (await _jobs(container))[0]
    assert (job.status, job.attempts, job.mark) == ("failed", 0, "")
    FakeAi(container)
    assert await container.harvester.tick() == 1
    assert [r.value for r in await _rows(container)] == [MR]
