# SPDX-License-Identifier: LicenseRef-ABPM
"""Baza danych aplikacji: sprawdzenie celu, przeniesienie danych, przełączenie bez restartu i powrót.

SQLite zawsze, PostgreSQL z ``ABPM_TEST_PG_URL`` (testy zakładają na tym serwerze własną bazę ``xbpm_move_test``).
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import make_url, select, text

from app import database_move
from app.core import db_target, maintenance
from app.core.db import Base, create_engine, utcnow
from app.database_check import init_script, inspect_target, upgrade
from app.database_copy import copy_all, lock_source, problems, tables, target_engine
from modules import audit
from modules.identity import Role

PG_URL = os.environ.get("ABPM_TEST_PG_URL")
pytestmark = pytest.mark.skipif(
    bool(PG_URL) and os.environ.get("ABPM_TEST_MOVE") != "1",
    reason="źródłem jest tu SQLite, na PostgreSQL uruchamiaj z ABPM_TEST_MOVE=1",
)
NAME = "xbpm_move_test"


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(database_move, "GRACE_SECONDS", 0.05)
    monkeypatch.setattr(database_move, "WATCH_SECONDS", 0.05)
    yield
    maintenance.freeze(False)


def _sqlite(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path.as_posix()}"


@pytest.fixture
def settings(tmp_path: Path):
    from app.core.config import Settings

    return Settings(
        _env_file=None,
        env="test",
        database_url=_sqlite(tmp_path / "app.db"),
        data_dir=str(tmp_path / "var"),
    )


@pytest.fixture
def old_db(settings) -> str:
    """Prawdziwy schemat z migracji (fixture ``container`` kopiuje szablon bez ``alembic_version``)."""
    upgrade(settings.database_url)
    return settings.database_url


async def _pg_drop() -> None:
    assert PG_URL
    engine = create_engine(
        make_url(PG_URL).set(database="postgres").render_as_string(hide_password=False)
    )
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(text(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)"))
    await engine.dispose()


async def _everything(url: str) -> dict[str, list[Any]]:
    engine = create_engine(url)
    out = {}
    async with engine.connect() as conn:
        for t in tables():
            rows = (await conn.execute(select(t))).all()
            out[t.name] = sorted(repr(tuple(r)) for r in rows)
    await engine.dispose()
    return out


async def _run(client, body: dict[str, Any], expected: str = "done") -> dict[str, Any]:
    r = await client.post("/api/database/move", json=body)
    assert r.status_code == 202, r.text
    for _ in range(600):
        await asyncio.sleep(0.05)
        found = (await client.get("/api/database/move")).json()
        if found["state"] != "running":
            break
    assert found["state"] == expected, found
    return found


async def _fill(client) -> str:
    cred = await client.post(
        "/api/credentials",
        json={"name": "Baza", "kind": "basic", "secret": {"username": "u", "password": "p"}},
    )
    assert cred.status_code in (200, 201), cred.text
    made = await client.post(
        "/api/objects",
        json={"name": "Miasta", "fields": [{"key": "nazwa", "label": "Nazwa", "type": "text"}]},
    )
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


async def test_moves_everything_switches_live_and_can_go_back(old_db, client, container, settings):
    obj = await _fill(client)
    before = await _everything(old_db)
    body = {"kind": "sqlite", "database": "nowa.db"}
    found = (await client.post("/api/database/check", json=body)).json()
    assert (found["state"], found["problems"]) == ("missing", [])
    done = await _run(client, body)
    assert done["rows"] == sum(len(v) for v in before.values()) and done["orphans"] == {}

    now = (await client.get("/api/database")).json()
    assert now["current"]["database"].endswith("nowa.db") and now["chosen"]
    assert now["previous"]["database"].endswith("app.db")
    # dane te same co do znaku, poza śladem przeniesienia zapisanym już w nowej bazie
    after = await _everything(container.db.url)
    assert {k: v for k, v in after.items() if k != "audit_logs"} == {
        k: v for k, v in before.items() if k != "audit_logs"
    }
    assert len(after["audit_logs"]) == len(before["audit_logs"]) + 1
    # ten sam proces pracuje dalej na nowej bazie, a stara się nie zmienia
    assert (await client.get(f"/api/objects/{obj}")).status_code == 200
    r = await client.post("/api/objects", json={"name": "Nowy", "fields": []})
    assert r.status_code in (200, 201, 422)
    assert await _everything(old_db) == before
    # następny start też wybiera nową bazę, a ręczna zmiana zmiennej środowiska ma pierwszeństwo
    assert db_target.effective_url(settings) == container.db.url
    other = settings.model_copy(update={"database_url": "sqlite+aiosqlite:///inna.db"})
    assert db_target.effective_url(other) == "sqlite+aiosqlite:///inna.db"

    await _run(client, {"kind": "previous", "mode": "switch"})
    assert container.db.url == old_db


async def test_target_with_data_needs_its_name(old_db, client, container):
    await _fill(client)
    await _run(client, {"kind": "sqlite", "database": "nowa.db"})
    back = {"kind": "previous", "mode": "move"}
    found = (await client.post("/api/database/check", json=back)).json()
    assert found["state"] == "xbpm" and found["contents"]["audit"] > 0
    r = await client.post("/api/database/move", json=back)
    assert r.status_code == 409 and r.json()["error"]["code"] == "database.confirm"
    await _run(client, back | {"confirm": "app.db"})
    async with container.db.sessionmaker() as s:
        actions = list(await s.scalars(select(audit.AuditLog.action)))
    assert actions.count("database.move") == 2


async def test_foreign_and_same_database_are_refused(old_db, client, settings):
    Path(settings.data_dir).mkdir(exist_ok=True)  # noqa: ASYNC240
    engine = create_engine(_sqlite(Path(settings.data_dir) / "obca.db"))
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE faktury (id INTEGER)"))
    await engine.dispose()
    r = await client.post("/api/database/move", json={"kind": "sqlite", "database": "obca.db"})
    assert r.json()["error"]["code"] == "database.foreign"
    assert (await inspect_target(old_db, old_db))["state"] == "current"
    for name in ("../x.db", "a/b.db", "baza", ""):
        r = await client.post("/api/database/check", json={"kind": "sqlite", "database": name})
        assert r.status_code == 422
    r = await client.post("/api/database/check", json={"kind": "previous"})
    assert r.json()["error"]["code"] == "database.no_previous"


async def test_failed_copy_leaves_application_on_old_database(
    old_db, client, container, settings, monkeypatch
):
    await _fill(client)

    async def broken(*_a: Any, **_k: Any) -> None:
        assert maintenance.frozen()
        r = await client.post("/api/objects", json={"name": "W trakcie", "fields": []})
        assert r.status_code == 503 and r.json()["error"]["code"] == "database.moving"
        assert (await client.get("/api/objects")).status_code == 200
        raise RuntimeError("awaria")

    monkeypatch.setattr(database_move, "copy_all", broken)
    found = await _run(client, {"kind": "sqlite", "database": "nowa.db"}, expected="failed")
    assert "awaria" not in found["error"]
    assert container.db.url == old_db and db_target.load(settings) is None
    assert not maintenance.frozen()
    assert (await client.post("/api/objects", json={"name": "Po", "fields": []})).status_code != 503


async def test_running_work_is_awaited_and_waiting_can_be_cancelled(
    old_db, client, container, monkeypatch
):
    async def busy(_engine: Any) -> int:
        return 2

    monkeypatch.setattr(database_move, "_busy_runs", busy)
    r = await client.post("/api/database/move", json={"kind": "sqlite", "database": "nowa.db"})
    assert r.status_code == 202
    again = await client.post("/api/database/move", json={"kind": "sqlite", "database": "b.db"})
    assert again.status_code == 409
    for _ in range(200):
        await asyncio.sleep(0.05)
        found = (await client.get("/api/database/move")).json()
        if found["stage"] == "wait" and found["waiting_runs"] == 2:
            break
    assert found["waiting_runs"] == 2
    assert (await client.delete("/api/database/move")).status_code == 204
    for _ in range(100):
        await asyncio.sleep(0.05)
        found = (await client.get("/api/database/move")).json()
        if found["state"] != "running":
            break
    assert found["state"] == "cancelled" and container.db.url == old_db


async def test_late_write_to_retired_database_fails_instead_of_vanishing(
    old_db, container, tmp_path
):
    new = _sqlite(tmp_path / "nowa.db")
    await asyncio.to_thread(upgrade, new)
    async with container.db.sessionmaker() as s:
        audit.record(s, action="x", actor_type="system")
        await s.flush()
        await container.db.swap(new)
        with pytest.raises(Exception, match="przełączona"):
            await s.commit()
        await s.rollback()
    async with container.db.sessionmaker() as s:
        audit.record(s, action="y", actor_type="system")
        await s.commit()
        assert list(await s.scalars(select(audit.AuditLog.action))) == ["y"]


async def test_another_node_follows_the_switch(old_db, client, container, settings, tmp_path):
    """Inny węzeł klastra zapisał wybór: ten przechodzi na nową bazę sam."""
    new = _sqlite(tmp_path / "inna.db")
    await asyncio.to_thread(upgrade, new)
    db_target.save(settings, new, old_db)
    for _ in range(100):
        await asyncio.sleep(0.05)
        if container.db.url == new:
            break
    assert container.db.url == new


async def test_only_administrator(client, monkeypatch):
    from app.api import database as api
    from modules.identity import Principal

    with pytest.raises(Exception, match="administrator"):
        await api.admin(
            Principal("u", "u", "U", permissions=frozenset({"settings.manage", "server.execute"}))
        )
    p = Principal("a", "a", "A", roles=frozenset({Role.ADMINISTRATOR.value}))
    assert await api.admin(p) is p


def test_choice_file_is_sealed_and_broken_file_stops_start(settings):
    from app.core import crypto

    crypto.configure(settings.resolved_secret_key())
    db_target.save(settings, "postgresql+asyncpg://u:tajne-haslo@h:5432/b", settings.database_url)
    raw = db_target.path_of(settings).read_text(encoding="utf-8")
    assert "tajne-haslo" not in raw and json.loads(raw)["kind"] == "postgresql"
    assert "tajne" not in str(db_target.describe(db_target.effective_url(settings)))
    db_target.path_of(settings).write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="ABPM_DATABASE_URL"):
        db_target.effective_url(settings)


async def test_orphans_from_old_sqlite_are_dropped(old_db, tmp_path):
    source = target_engine(old_db)  # bez pilnowania kluczy, jak w dawnych migracjach
    async with source.begin() as conn:
        now = utcnow()
        await conn.execute(
            Base.metadata.tables["auth_sessions"]
            .insert()
            .values(token_digest="d", user_id="nie-ma", expires_at=now, created_at=now)
        )
    new = _sqlite(tmp_path / "nowa.db")
    await asyncio.to_thread(upgrade, new)
    target = target_engine(new)
    async with source.connect() as old, target.begin() as conn:
        await lock_source(old)
        report = await copy_all(old, conn)
        await old.rollback()
    assert report.orphans == {"auth_sessions": 1}
    await source.dispose()
    await target.dispose()


async def test_values_postgres_would_reject_are_reported(old_db):
    engine = create_engine(old_db)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO node_leases(name, node_id, until) VALUES (:n, 'w', '2027-01-01 00:00:00')"
            ),
            {"n": "x" * 50},
        )
    async with engine.connect() as conn:
        assert await problems(conn, "postgresql") == ["node_leases.name: 1"]
        assert await problems(conn, "sqlite") == []
    await engine.dispose()


def test_init_script_has_every_table_and_revision():
    script = init_script()
    assert all(f"CREATE TABLE {t.name} " in script for t in tables())
    assert "INSERT INTO alembic_version" in script and "gin_trgm_ops" in script


@pytest.mark.skipif(not PG_URL, reason="wymaga ABPM_TEST_PG_URL")
async def test_sqlite_to_postgres_and_back(old_db, client, container, tmp_path, monkeypatch):
    await _pg_drop()
    await _fill(client)
    async with container.db.sessionmaker() as s:
        audit.record(s, action="nul", actor_type="system", data={"a": None, "b": ["ż", 1.5]})
        await s.commit()
    before = await _everything(old_db)
    assert PG_URL
    target = make_url(PG_URL).set(database=NAME).render_as_string(hide_password=False)

    async def url(*_a: Any) -> str:
        return target

    from app.api import database as api

    monkeypatch.setattr(api, "target_url", url)
    body = {"kind": "postgresql", "host": "x", "database": NAME}
    found = (await client.post("/api/database/check", json=body)).json()
    assert (found["state"], found["can_create"], found["problems"]) == ("missing", True, [])
    await _run(client, body)
    after = await _everything(target)
    assert {k: v for k, v in after.items() if k != "audit_logs"} == {
        k: v for k, v in before.items() if k != "audit_logs"
    }
    now = (await client.get("/api/database")).json()
    assert now["current"]["kind"] == "postgresql" and now["version"].startswith("PostgreSQL")
    assert (await inspect_target(target, target))["state"] == "current"
    async with container.db.sessionmaker() as s:
        broken = await s.scalar(
            text("SELECT count(*) FROM pg_constraint WHERE contype = 'f' AND NOT convalidated")
        )
        keys = await s.scalar(text("SELECT count(*) FROM pg_constraint WHERE contype = 'f'"))
    assert broken == 0 and keys > 50
    # powrót z PostgreSQL do nowego pliku
    monkeypatch.undo()
    monkeypatch.setattr(database_move, "GRACE_SECONDS", 0.05)
    await _run(client, {"kind": "sqlite", "database": "powrot.db"})
    assert container.db.url.endswith("powrot.db")
    back = await _everything(container.db.url)
    assert {k: v for k, v in back.items() if k != "audit_logs"} == {
        k: v for k, v in before.items() if k != "audit_logs"
    }
    await _pg_drop()


@pytest.mark.skipif(not PG_URL, reason="wymaga ABPM_TEST_PG_URL")
async def test_init_script_makes_ready_database(old_db):
    await _pg_drop()
    assert PG_URL
    target = make_url(PG_URL).set(database=NAME).render_as_string(hide_password=False)
    from app.database_check import create_database

    await create_database(target)
    engine = create_engine(target)
    async with engine.connect() as conn:
        raw = await conn.get_raw_connection()
        await raw.driver_connection.execute(init_script())
    await engine.dispose()
    found = await inspect_target(target, old_db)
    assert found["state"] == "empty" and found["problems"] == []
    await _pg_drop()


async def test_search_index_is_rebuilt(old_db):
    source = target_engine(old_db)
    async with source.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO source_chunks(id, knowledge_id, document_id, section_id, ordinal, text, model) "
                "VALUES ('c', 'k', 'd', 's', 0, :t, '')"
            ),
            {"t": "Regulamin > Zwroty\nZwrot w 14 dni"},
        )
    from modules import sources

    async with source.connect() as old:
        await old.run_sync(sources.rebuild_search)
        row = (await old.execute(text("SELECT title, text FROM source_fts"))).one()
        assert tuple(row) == ("Regulamin > Zwroty", "Zwrot w 14 dni")
    await source.dispose()
