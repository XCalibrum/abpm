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
from sqlalchemy.ext.asyncio import AsyncSession

_TOKEN = re.compile(r"[\wąćęłńóśźż]{2,}", re.IGNORECASE)
_ready: set[int] = set()

FTS_DDL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5("
    "title, text, memory_id UNINDEXED, agent_id UNINDEXED, tokenize='unicode61 remove_diacritics 2')"
)
FTS_BACKFILL = (
    "INSERT INTO memory_fts(title, text, memory_id, agent_id) "
    "SELECT title, text, id, agent_id FROM memory_items "
    "WHERE id NOT IN (SELECT memory_id FROM memory_fts)"
)


def include_object(
    obj: object, name: str | None, type_: str, reflected: bool, compare_to: object
) -> bool:
    """Autogenerate/porównanie migracji pomija wirtualną tabelę FTS i jej tabele pomocnicze."""
    if type_ == "table" and reflected and (name or "").startswith(("memory_fts", "source_fts")):
        return False
    # SQLite: kolumna dodana przez ADD COLUMN niesie FK bez nazwy/opcji w odbiciu bazy (migracja 0022)
    return not (
        type_ == "foreign_key_constraint"
        and (name is None or name.endswith(("_folder_id_folders", "_parent_id_agents")))
    )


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
        key = id(s.get_bind())
        if key in _ready:
            return
        conn = await s.connection()
        await conn.execute(text(FTS_DDL))
        await conn.execute(text(FTS_BACKFILL))
        _ready.add(key)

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


STORES: dict[str, MemoryStore] = {"sqlite-fts": SqliteFtsStore()}
DEFAULT_STORE = "sqlite-fts"


def get_store(name: str = DEFAULT_STORE) -> MemoryStore:
    return STORES[name]
