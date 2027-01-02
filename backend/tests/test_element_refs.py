# SPDX-License-Identifier: LicenseRef-ABPM
"""Wskazane elementy XBPM w zadaniu procesu: wybór, opis w poleceniu i odczyt narzędziem ``element_read``."""

from __future__ import annotations

from sqlalchemy import select

from app import element_refs
from modules import mcp_gateway
from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
    agent_reply,  # noqa: F401
)
from modules.runtime import AgentRun


async def _page(client, name: str = "Raport tygodniowy") -> str:
    r = await client.post("/api/pages", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _with_refs(client, refs: list[dict]) -> str:
    agent = await _agent(client, "Czytelnik")
    return await _process(
        client,
        {
            "name": "Wskazane",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("krok", refs=refs), _end()],
            "edges": [_edge(1, "krok", "end")],
            "start": "krok",
        },
    )


async def test_choices_search_by_kind(client):
    page = await _page(client)
    await _page(client, "Inna")

    found = (await client.get("/api/process-elements?kind=page&q=tygod")).json()
    assert found == {"items": [{"id": page, "name": "Raport tygodniowy"}], "total": 1}
    for kind in ("object", "form", "process"):
        assert (await client.get(f"/api/process-elements?kind={kind}")).status_code == 200
    assert (await client.get("/api/process-elements?kind=user")).status_code == 422


async def test_step_gets_prompt_and_reads_only_pointed_elements(
    client,
    container,
    agent_reply,  # noqa: F811
):
    page = await _page(client)
    other = await _page(client, "Inna")
    seen: list[str] = []

    def reply(_prompt: str) -> str:
        # plik z poleceniem systemowym znika po starcie, więc czytamy go w trakcie
        seen.append(fake.specs[-1].system_prompt_file.read_text(encoding="utf-8"))
        return "Gotowe"

    fake = agent_reply(reply)
    pid = await _with_refs(client, [{"kind": "page", "id": page, "name": "stara nazwa"}])

    run_id = await _start(client, container, pid)

    assert (await _run(client, run_id))["status"] == "succeeded"
    spec = fake.specs[0]
    assert "mcp__abpm__element_read" in spec.allowed_tools
    assert "strona „Raport tygodniowy”" in seen[0]

    read = await _read_as_step(container, run_id, {"id": page})
    assert read["spec"]["name"] == "Raport tygodniowy"
    assert "nie ma takiego elementu" in await _read_as_step(container, run_id, {"id": other})


async def _read_as_step(container, run_id: str, args: dict):
    """``element_read`` z przepustką uruchomienia agenta w tym przebiegu procesu."""
    async with container.db.sessionmaker() as s:
        agent_run = await s.scalar(select(AgentRun).where(AgentRun.context_ref == run_id))
        assert agent_run is not None
    grant = mcp_gateway.Grant(
        id="g",
        run_id=agent_run.id,
        agent_id=agent_run.agent_id,
        user_id=agent_run.owner_id,
        tools=frozenset(),
        builtins=frozenset({element_refs.TOOL}),
    )
    tool = element_refs.builtins(container.db.sessionmaker)[element_refs.TOOL]
    return await tool.handler(grant, args)


async def test_object_records_are_read_with_confidential_fields_masked(
    client,
    container,
    agent_reply,  # noqa: F811
):
    r = await client.post(
        "/api/objects",
        json={
            "name": "Klienci",
            "fields": [
                {"key": "nazwa", "label": "Nazwa", "type": "text"},
                {"key": "haslo", "label": "Hasło", "type": "text", "confidential": True},
            ],
        },
    )
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    made = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa": "Alfa", "haslo": "tajne"}}
    )
    assert made.status_code == 201, made.text
    agent_reply(lambda p: "Gotowe")
    pid = await _with_refs(client, [{"kind": "object", "id": oid, "name": "Klienci"}])

    run_id = await _start(client, container, pid)

    read = await _read_as_step(container, run_id, {"id": oid})
    assert read["total"] == 1
    assert read["items"][0]["data"] == {"Nazwa": "Alfa", "Hasło": "[POUFNE]"}


async def test_step_without_refs_has_no_tool(client, container, agent_reply):  # noqa: F811
    fake = agent_reply(lambda p: "Gotowe")

    await _start(client, container, await _with_refs(client, []))

    assert "mcp__abpm__element_read" not in fake.specs[0].allowed_tools
