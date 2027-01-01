# SPDX-License-Identifier: LicenseRef-ABPM
"""Przepisanie wszystkich danych aplikacji między bazami (SQLite i PostgreSQL, w obie strony).

Wołający trzyma na źródle blokadę zapisu (``lock_source``), a na celu jedną transakcję: albo przechodzi wszystko
i zgadza się liczba wierszy każdej tabeli, albo w bazie docelowej nie zmienia się nic.

Klucze obce celu są na czas zapisu zdjęte i zakładane od nowa na końcu, więc kolejność tabel i wiersze wskazujące
na siebie nawzajem nie mają znaczenia, a baza sama sprawdza na koniec spójność.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import (
    JSON,
    Integer,
    String,
    Table,
    Text,
    bindparam,
    cast,
    delete,
    event,
    func,
    insert,
    select,
    text,
    type_coerce,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from sqlalchemy.sql.elements import ColumnElement

import app.models  # noqa: F401  — rejestruje tabele modułów
from app.core.db import Base, create_engine
from modules import knowledge, sources

log = logging.getLogger("abpm.database")
BATCH = 500
#: tyle czeka blokada źródła na trwające zapisy
LOCK_TIMEOUT = "30s"

#: tabela, przepisane wiersze tabeli, przepisane wiersze razem
Progress = Callable[[str, int, int], Awaitable[None]]


@dataclass
class Report:
    rows: dict[str, int] = field(default_factory=dict)
    #: wiersze bez nadrzędnego (tylko ze starych baz SQLite): usunięte albo odpięte
    orphans: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.rows.values())


class CopyError(Exception):
    """Przeniesienie przerwane: komunikat dla człowieka."""


def tables() -> list[Table]:
    return sorted(Base.metadata.tables.values(), key=lambda t: t.name)


def target_engine(url: str) -> AsyncEngine:
    """Silnik do zapisu w bazie docelowej. SQLite bez pilnowania kluczy obcych (sprawdzane na końcu): przełącznik
    działa tylko poza transakcją, więc przy połączeniu."""
    engine = create_engine(url, pool_size=1, max_overflow=1)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine.sync_engine, "connect")
        def _off(dbapi_conn: Any, _: Any) -> None:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=OFF")
            cur.close()

    return engine


async def lock_source(conn: AsyncConnection) -> None:
    """Od tej chwili do końca transakcji nikt (także inny węzeł) nic w tej bazie nie zapisze. Odczyt działa."""
    if conn.dialect.name == "sqlite":
        await conn.exec_driver_sql("BEGIN IMMEDIATE")
        return
    names = ", ".join(_quoted(conn, t) for t in tables())
    await conn.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
    await conn.execute(text("SET LOCAL statement_timeout = 0"))
    await conn.execute(text("SET LOCAL idle_in_transaction_session_timeout = 0"))
    await conn.execute(text(f"LOCK TABLE {names} IN EXCLUSIVE MODE"))


def _quoted(conn: AsyncConnection, table: Table) -> str:
    return conn.dialect.identifier_preparer.format_table(table)


async def count_rows(conn: AsyncConnection) -> dict[str, int]:
    return {
        t.name: int(await conn.scalar(select(func.count()).select_from(t)) or 0) for t in tables()
    }


def _columns(table: Table, dialect: str) -> list[ColumnElement[Any]]:
    """JSON idzie jako surowy tekst: bez rozbierania i składania, a pusty SQL zostaje pustym SQL.
    Sterownik PostgreSQL rozbiera JSON sam, więc tam o tekst prosimy bazę."""

    def raw(c: Any) -> Any:
        return cast(c, Text) if dialect == "postgresql" else type_coerce(c, Text)

    return [(raw(c) if isinstance(c.type, JSON) else c).label(c.name) for c in table.columns]


def _insert(table: Table, dialect: str) -> Any:
    values: dict[str, Any] = {}
    for c in table.columns:
        if isinstance(c.type, JSON):
            raw = bindparam(f"v_{c.name}", type_=Text)
            values[c.name] = cast(raw, JSON) if dialect == "postgresql" else type_coerce(raw, Text)
        else:
            values[c.name] = bindparam(f"v_{c.name}", type_=c.type)
    return insert(table).values(values)


def _clean(table: Table) -> Callable[[Any], dict[str, Any]]:
    """SQLite nie pilnuje typów, PostgreSQL tak: liczba w kolumnie tekstowej i znak NUL nie mogą przerwać zapisu."""
    names = [c.name for c in table.columns]
    texts = {c.name for c in table.columns if isinstance(c.type, String | JSON)}

    def convert(row: Any) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name, value in zip(names, row, strict=True):
            if value is not None and name in texts:
                if isinstance(value, int | float):
                    value = str(value)
                elif not isinstance(value, str):
                    raise CopyError(f"Nieoczekiwana wartość w {table.name}.{name}.")
                if "\x00" in value:
                    value = value.replace("\x00", "")
            out[f"v_{name}"] = value
        return out

    return convert


async def problems(source: AsyncConnection, target_kind: str) -> list[str]:
    """Wartości, których PostgreSQL nie przyjmie, a SQLite przyjął: za długie teksty i za duże liczby."""
    if source.dialect.name != "sqlite" or target_kind != "postgresql":
        return []
    found: list[str] = []
    for table in tables():
        checks: list[tuple[str, ColumnElement[Any]]] = []
        for c in table.columns:
            if isinstance(c.type, String) and c.type.length:
                checks.append((c.name, func.sum(func.length(c) > c.type.length)))
            elif type(c.type) is Integer:
                checks.append((c.name, func.sum(func.abs(c) > 2**31 - 1)))
        if not checks:
            continue
        row = (await source.execute(select(*[e for _, e in checks]))).one()
        found += [
            f"{table.name}.{name}: {int(n)}" for (name, _), n in zip(checks, row, strict=True) if n
        ]
    return found


async def copy_all(
    source: AsyncConnection, target: AsyncConnection, progress: Progress | None = None
) -> Report:
    """Zastępuje zawartość tabel celu zawartością źródła. Nie zatwierdza transakcji."""
    postgres = target.dialect.name == "postgresql"
    keys = await _drop_keys(target) if postgres else []
    await _wipe(target)
    report = Report()
    done = 0
    for table in tables():
        convert, statement = _clean(table), _insert(table, target.dialect.name)
        copied = 0
        result = await source.stream(select(*_columns(table, source.dialect.name)))
        async for rows in result.partitions(BATCH):
            await target.execute(statement, [convert(r) for r in rows])
            copied += len(rows)
            done += len(rows)
            if progress is not None:
                await progress(table.name, copied, done)
        report.rows[table.name] = copied
    found = await count_rows(target)
    if wrong := [name for name, n in report.rows.items() if found[name] != n]:
        raise CopyError(f"Liczba wierszy się nie zgadza w tabelach: {', '.join(wrong)}.")
    if (
        source.dialect.name == "sqlite"
        and (await source.exec_driver_sql("PRAGMA foreign_key_check")).first()
    ):
        await _orphans(target, report)
    if postgres:
        for rel, name, definition in keys:
            await target.execute(text(f"ALTER TABLE {rel} ADD CONSTRAINT {name} {definition}"))
        await _sequences(target)
        await target.execute(text("ANALYZE"))
    else:
        await target.run_sync(knowledge.rebuild_search)
        await target.run_sync(sources.rebuild_search)
        if (await target.exec_driver_sql("PRAGMA foreign_key_check")).first():
            raise CopyError("W bazie docelowej zostały wiersze bez nadrzędnego.")
    return report


async def _drop_keys(target: AsyncConnection) -> list[tuple[str, str, str]]:
    rows = (
        await target.execute(
            text(
                "SELECT conrelid::regclass::text, quote_ident(conname), pg_get_constraintdef(oid) "
                "FROM pg_constraint WHERE contype = 'f' "
                "AND connamespace = current_schema()::regnamespace"
            )
        )
    ).all()
    out = [(r[0], r[1], r[2]) for r in rows]
    for rel, name, _ in out:
        await target.execute(text(f"ALTER TABLE {rel} DROP CONSTRAINT {name}"))
    return out


async def _wipe(target: AsyncConnection) -> None:
    if target.dialect.name == "postgresql":
        names = ", ".join(_quoted(target, t) for t in tables())
        await target.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
        await target.execute(text("SET LOCAL statement_timeout = 0"))
        await target.execute(text(f"TRUNCATE {names}"))
        return
    for table in tables():
        await target.execute(delete(table))


async def _orphans(target: AsyncConnection, report: Report) -> None:
    """To, co zrobiłby klucz obcy: odpięcie, gdy kolumna może być pusta, inaczej usunięcie. Do skutku, bo usunięty
    wiersz może osierocić następne."""
    changed = True
    while changed:
        changed = False
        for table in tables():
            for key in table.foreign_key_constraints:
                pairs = [(e.parent, e.column) for e in key.elements]
                parent = key.referred_table.alias("parent")
                missing = (
                    ~select(1)
                    .select_from(parent)
                    .where(*[parent.c[remote.name] == local for local, remote in pairs])
                    .correlate(table)
                    .exists()
                )
                where = [local.is_not(None) for local, _ in pairs]
                loose = [local for local, _ in pairs if local.nullable and not local.primary_key]
                unlink = bool(loose) and (key.ondelete or "").upper() != "CASCADE"
                statement: Any = (
                    update(table).values({loose[0].name: None}) if unlink else delete(table)
                )
                n = (await target.execute(statement.where(*where, missing))).rowcount
                if n:
                    changed = True
                    report.orphans[table.name] = report.orphans.get(table.name, 0) + n
    log.warning("Wiersze bez nadrzędnego przy przenoszeniu bazy: %s", report.orphans)


async def _sequences(target: AsyncConnection) -> None:
    """Liczniki kluczy od największej wartości, żeby następny wpis nie trafił na zajęty numer."""
    for table in tables():
        for c in table.primary_key.columns:
            if not isinstance(c.type, Integer):
                continue
            name = await target.scalar(
                text("SELECT pg_get_serial_sequence(:t, :c)"), {"t": table.name, "c": c.name}
            )
            if name:
                top = int(await target.scalar(select(func.max(c))) or 0)
                await target.execute(
                    text("SELECT setval(cast(:s AS regclass), :v, false)"),
                    {"s": name, "v": top + 1},
                )
