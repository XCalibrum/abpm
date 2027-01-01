# SPDX-License-Identifier: LicenseRef-ABPM
"""Szukanie fragmentu tekstu w tytułach i wynikach kroków, z indeksem trójek znaków.

PostgreSQL: indeksy GIN ``pg_trgm`` przyspieszają zwykłe ``LIKE``, więc zapytanie się nie zmienia. SQLite: tabela
FTS5 ``trigram`` bez kopii tekstu, którą utrzymują wyzwalacze bazy (łapią też kasowanie kaskadowe). Obie rzeczy
zakłada migracja 0123. Bez nich (stary SQLite, brak rozszerzenia, baza z ``create_all``) wynik jest ten sam,
tylko liczony przeglądem kroków.
"""

from __future__ import annotations

import sqlite3
from typing import Any, NamedTuple

from sqlalchemy import ColumnElement, column, func, or_, select, text, union
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import folded
from modules.engine.models import ProcessRun, StepRun


class _Index(NamedTuple):
    """Indeks FTS5 jednej tabeli: ``fts`` bez kopii tekstu i ``fts_map`` (numer dokumentu, wiersz, przebieg)."""

    fts: str
    source: str
    run_id: str
    columns: tuple[str, ...]


STEPS = _Index("process_step_search", "process_step_runs", "run_id", ("title", "output"))
RUNS = _Index("process_run_search", "process_runs", "id", ("name", "input", "summary", "error"))
INDEXES = (STEPS, RUNS)
PG_INDEXES = (
    ("ix_step_search_title", "process_step_runs", "lower(title)"),
    ("ix_step_search_output", "process_step_runs", "lower(output)"),
    ("ix_run_search_name", "process_runs", "lower(name)"),
    ("ix_run_search_input", "process_runs", "lower(input)"),
    ("ix_run_search_summary", "process_runs", "lower(summary)"),
    ("ix_run_search_error", "process_runs", "lower(coalesce(error, ''))"),
)
#: FTS5 bez treści z kasowaniem (``contentless_delete``) jest od tej wersji SQLite
MIN_SQLITE = (3, 43, 0)
#: trójka znaków to najkrótsza fraza, którą indeks umie znaleźć
MIN_TERM = 3
#: fraza trafiająca w więcej wierszy jest pospolita: zebranie wszystkich trafień kosztuje więcej niż przegląd,
#: który kończy się na pierwszym pasującym kroku przebiegu
COMMON = 5000


def _triggers(ix: _Index) -> tuple[str, str, str]:
    return f"{ix.fts}_insert", f"{ix.fts}_delete", f"{ix.fts}_update"


def _sqlite_ddl(ix: _Index) -> tuple[str, ...]:
    fts, table, names = ix.fts, f"{ix.fts}_map", ", ".join(ix.columns)
    insert, delete, update = _triggers(ix)
    remove = f"DELETE FROM {fts} WHERE rowid = (SELECT docid FROM {table} WHERE row_id = old.id);"  # noqa: S608
    add = (
        f"INSERT INTO {fts}(rowid, {names}) VALUES ((SELECT docid FROM {table} WHERE row_id = new.id), "  # noqa: S608
        + ", ".join(f"new.{c}" for c in ix.columns)
        + ");"
    )
    changed = " OR ".join(f"old.{c} IS NOT new.{c}" for c in ix.columns)
    return (
        f"CREATE TABLE {table} (docid INTEGER PRIMARY KEY, row_id VARCHAR(36) NOT NULL UNIQUE, "
        "run_id VARCHAR(36) NOT NULL)",
        f"CREATE VIRTUAL TABLE {fts} USING fts5({names}, content='', contentless_delete=1, "
        "tokenize='trigram')",
        f"CREATE TRIGGER {insert} AFTER INSERT ON {ix.source} BEGIN "  # noqa: S608
        f"INSERT INTO {table}(row_id, run_id) VALUES (new.id, new.{ix.run_id}); {add} END",
        f"CREATE TRIGGER {delete} AFTER DELETE ON {ix.source} BEGIN "  # noqa: S608
        f"{remove} DELETE FROM {table} WHERE row_id = old.id; END",
        f"CREATE TRIGGER {update} AFTER UPDATE OF {names} ON {ix.source} WHEN {changed} "
        f"BEGIN {remove} {add} END",
        f"INSERT INTO {table}(row_id, run_id) SELECT id, {ix.run_id} FROM {ix.source}",  # noqa: S608
        f"INSERT INTO {fts}(rowid, {names}) SELECT m.docid, "  # noqa: S608
        + ", ".join(f"s.{c}" for c in ix.columns)
        + f" FROM {table} m JOIN {ix.source} s ON s.id = m.row_id",
    )


def pg_index_ddl() -> list[str]:
    """Indeksy szukania w PostgreSQL jako polecenia SQL (skrypt zakładający bazę)."""
    return [
        f"CREATE INDEX {name} ON {table} USING gin (({expression}) gin_trgm_ops)"
        for name, table, expression in PG_INDEXES
    ]


def install(conn: Connection) -> None:
    """Zakłada indeksy i obejmuje nimi istniejące przebiegi i kroki (migracja 0123)."""
    if conn.dialect.name == "sqlite":
        if sqlite3.sqlite_version_info < MIN_SQLITE:
            return
        for ix in INDEXES:
            for statement in _sqlite_ddl(ix):
                conn.execute(text(statement))
    elif conn.dialect.name == "postgresql":
        available = conn.scalar(
            text("SELECT 1 FROM pg_available_extensions WHERE name = 'pg_trgm'")
        )
        if not available:
            return
        # bez prawa do założenia rozszerzenia migracja ma przejść (szukanie działa przeglądem)
        point = conn.begin_nested()
        try:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        except Exception:
            point.rollback()
            return
        point.commit()
        for statement in pg_index_ddl():
            conn.execute(text(statement))


def remove(conn: Connection) -> None:
    if conn.dialect.name == "sqlite":
        for ix in INDEXES:
            for trigger in _triggers(ix):
                conn.execute(text(f"DROP TRIGGER IF EXISTS {trigger}"))
            conn.execute(text(f"DROP TABLE IF EXISTS {ix.fts}"))
            conn.execute(text(f"DROP TABLE IF EXISTS {ix.fts}_map"))
    elif conn.dialect.name == "postgresql":
        for name, _table, _expression in PG_INDEXES:
            conn.execute(text(f"DROP INDEX IF EXISTS {name}"))


async def indexed(s: AsyncSession) -> bool:
    """Czy SQLite ma komplet: tabele i wszystkie wyzwalacze. Przebudowa tabeli (np. migracja w trybie batch) gubi
    wyzwalacze, a wtedy indeks byłby nieaktualny i nie wolno go używać."""
    if s.get_bind().dialect.name != "sqlite":
        return False
    names = [n for ix in INDEXES for n in (ix.fts, *_triggers(ix))]
    listed = ", ".join(f"'{n}'" for n in names)
    found = await s.scalar(text(f"SELECT count(*) FROM sqlite_master WHERE name IN ({listed})"))  # noqa: S608
    return bool(found == len(names))


def _quoted(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


async def _rare_in_postgres(s: AsyncSession, term: str) -> bool:
    """Liczy najwyżej ``COMMON + 1`` trafień: rzadka fraza idzie po indeksie, pospolita kończy się szybko."""
    for model, where in ((ProcessRun, or_(*_run_fields(term))), (StepRun, _step_fields(term))):
        some = select(model.id).where(where).limit(COMMON + 1).subquery()
        if (await s.scalar(select(func.count()).select_from(some)) or 0) > COMMON:
            return False
    return True


async def _rare(s: AsyncSession, term: str) -> bool:
    for ix in INDEXES:
        probe = text(
            f"SELECT count(*) FROM (SELECT rowid FROM {ix.fts} WHERE {ix.fts} MATCH :term "  # noqa: S608
            f"LIMIT {COMMON + 1})"
        )
        if (await s.scalar(probe, {"term": _quoted(term)}) or 0) > COMMON:
            return False
    return True


def _fts_runs(ix: _Index, term: str, n: int) -> Any:
    bound = f"{ix.fts}_{n}"
    return (
        text(
            f"SELECT m.run_id FROM {ix.fts} AS f JOIN {ix.fts}_map AS m ON m.docid = f.rowid "  # noqa: S608
            f"WHERE {ix.fts} MATCH :{bound}"
        )
        .bindparams(**{bound: _quoted(term)})
        .columns(column("run_id"))
        .subquery(f"found_{bound}")
    )


def _like(col: Any, term: str) -> ColumnElement[bool]:
    found: ColumnElement[bool] = folded(col, term).contains(term, autoescape=True)
    return found


def _run_fields(term: str) -> list[ColumnElement[bool]]:
    fields = (ProcessRun.name, ProcessRun.input, ProcessRun.summary)
    return [_like(f, term) for f in (*fields, func.coalesce(ProcessRun.error, ""))]


def _step_fields(term: str) -> ColumnElement[bool]:
    return or_(_like(StepRun.title, term), _like(StepRun.output, term))


async def term_clause(
    s: AsyncSession, term: str, n: int, *, use_index: bool
) -> tuple[ColumnElement[bool], bool]:
    """Warunek „przebieg zawiera ``term``” (małe litery): nazwa, dane wejściowe, streszczenie, błąd, początek
    identyfikatora albo tytuł i wynik kroku. ``n`` numeruje frazę, ``use_index`` to wynik ``indexed``. Drugi element:
    ``True``, gdy w SQLite warunek jest listą identyfikatorów z indeksu (baza ma iść od niej, nie od listy
    przebiegów, czego sam planista nie wie)."""
    by_id = ProcessRun.id.startswith(term, autoescape=True)
    dialect = s.get_bind().dialect.name
    if len(term) >= MIN_TERM:
        parts: list[Any] = []
        if use_index and await _rare(s, term):
            parts = [select(_fts_runs(ix, term, n).c.run_id) for ix in (RUNS, STEPS)]
        elif dialect == "postgresql" and await _rare_in_postgres(s, term):
            # osobne gałęzie, żeby każda mogła iść po swoim indeksie ``pg_trgm``
            parts = [select(ProcessRun.id).where(f) for f in _run_fields(term)]
            parts.append(select(StepRun.run_id).where(_step_fields(term)))
        if parts:
            parts.append(select(ProcessRun.id).where(by_id))
            return ProcessRun.id.in_(union(*parts)), dialect == "sqlite"
    in_steps = (
        select(StepRun.id).where(StepRun.run_id == ProcessRun.id, _step_fields(term)).exists()
    )
    return or_(*_run_fields(term), by_id, in_steps), False
