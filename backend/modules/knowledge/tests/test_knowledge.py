# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from modules.mcp_gateway import verify
from modules.runtime import ClaudeCliRuntime

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _agent(client, **extra) -> str:
    r = await client.post("/api/agents", json={"name": "Pamiętliwy", "role": "Analityk", **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _run(client, runs, agent_id: str, prompt: str) -> dict:
    r = await client.post("/api/runs", json={"agent_id": agent_id, "prompt": prompt})
    assert r.status_code == 201, r.text
    await runs.wait(r.json()["id"])
    return (await client.get(f"/api/runs/{r.json()['id']}")).json()


def _call(container, run: dict) -> dict:
    path = Path(container.settings.data_dir) / "runs" / run["id"] / ".fake_call.json"
    return json.loads(path.read_text(encoding="utf-8"))


async def test_remembering_agent_saves_task_summary_and_gets_memory_tools(
    client, container, fake_cli
):
    agent = await _agent(client)
    run = await _run(client, fake_cli, agent, "Sprawdź UUID dla klienta")
    assert run["status"] == "succeeded"
    page = (await client.get(f"/api/agents/{agent}/memory")).json()
    assert page["total"] == 1
    item = page["items"][0]
    assert item["kind"] == "run" and item["run_id"] == run["id"]
    assert item["title"] == "Sprawdź UUID dla klienta"
    assert "Zadanie: Sprawdź UUID dla klienta" in item["text"] and "Otrzymany UUID" in item["text"]
    # narzędzia pamięci trafiły do przepustki, uprawnień CLI i promptu systemowego
    call = _call(container, run)
    argv = call["argv"]
    allowed = argv[argv.index("--allowedTools") + 1 :]
    joined = " ".join(allowed)
    assert "mcp__abpm__memory_search" in joined and "mcp__abpm__memory_save" in joined
    assert "memory_search" in call["system_prompt"]
    token = call["mcp"]["mcpServers"]["abpm"]["headers"]["Authorization"].split()[1]
    async with container.db.sessionmaker() as s:
        grant = await verify(s, token)
    assert grant is None or grant.builtins == {"memory_search", "memory_save"}


async def test_forgetful_agent_saves_nothing_and_has_no_memory_tools(client, container, fake_cli):
    agent = await _agent(client, memory_mode="forget")
    run = await _run(client, fake_cli, agent, "Zadanie bez pamięci")
    assert run["status"] == "succeeded"
    assert (await client.get(f"/api/agents/{agent}/memory")).json() == {
        "items": [],
        "total": 0,
        "next_cursor": None,
    }
    argv = _call(container, run)["argv"]
    assert "memory_search" not in " ".join(argv)


async def test_anonymize_masks_personal_data_and_secrets_before_saving(client):
    agent = await _agent(client, anonymize=True)
    r = await client.post(
        f"/api/agents/{agent}/memory",
        json={
            "text": "Klient jan@firma.pl, tel. 600 700 800, token=abcdef1234567890xyz",
            "title": "Kontakt jan@firma.pl",
        },
    )
    assert r.status_code == 201, r.text
    item = r.json()
    assert "jan@firma.pl" not in item["text"] + item["title"]
    assert "[EMAIL-1]" in item["text"] and "[TELEFON-1]" in item["text"]
    assert "abcdef1234567890xyz" not in item["text"]


async def test_search_tool_finds_relevant_entries_for_the_granted_agent_only(client, container):
    a, b = await _agent(client), await _agent(client, name="Inny agent")
    for agent, text in (
        (a, "Faktura korygująca wymaga zgody księgowej"),
        (a, "Pogoda w Gdańsku"),
        (b, "Faktura innego agenta"),
    ):
        await client.post(f"/api/agents/{agent}/memory", json={"text": text})
    tools = container.mcp_builtins
    grant = type("G", (), {"agent_id": a, "run_id": None})()
    hit = await tools["memory_search"].handler(grant, {"query": "fakturę korygującą"})
    assert "zgody księgowej" in hit and "innego agenta" not in hit and "Gdańsku" not in hit
    assert "Brak pasujących" in await tools["memory_search"].handler(grant, {"query": "rakieta"})
    saved = await tools["memory_save"].handler(
        grant, {"text": "Zawsze pytaj o NIP", "title": "NIP"}
    )
    assert saved == "Zapamiętano."
    assert (await client.get(f"/api/agents/{a}/memory?q=nip")).json()["total"] == 1


async def test_delete_and_clear_memory(client):
    agent = await _agent(client)
    ids = []
    for text in ("Pierwszy wpis", "Drugi wpis"):
        ids.append(
            (await client.post(f"/api/agents/{agent}/memory", json={"text": text})).json()["id"]
        )
    assert (await client.delete(f"/api/agents/{agent}/memory/{ids[0]}")).status_code == 204
    assert (await client.delete(f"/api/agents/{agent}/memory/{ids[0]}")).status_code == 404
    assert (await client.get(f"/api/agents/{agent}/memory")).json()["total"] == 1
    assert (await client.delete(f"/api/agents/{agent}/memory")).status_code == 204
    assert (await client.get(f"/api/agents/{agent}/memory")).json()["total"] == 0


async def _note(client, agent: str, text: str, title: str = "") -> dict:
    r = await client.post(f"/api/agents/{agent}/memory", json={"text": text, "title": title})
    assert r.status_code == 201, r.text
    return r.json()


async def _all_pages(client, agent: str, limit: int, q: str = "") -> list[list[str]]:
    pages, cursor = [], None
    while True:
        params = {"limit": limit, "q": q, **({"cursor": cursor} if cursor else {})}
        page = (await client.get(f"/api/agents/{agent}/memory", params=params)).json()
        pages.append([i["id"] for i in page["items"]])
        cursor = page["next_cursor"]
        if not cursor:
            return pages


async def test_cursor_pagination_first_middle_last_page(client):
    agent = await _agent(client)
    created = [(await _note(client, agent, f"wpis {n}"))["id"] for n in range(5)]
    pages = await _all_pages(client, agent, 2)
    assert [len(p) for p in pages] == [2, 2, 1]
    flat = [i for p in pages for i in p]
    assert sorted(flat) == sorted(created) and len(set(flat)) == 5
    assert (await client.get(f"/api/agents/{agent}/memory", params={"limit": 1000})).json()[
        "total"
    ] == 5


async def test_stable_order_for_equal_timestamps(client, container):
    from sqlalchemy import update

    from modules.knowledge import MemoryItem

    agent = await _agent(client)
    ids = [(await _note(client, agent, f"ten sam czas {n}"))["id"] for n in range(4)]
    async with container.db.sessionmaker() as s:
        same = (await s.get(MemoryItem, ids[0])).created_at
        await s.execute(update(MemoryItem).values(created_at=same))
        await s.commit()
    pages = await _all_pages(client, agent, 1)
    flat = [i for p in pages for i in p]
    assert flat == sorted(ids, reverse=True)


async def test_fts_search_after_change_and_delete(client):
    agent = await _agent(client)
    a = await _note(client, agent, "Klient prosi o fakturę korygującą", "Faktura")
    await _note(client, agent, "Zupełnie inny temat: urlopy", "Urlop")
    hits = (await client.get(f"/api/agents/{agent}/memory", params={"q": "faktury"})).json()
    assert [i["id"] for i in hits["items"]] == [a["id"]] and hits["total"] == 1
    assert (await client.delete(f"/api/agents/{agent}/memory/{a['id']}")).status_code == 204
    assert (await client.get(f"/api/agents/{agent}/memory", params={"q": "faktur"})).json()[
        "total"
    ] == 0
    assert (await client.delete(f"/api/agents/{agent}/memory")).status_code == 204
    assert (await client.get(f"/api/agents/{agent}/memory", params={"q": "urlop"})).json()[
        "items"
    ] == []


async def test_search_does_not_leak_between_agents(client, container):
    one, two = await _agent(client), await _agent(client, name="Drugi")
    await _note(client, one, "tajny kod projektu Alfa")
    async with container.db.sessionmaker() as s:
        from modules import knowledge

        assert await knowledge.search(s, two, "Alfa") == []
        assert len(await knowledge.search(s, one, "Alfa")) == 1
    assert (await client.get(f"/api/agents/{two}/memory", params={"q": "Alfa"})).json()[
        "total"
    ] == 0


async def test_fts_backfills_existing_memory_and_redacts(client, container):
    from sqlalchemy import text

    agent = await _agent(client)
    item = await _note(client, agent, "stary wpis o kontrahencie")
    async with container.db.sessionmaker() as s:  # symulacja bazy sprzed FTS
        await s.execute(text("DROP TABLE IF EXISTS memory_fts"))
        await s.commit()
    hits = (await client.get(f"/api/agents/{agent}/memory", params={"q": "kontrahent"})).json()
    assert [i["id"] for i in hits["items"]] == [item["id"]]
    secret = await _note(client, agent, "ustawienia: api_key=SUPERTAJNYKLUCZ12345 koniec")
    assert "SUPERTAJNYKLUCZ12345" not in secret["text"]


async def test_search_index_comes_back_after_a_rolled_back_transaction(client, container):
    """Pierwsze użycie indeksu w transakcji, która się nie udała, nie może zepsuć pamięci do restartu."""
    from sqlalchemy import text

    from modules.knowledge.store import SqliteFtsStore

    if container.db.engine.dialect.name != "sqlite":
        pytest.skip("indeks FTS5 jest tylko w SQLite")
    agent = await _agent(client)
    async with container.db.sessionmaker() as s:
        # zapis przed indeksem otwiera transakcję, tak jak przy dodaniu wpisu
        await s.execute(text("DELETE FROM memory_items WHERE id = 'x'"))
        await SqliteFtsStore().index(s, "x", agent, "", "wycofany wpis")
        await s.rollback()
    item = await _note(client, agent, "faktura od kontrahenta")
    hits = (await client.get(f"/api/agents/{agent}/memory", params={"q": "kontrahent"})).json()
    assert [i["id"] for i in hits["items"]] == [item["id"]]
