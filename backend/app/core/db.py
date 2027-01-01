# SPDX-License-Identifier: LicenseRef-ABPM
"""Silnik bazy danych i sesje (SQLAlchemy 2, async)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, MetaData, TypeDecorator, event
from sqlalchemy.engine import Dialect
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}  # noqa: RUF012 — API SQLAlchemy


class UTCDateTime(TypeDecorator[datetime]):
    """Zawsze zapisuje i zwraca czas w UTC (także w SQLite, które gubi strefę)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Wymagany czas ze strefą (UTC)")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def utcnow() -> datetime:
    return datetime.now(UTC)


def _lower(value: Any) -> Any:
    """Funkcja SQL ``abpm_lower`` dla SQLite (``app.core.text.ulower``)."""
    return value.lower() if isinstance(value, str) else value


async def _connect_asyncpg(*args: Any, **kwargs: Any) -> Any:
    """Połączenie z własną bazą jest jedynym gniazdem dozwolonym w bliźniaku (``app.core.world``)."""
    import asyncpg  # type: ignore[import-untyped]

    from app.core import world  # world importuje ten moduł

    with world.outside("db"):
        return await asyncpg.connect(*args, **kwargs)


def create_engine(
    url: str, *, pool_size: int = 10, max_overflow: int = 20, pool_timeout: float = 30
) -> AsyncEngine:
    pool: dict[str, Any] = {
        "pool_size": pool_size,
        "max_overflow": max_overflow,
        "pool_timeout": pool_timeout,
    }
    kwargs: dict[str, Any] = {"pool_pre_ping": True, **pool}
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"timeout": 30}}
        if ":memory:" not in url:  # baza w pamięci ma pulę jednopołączeniową — bez parametrów
            kwargs |= pool
    elif "+asyncpg" in url.split("://", 1)[0]:
        kwargs["connect_args"] = {"async_creator_fn": _connect_asyncpg}
    engine = create_async_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine.sync_engine, "connect")
        def _sqlite_pragmas(dbapi_conn: Any, _: Any) -> None:
            dbapi_conn.create_function("abpm_lower", 1, _lower, deterministic=True)
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

    return engine


async def begin_write(s: AsyncSession) -> None:
    """Otwiera transakcję zapisu przed pierwszym ``begin_nested``.

    Sterownik SQLite zaczyna transakcję dopiero przy pierwszym INSERT/UPDATE/DELETE, więc wcześniejszy
    ``SAVEPOINT`` sam staje się transakcją i jego zwolnienie zatwierdza dane. PostgreSQL tego nie ma.
    """
    conn = await s.connection()
    if conn.dialect.name != "sqlite":
        return
    raw = await conn.get_raw_connection()
    driver = raw.driver_connection
    if driver is not None and not driver.in_transaction:
        await conn.exec_driver_sql("BEGIN IMMEDIATE")


def _retire(engine: AsyncEngine) -> None:
    """Stara baza po przełączeniu: zapis, który czekał na jej blokadę, kończy się błędem zamiast zniknąć po cichu."""

    @event.listens_for(engine.sync_engine, "commit")
    def _refuse(_conn: Any) -> None:
        raise OperationalError("COMMIT", None, Exception("baza danych została przełączona"))


class Database:
    """Właściciel silnika i fabryki sesji; jeden na proces."""

    def __init__(
        self, url: str, *, pool_size: int = 10, max_overflow: int = 20, pool_timeout: float = 30
    ) -> None:
        self.url = url
        self._pool: dict[str, Any] = {
            "pool_size": pool_size,
            "max_overflow": max_overflow,
            "pool_timeout": pool_timeout,
        }
        self.engine = create_engine(url, **self._pool)
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    async def swap(self, url: str) -> None:
        """Przełącza proces na inną bazę bez restartu. Fabryka sesji zostaje ta sama (mają ją wszystkie moduły),
        więc każda następna sesja idzie już do nowej bazy."""
        old, self.engine, self.url = self.engine, create_engine(url, **self._pool), url
        self.sessionmaker.configure(bind=self.engine)
        _retire(old)
        await old.dispose()

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessionmaker() as s:
            yield s

    async def create_all(self) -> None:
        """Tylko dev/test — produkcja używa migracji Alembic."""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def dispose(self) -> None:
        await self.engine.dispose()
