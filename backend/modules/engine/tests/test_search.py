# SPDX-License-Identifier: LicenseRef-ABPM
"""Szukanie w przebiegach: z indeksem trójek znaków i bez niego ten sam wynik."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import delete, text, update

from app.core.db import Database, utcnow
from modules import agents, identity
from modules.engine import history, search, service
from modules.engine.models import ProcessRun, StepRun
from modules.runtime import AgentRun


async def _user(s) -> None:
    s.add(identity.User(id="u1", username="u1", display_name="U"))
    await s.flush()


def _run(i: str, **extra) -> ProcessRun:
    values = {
        "id": i,
        "process_version": 1,
        "name": "Faktury",
        "spec": {"name": "Faktury"},
        "status": "succeeded",
        "owner_id": "u1",
        "input": "",
        "summary": "",
    }
    return ProcessRun(**(values | extra))


def _step(run: str, seq: int, output: str, title: str = "Krok", **extra) -> StepRun:
    return StepRun(
        id=f"{run}-{seq}",
        run_id=run,
        seq=seq,
        step_id="s",
        title=title,
        kind="task",
        status="done",
        output=output,
        **extra,
    )


async def _found(database: Database, query: str) -> set[str]:
    async with database.sessionmaker() as s:
        items, total = await service.list_runs(s, query=query)
    assert total == len(items)
    return {r["id"] for r in items}


async def _seed(database: Database) -> None:
    async with database.sessionmaker() as s:
        await _user(s)
        s.add_all(
            [
                _run("r1", input="Zamówienie z Łodzi", summary="pilne"),
                _run("r2", name="Umowy", error="Błąd wysyłki 50%"),
                _run("r3"),
            ]
        )
        await s.flush()
        s.add_all(
            [
                _step("r1", 0, "Sprawdzono kontrahenta ŻÓŁW sp. z o.o."),
                _step("r3", 0, "nic ciekawego", title="Weryfikacja NIP"),
                _step("r3", 1, "kwota_netto 1200"),
            ]
        )
        await s.commit()


CASES = {
    "żółw": {"r1"},
    "ŁODZI": {"r1"},
    "kontrahent": {"r1"},
    "weryfikacja nip": {"r3"},
    "kwota_netto": {"r3"},
    "50%": {"r2"},
    "umowy": {"r2"},
    "wysyłki": {"r2"},
    "z": {"r1"},
    "kontrahent pilne": {"r1"},
    "kontrahent umowy": set(),
    'sp. "o': set(),
    "r3": {"r3"},
}


@pytest.fixture(params=["index", "scan"])
async def searchable(request, db: Database):
    await _seed(db)
    if request.param == "index":  # po zasianiu, więc sprawdza też objęcie istniejących wierszy
        async with db.engine.begin() as conn:
            await conn.run_sync(search.install)
    yield db
    if request.param == "index":
        async with db.engine.begin() as conn:
            await conn.run_sync(search.remove)


async def test_finds_the_same_with_and_without_index(searchable: Database):
    for query, expected in CASES.items():
        assert await _found(searchable, query) == expected, query


async def test_common_terms_fall_back_to_scan(db: Database, monkeypatch: pytest.MonkeyPatch):
    await _seed(db)
    async with db.engine.begin() as conn:
        await conn.run_sync(search.install)
    monkeypatch.setattr(search, "COMMON", 0)
    for query, expected in CASES.items():
        assert await _found(db, query) == expected, query
    async with db.engine.begin() as conn:
        await conn.run_sync(search.remove)


async def test_index_follows_changes(searchable: Database):
    async with searchable.sessionmaker() as s:
        s.add(_step("r2", 0, "nowy wynik: hipopotam"))
        await s.commit()
    assert await _found(searchable, "hipopotam") == {"r2"}
    async with searchable.sessionmaker() as s:
        await s.execute(update(StepRun).where(StepRun.id == "r2-0").values(output="żyrafa"))
        await s.execute(update(ProcessRun).where(ProcessRun.id == "r3").values(summary="borsuk"))
        await s.commit()
    assert await _found(searchable, "hipopotam") == set()
    assert await _found(searchable, "żyrafa") == {"r2"}
    assert await _found(searchable, "borsuk") == {"r3"}
    async with searchable.sessionmaker() as s:
        await s.execute(delete(ProcessRun).where(ProcessRun.id == "r3"))  # kroki kasuje baza
        await s.commit()
    assert await _found(searchable, "borsuk") == set()
    assert await _found(searchable, "kwota_netto") == set()


async def test_lost_trigger_disables_index(db: Database):
    if db.engine.dialect.name != "sqlite":
        pytest.skip("wyzwalacze ma tylko SQLite")
    async with db.engine.begin() as conn:
        await conn.run_sync(search.install)
    async with db.sessionmaker() as s:
        assert await search.indexed(s)
        await s.execute(text(f"DROP TRIGGER {search.STEPS.fts}_insert"))
        assert not await search.indexed(s)


async def test_agent_history_filters_words_before_the_limit(db: Database):
    now = utcnow()
    async with db.sessionmaker() as s:
        await _user(s)
        s.add(_run("r1"))
        s.add(agents.Agent(id="ag", name="Agent", spec={"name": "Agent"}, owner_id="u1"))
        await s.flush()
        for i in range(520):
            s.add(
                AgentRun(
                    id=f"a{i}",
                    agent_id="ag",
                    agent_version=1,
                    status="succeeded",
                    prompt="x",
                    workdir="x",
                    session_id=f"s{i}",
                    owner_id="u1",
                    kind="process",
                )
            )
            s.add(
                _step(
                    "r1",
                    i,
                    "stara Świnka" if i == 0 else "zwykły wynik",
                    agent_run_id=f"a{i}",
                    started_at=now - timedelta(minutes=600 - i),
                )
            )
        await s.commit()
        hits = await history.search(s, agent_id="ag", user_id="u1", query="świnka", limit=5)
        assert [h["output"] for h in hits] == ["stara Świnka"]
        assert len(await history.search(s, agent_id="ag", user_id="u1", limit=5)) == 5
