# SPDX-License-Identifier: LicenseRef-ABPM
"""Tryb przewodnika: rejestr rozmowy, strażnik własności, usuwanie, fragment promptu."""

from __future__ import annotations

import json
from uuid import uuid4

from sqlalchemy import select

from modules import agents, audit, builder, chat, identity, mcp_gateway, runtime, services
from modules.builder.helpers import MAX_WRITES_PER_RUN
from modules.builder.service import GUIDE_SCOPES

ALL = sorted(GUIDE_SCOPES)
GUIDE_SPEC = agents.ResolvedAgentSpec(name="Superagent", builder=ALL)
GUIDE_TOOLS = builder.tools_for(GUIDE_SPEC)
OP = {"method": "GET", "path": "/rates", "read_only": True}


def rpc(tool, **arguments):
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }


async def _run(container, *, conversation=True):
    """Agent, (opcjonalnie) rozmowa i przebieg; zwraca nagłówki z przepustką przewodnika."""
    async with container.db.sessionmaker() as s:
        principal = await identity.resolve_principal(s)
        agent = await agents.create_agent(
            s, principal, GUIDE_SPEC.model_copy(update={"name": f"S{uuid4().hex[:8]}"})
        )
        conv_id = None
        if conversation:
            conv = chat.Conversation(agent_id=agent.id, title="Rozmowa", owner_id=principal.user_id)
            s.add(conv)
            await s.flush()
            conv_id = conv.id
        run = runtime.AgentRun(
            agent_id=agent.id,
            agent_version=agent.version,
            conversation_id=conv_id,
            owner_id=principal.user_id,
            prompt="x",
            workdir="w",
            session_id=conv_id or "s",
        )
        s.add(run)
        await s.flush()
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=GUIDE_TOOLS,
            run_id=run.id,
            agent_id=agent.id,
            user_id=principal.user_id,
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}, run.id


async def _call(client, h, tool, **arguments):
    r = (await client.post("/api/mcp", json=rpc(tool, **arguments), headers=h)).json()["result"]
    return r["isError"], r["content"][0]["text"]


async def _ok(client, h, tool, **arguments):
    err, text = await _call(client, h, tool, **arguments)
    assert not err, text
    return json.loads(text)


async def _items(client, h):
    return (await _ok(client, h, "builder_session_list"))["items"]


async def _manual_service(container, name="Reczna"):
    async with container.db.sessionmaker() as s:
        principal = await identity.resolve_principal(s)
        svc = await services.create_service(
            s,
            actor=principal,
            definition=None,
            name=name,
            base_url="https://example.test",
            source_url=None,
            credential_id=None,
        )
        await s.commit()
        return svc.id


def _agent_spec(name, skills=()):
    return {
        "name": name,
        "role": "Analityk",
        "skills": list(skills),
        "avatar": {"color": "teal", "variant": 2},
    }


async def test_is_guide_needs_every_scope():
    assert builder.is_guide(GUIDE_SPEC)
    assert not builder.is_guide(agents.ResolvedAgentSpec(name="Część", builder=ALL[:-1]))
    assert "builder_session_list" in GUIDE_TOOLS
    assert "builder_delete_agent" in GUIDE_TOOLS
    partial = builder.tools_for(agents.ResolvedAgentSpec(name="Część", builder=["agents"]))
    assert "builder_session_list" not in partial
    assert not [t for t in partial if t.startswith("builder_delete_")]


async def test_create_registers_and_owned_update_works(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    created = await _ok(
        client, h, "builder_create_service", name="Kursy", base_url="https://example.test"
    )
    items = await _items(client, h)
    assert [(i["type"], i["id"], i["title"]) for i in items] == [
        ("service", created["id"], "Kursy")
    ]
    assert items[0]["link"] == created["link"]
    await _ok(
        client, h, "builder_add_operation", service_id=created["id"], name="rates", operation=OP
    )


async def test_update_of_foreign_element_is_refused_with_link(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    foreign = await _manual_service(container)
    err, text = await _call(
        client, h, "builder_add_operation", service_id=foreign, name="rates", operation=OP
    )
    assert err
    assert "nie powstał w tej rozmowie" in text
    assert f"/config/services/{foreign}" in text
    assert await _items(client, h) == []


async def test_conversations_do_not_see_each_other(client, container):
    await client.get("/api/agents")
    h1, _ = await _run(container)
    h2, _ = await _run(container)
    one = await _ok(client, h1, "builder_create_service", name="Jeden", base_url="https://a.test")
    assert await _items(client, h2) == []
    err, _text = await _call(
        client, h2, "builder_add_operation", service_id=one["id"], name="rates", operation=OP
    )
    assert err
    err, _text = await _call(client, h2, "builder_delete_service", id=one["id"])
    assert err


async def test_run_without_conversation_has_no_registry(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container, conversation=False)
    created = await _ok(client, h, "builder_create_service", name="Bez", base_url="https://a.test")
    assert await _items(client, h) == []
    # poza rozmową zachowanie bez zmian: zapis bez strażnika
    foreign = await _manual_service(container, "Inna")
    await _ok(client, h, "builder_add_operation", service_id=foreign, name="rates", operation=OP)
    err, text = await _call(client, h, "builder_delete_service", id=created["id"])
    assert err
    assert "trybie przewodnika" in text


async def test_delete_cycle_in_reverse_order(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    svc = await _ok(client, h, "builder_create_service", name="Kursy", base_url="https://a.test")
    await _ok(client, h, "builder_add_operation", service_id=svc["id"], name="rates", operation=OP)
    skill = await _ok(
        client,
        h,
        "builder_create_skill",
        name="Pobierz",
        instructions="Pobierz kursy",
        tools=[{"service_id": svc["id"], "operation": "rates"}],
    )
    agent = await _ok(
        client, h, "builder_create_agent", spec=_agent_spec("Analityk", [skill["id"]])
    )
    await _ok(
        client,
        h,
        "builder_update_agent",
        id=agent["id"],
        spec=_agent_spec("Analityk 2", [skill["id"]]),
    )
    process = await _ok(
        client,
        h,
        "builder_create_process",
        spec={
            "name": "Kursy",
            "pools": [{"id": "p1", "name": "A", "agent_id": agent["id"]}],
            "steps": [
                {"id": "t1", "pool": "p1", "kind": "task", "title": "Pobierz", "instructions": "x"},
                {"id": "end", "pool": "p1", "kind": "end", "title": "Koniec"},
            ],
            "edges": [{"id": "e1", "source": "t1", "target": "end"}],
            "start": "t1",
        },
    )
    items = await _items(client, h)
    assert [i["type"] for i in items] == ["service", "skill", "agent", "process"]
    assert [i["title"] for i in items] == ["Kursy", "Pobierz", "Analityk", "Kursy"]

    # zależności blokują usunięcie, odpowiedź wskazuje kto używa
    for tool, item in (
        ("builder_delete_agent", agent),
        ("builder_delete_skill", skill),
        ("builder_delete_service", svc),
    ):
        err, text = await _call(client, h, tool, id=item["id"])
        assert err, tool
        assert "używ" in text
    err, text = await _call(client, h, "builder_delete_agent", id=agent["id"])
    assert "Kursy" in text

    for tool, item in (
        ("builder_delete_process", process),
        ("builder_delete_agent", agent),
        ("builder_delete_skill", skill),
        ("builder_delete_service", svc),
    ):
        done = await _ok(client, h, tool, id=item["id"])
        assert done["deleted"] is True
    assert await _items(client, h) == []

    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(builder.BuilderSessionItem)))
        assert len(rows) == 4
        assert all(r.deleted_at is not None for r in rows)
        actions = {a.action for a in await s.scalars(select(audit.AuditLog))}
    assert {
        "builder.service.delete",
        "builder.agent.delete",
        "builder.process.delete",
        "builder.skill.delete",
    } <= actions

    again = await _ok(client, h, "builder_create_service", name="Kursy", base_url="https://a.test")
    assert [i["id"] for i in await _items(client, h)] == [again["id"]]


async def test_delete_operation_and_foreign_delete(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    svc = await _ok(client, h, "builder_create_service", name="Kursy", base_url="https://a.test")
    await _ok(client, h, "builder_add_operation", service_id=svc["id"], name="rates", operation=OP)
    out = await _ok(client, h, "builder_delete_operation", service_id=svc["id"], name="rates")
    assert out["type"] == "operation"
    assert [i["id"] for i in await _items(client, h)] == [svc["id"]]
    # operacji z poczekalnią agent nie usuwa, bo mógłby ją potem dodać bez poczekalni
    held = {"method": "POST", "path": "/pay", "effect_class": "irreversible", "hold_minutes": 5}
    await _ok(client, h, "builder_add_operation", service_id=svc["id"], name="pay", operation=held)
    err, text = await _call(client, h, "builder_delete_operation", service_id=svc["id"], name="pay")
    assert err and "poczekalni" in text, text
    foreign = await _manual_service(container, "Cudza")
    err, text = await _call(client, h, "builder_delete_service", id=foreign)
    assert err
    assert "nie powstał w tej rozmowie" in text


async def test_objects_records_pages_cycle(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    obj = await _ok(
        client,
        h,
        "builder_create_object",
        spec={"name": "Kursy", "fields": [{"label": "Waluta", "type": "text"}]},
    )
    await _ok(client, h, "builder_publish_object", id=obj["id"])
    rec = await _ok(client, h, "builder_save_record", id=obj["id"], data={"waluta": "EUR"})
    page = await _ok(
        client,
        h,
        "builder_create_page",
        spec={
            "name": "Kursy",
            "components": [{"id": "c1", "type": "table", "title": "T", "object_id": obj["id"]}],
        },
    )
    types = [i["type"] for i in await _items(client, h)]
    assert types == ["object", "record", "page"]
    err, text = await _call(client, h, "builder_delete_object", id=obj["id"])
    assert err
    assert "Kursy" in text
    await _ok(client, h, "builder_delete_record", id=obj["id"], record_id=rec["id"])
    await _ok(client, h, "builder_delete_page", id=page["id"])
    await _ok(client, h, "builder_delete_object", id=obj["id"])
    assert await _items(client, h) == []


async def test_form_template_cycle(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    form = {"sections": [{"fields": [{"label": "Klient", "type": "text"}]}]}
    made = await _ok(
        client,
        h,
        "builder_create_form_template",
        spec={"name": "Zakup", "form": form, "values": {"klient": "Atrapa"}},
    )
    assert made["link"] == f"/forms/{made['id']}"
    assert [i["type"] for i in await _items(client, h)] == ["form_template"]
    listed = await _ok(client, h, "builder_list_form_templates")
    assert listed["items"][0]["filled"] == 1
    await _ok(client, h, "builder_delete_form_template", id=made["id"])
    assert await _items(client, h) == []


async def test_guide_tools_create_update_and_list(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    agent = await _ok(
        client,
        h,
        "builder_create_agent",
        spec={"name": "Pomocnik", "role": "Asystent", "goal": "x"},
    )
    spec = {
        "name": "Start",
        "steps": [
            {"kind": "create", "title": "Utwórz agenta", "menu": "agents"},
            {
                "kind": "talk",
                "title": "Zapytaj",
                "agent_id": agent["id"],
                "prompt": "Opisz [temat]",
            },
        ],
    }
    made = await _ok(client, h, "builder_create_guide", spec=spec)
    assert made["link"] == f"/guides/{made['id']}" and made["steps"] == 2
    schema = await _ok(client, h, "builder_get_schema", kind="guide")
    assert schema["example"]["steps"][0]["kind"] == "create"
    spec["steps"].pop()
    await _ok(client, h, "builder_update_guide", id=made["id"], spec=spec)
    got = await _ok(client, h, "builder_get_guide", id=made["id"])
    assert [s["kind"] for s in got["steps"]] == ["create"]
    listed = await _ok(client, h, "builder_list_guides")
    assert listed["total"] == 1


async def test_write_quota_still_applies(client, container):
    await client.get("/api/agents")
    h, _ = await _run(container)
    last = ""
    for i in range(MAX_WRITES_PER_RUN + 1):
        err, last = await _call(
            client, h, "builder_create_service", name=f"S{i}", base_url="https://a.test"
        )
        if err:
            break
    assert err
    assert "Limit" in last
    assert len(await _items(client, h)) == MAX_WRITES_PER_RUN


async def test_guide_prompt_only_for_guide_in_conversation(container):
    await client_boot(container)
    _, run_in_chat = await _run(container)
    _, run_plain = await _run(container, conversation=False)
    async with container.db.sessionmaker() as s:
        assert builder.GUIDE_PROMPT in await builder.guide_prompt_for(s, GUIDE_SPEC, run_in_chat)
        assert await builder.guide_prompt_for(s, GUIDE_SPEC, run_plain) == ""
        part = agents.ResolvedAgentSpec(name="Część", builder=["agents"])
        assert await builder.guide_prompt_for(s, part, run_in_chat) == ""
        assert (
            await builder.guide_prompt_for(s, agents.ResolvedAgentSpec(name="Zz"), run_in_chat)
            == ""
        )


async def client_boot(container):
    async with container.db.sessionmaker() as s:
        await identity.resolve_principal(s)
        await s.commit()


def test_guide_prompt_style():
    assert "—" not in builder.GUIDE_PROMPT
    assert ";" not in builder.GUIDE_PROMPT


async def _chat_prompt(client, container, builder_scopes):
    import sys
    from pathlib import Path

    from modules.runtime import ClaudeCliRuntime

    fake = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(fake)])
    skill = await client.post(
        "/api/skills", json={"name": f"S{uuid4().hex[:8]}", "builder": builder_scopes}
    )
    assert skill.status_code == 201, skill.text
    created = await client.post(
        "/api/agents", json={"name": f"A{uuid4().hex[:8]}", "skills": [skill.json()["id"]]}
    )
    assert created.status_code == 201, created.text
    conv = (await client.post(f"/api/agents/{created.json()['id']}/conversations", json={})).json()
    sent = await client.post(f"/api/conversations/{conv['id']}/messages", json={"text": "Cześć"})
    assert sent.status_code == 201, sent.text
    await container.runs.wait(sent.json()["id"])
    path = Path(container.settings.data_dir) / "runs" / conv["id"] / ".fake_call.json"
    call = json.loads(path.read_text(encoding="utf-8"))
    return call["system_prompt"], call["argv"]


async def test_cli_prompt_contains_guide_only_for_full_scope(client, container):
    prompt, argv = await _chat_prompt(client, container, ALL)
    assert "Tryb przewodnika po rozwiązaniach w XBPM" in prompt
    assert any("builder_session_list" in a for a in argv)
    prompt, _ = await _chat_prompt(client, container, ["agents"])
    assert "Tryb przewodnika" not in prompt


async def test_builder_items_api_for_conversation_owner(client, container):
    await client.get("/api/agents")
    h, run_id = await _run(container)
    created = await _ok(
        client, h, "builder_create_service", name="Kursy", base_url="https://a.test"
    )
    async with container.db.sessionmaker() as s:
        conv_id = await builder.conversation_for_run(s, run_id)
    r = await client.get(f"/api/conversations/{conv_id}/builder-items")
    assert r.status_code == 200
    assert [(i["type"], i["id"], i["link"]) for i in r.json()["items"]] == [
        ("service", created["id"], created["link"])
    ]
    await _ok(client, h, "builder_delete_service", id=created["id"])
    assert (await client.get(f"/api/conversations/{conv_id}/builder-items")).json()["items"] == []
    assert (await client.get("/api/conversations/nie-ma/builder-items")).status_code == 404


async def test_knowledge_relation_is_deleted_only_from_own_source(client, container):
    h, _ = await _run(container)
    own = await _ok(client, h, "builder_create_knowledge", kind="text", title="Docs", value="x")
    saved = await _ok(
        client, h, "builder_save_knowledge_relation", id=own["id"], kind="issue", value="DEMO-3"
    )
    await _ok(
        client,
        h,
        "builder_delete_knowledge_relation",
        id=own["id"],
        relation_id=saved["relation_id"],
    )
    listed = await _ok(client, h, "builder_list_knowledge_relations", id=own["id"])
    assert listed["total"] == 0
    other = await client.post(
        "/api/knowledge", json={"kind": "text", "title": "Cudze", "value": "y"}
    )
    err, text = await _call(
        client,
        h,
        "builder_save_knowledge_relation",
        id=other.json()["id"],
        kind="issue",
        value="DEMO-4",
    )
    assert err, text
