# SPDX-License-Identifier: LicenseRef-ABPM
"""Magazyn pamięci: abstrakcja ``MemoryStore`` i implementacja SQLite FTS5 (start).

Implementację wektorową można dodać później (``STORES['vector']``) bez zmiany API modułu —
usługa woła wyłącznie ``MemoryStore``. Embeddingi miałyby powstawać asynchronicznie (hak po zapisie),
żeby nie blokować zakończenia zadania.
"""

from __future__ import annotations

import base64
import re
from datetime import datetime
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession

_TOKEN = re.compile(r"[\wąćęłńóśźż]{2,}", re.IGNORECASE)

FTS_DDL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5("
    "title, text, memory_id UNINDEXED, agent_id UNINDEXED, tokenize='unicode61 remove_diacritics 2')"
)
FTS_EXISTS = "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_fts'"
FTS_BACKFILL = (
    "INSERT INTO memory_fts(title, text, memory_id, agent_id) "
    "SELECT title, text, id, agent_id FROM memory_items "
    "WHERE id NOT IN (SELECT memory_id FROM memory_fts)"
)


def include_object(
    obj: object, name: str | None, type_: str, reflected: bool, compare_to: object
) -> bool:
    """Autogenerate/porównanie migracji pomija wirtualną tabelę FTS i jej tabele pomocnicze."""
    virtual = ("memory_fts", "source_fts", "process_step_search", "process_run_search")
    if type_ == "table" and reflected and (name or "").startswith(virtual):
        return False
    # indeksy trójek znaków na wyrażeniu (moduł engine, tylko PostgreSQL) nie mają odpowiednika w modelach
    if (
        type_ == "index"
        and reflected
        and (name or "").startswith(("ix_step_search_", "ix_run_search_"))
    ):
        return False
    # SQLite: kolumna dodana przez ADD COLUMN niesie FK bez nazwy/opcji w odbiciu bazy (migracja 0022)
    return not (
        type_ == "foreign_key_constraint"
        and (name is None or name.endswith(("_folder_id_folders", "_parent_id_agents")))
    )


def rebuild_search(conn: Connection) -> None:
    """Indeks słów od nowa po przeniesieniu danych do SQLite. PostgreSQL nie ma osobnej tabeli."""
    if conn.dialect.name == "sqlite":
        conn.execute(text(FTS_DDL))
        conn.execute(text("DELETE FROM memory_fts"))
        conn.execute(text(FTS_BACKFILL))


def fts_query(query: str) -> str:
    """Zapytanie użytkownika → bezpieczne wyrażenie FTS5 (każde słowo jako prefiks w cudzysłowie)."""
    # prosty „stemming”: końcówki odmiany odcięte (zgody/zgoda → zgod*)
    words = list(
        dict.fromkeys(w.lower()[:4] if len(w) >= 5 else w.lower() for w in _TOKEN.findall(query))
    )
    return " ".join(f'"{w}"*' for w in words[:12])


def encode_cursor(created_at: datetime, item_id: str) -> str:
    return base64.urlsafe_b64encode(f"{created_at.isoformat()}|{item_id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, str] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        ts, item_id = raw.split("|", 1)
        return datetime.fromisoformat(ts), item_id
    except (ValueError, UnicodeError):
        return None


class MemoryStore(Protocol):
    async def index(
        self, s: AsyncSession, item_id: str, agent_id: str, title: str, body: str
    ) -> None: ...

    async def remove(self, s: AsyncSession, item_id: str) -> None: ...

    async def remove_agent(self, s: AsyncSession, agent_id: str) -> None: ...

    async def match_ids(
        self, s: AsyncSession, agent_id: str, query: str, limit: int
    ) -> list[str] | None:
        """Id wpisów pasujących do zapytania (najlepsze pierwsze); ``None`` — magazyn nie obsługuje zapytania."""
        ...


class SqliteFtsStore:
    """Indeks FTS5 dla ``title`` i ``text``; tabela tworzona przy pierwszym użyciu (także na starej bazie)."""

    name = "sqlite-fts"

    @staticmethod
    def supported(s: AsyncSession) -> bool:
        bind = s.get_bind()
        return bind.dialect.name == "sqlite"

    async def _ensure(self, s: AsyncSession) -> None:
        # pytanie do bazy zamiast znacznika w pamięci: wycofana transakcja zabiera też nową tabelę
        conn = await s.connection()
        if await conn.scalar(text(FTS_EXISTS)):
            return
        await conn.execute(text(FTS_DDL))
        await conn.execute(text(FTS_BACKFILL))

    async def index(
        self, s: AsyncSession, item_id: str, agent_id: str, title: str, body: str
    ) -> None:
        if not self.supported(s):
            return
        await self._ensure(s)
        await s.execute(text("DELETE FROM memory_fts WHERE memory_id = :i"), {"i": item_id})
        await s.execute(
            text(
                "INSERT INTO memory_fts(title, text, memory_id, agent_id) VALUES (:t, :b, :i, :a)"
            ),
            {"t": title, "b": body, "i": item_id, "a": agent_id},
        )

    async def remove(self, s: AsyncSession, item_id: str) -> None:
        if not self.supported(s):
            return
        await self._ensure(s)
        await s.execute(text("DELETE FROM memory_fts WHERE memory_id = :i"), {"i": item_id})

    async def remove_agent(self, s: AsyncSession, agent_id: str) -> None:
        if not self.supported(s):
            return
        await self._ensure(s)
        await s.execute(text("DELETE FROM memory_fts WHERE agent_id = :a"), {"a": agent_id})

    async def match_ids(
        self, s: AsyncSession, agent_id: str, query: str, limit: int
    ) -> list[str] | None:
        if not self.supported(s):
            return None
        match = fts_query(query)
        if not match:
            return []
        await self._ensure(s)
        rows = await s.execute(
            text(
                "SELECT memory_id FROM memory_fts WHERE memory_fts MATCH :m AND agent_id = :a "
                "ORDER BY bm25(memory_fts, 3.0, 1.0) LIMIT :n"
            ),
            {"m": match, "a": agent_id, "n": limit},
        )
        return [r[0] for r in rows]


class PostgresFtsStore:
    """PostgreSQL: wyszukiwanie liczone na bieżąco z ``memory_items`` (``to_tsvector('simple')``), bez osobnej tabeli."""

    name = "postgres-fts"

    @staticmethod
    def supported(s: AsyncSession) -> bool:
        return s.get_bind().dialect.name == "postgresql"

    async def index(
        self, s: AsyncSession, item_id: str, agent_id: str, title: str, body: str
    ) -> None:
        return None

    async def remove(self, s: AsyncSession, item_id: str) -> None:
        return None

    async def remove_agent(self, s: AsyncSession, agent_id: str) -> None:
        return None

    async def match_ids(
        self, s: AsyncSession, agent_id: str, query: str, limit: int
    ) -> list[str] | None:
        if not self.supported(s):
            return None
        words = list(
            dict.fromkeys(
                w.lower()[:4] if len(w) >= 5 else w.lower() for w in _TOKEN.findall(query)
            )
        )
        if not words:
            return []
        tsquery = " & ".join(f"{w}:*" for w in words[:12])
        rows = await s.execute(
            text(
                "SELECT id FROM memory_items WHERE agent_id = :a AND "
                "(setweight(to_tsvector('simple', title), 'A') || to_tsvector('simple', text)) "
                "@@ to_tsquery('simple', :q) "
                "ORDER BY ts_rank((setweight(to_tsvector('simple', title), 'A') "
                "|| to_tsvector('simple', text)), to_tsquery('simple', :q)) DESC LIMIT :n"
            ),
            {"a": agent_id, "q": tsquery, "n": limit},
        )
        return [r[0] for r in rows]


class DialectStore:
    """Wybiera implementację wg bazy sesji: SQLite FTS5 albo PostgreSQL."""

    name = "auto"

    def __init__(self) -> None:
        self._stores: tuple[SqliteFtsStore | PostgresFtsStore, ...] = (
            SqliteFtsStore(),
            PostgresFtsStore(),
        )

    def _for(self, s: AsyncSession) -> SqliteFtsStore | PostgresFtsStore:
        return next((x for x in self._stores if x.supported(s)), self._stores[0])

    async def index(
        self, s: AsyncSession, item_id: str, agent_id: str, title: str, body: str
    ) -> None:
        await self._for(s).index(s, item_id, agent_id, title, body)

    async def remove(self, s: AsyncSession, item_id: str) -> None:
        await self._for(s).remove(s, item_id)

    async def remove_agent(self, s: AsyncSession, agent_id: str) -> None:
        await self._for(s).remove_agent(s, agent_id)

    async def match_ids(
        self, s: AsyncSession, agent_id: str, query: str, limit: int
    ) -> list[str] | None:
        return await self._for(s).match_ids(s, agent_id, query, limit)


STORES: dict[str, MemoryStore] = {"auto": DialectStore(), "sqlite-fts": SqliteFtsStore()}
DEFAULT_STORE = "auto"


def get_store(name: str = DEFAULT_STORE) -> MemoryStore:
    return STORES[name]
