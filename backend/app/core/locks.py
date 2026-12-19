# SPDX-License-Identifier: LicenseRef-ABPM
"""Blokada na cały klaster (ADR-005): PostgreSQL ``pg_try_advisory_lock``, a na SQLite (jeden węzeł) brak blokady.

Dopełnia blokady ``asyncio.Lock`` w procesie: te chronią przed równoległością w jednym węźle, ta przed drugim węzłem.
Blokada jest sesyjna, więc znika razem z połączeniem, gdy węzeł zginie w trakcie.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
from collections.abc import AsyncIterator

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

log = logging.getLogger("abpm.locks")
#: po tylu sekundach czekania idziemy dalej bez blokady (zawieszony węzeł nie może zatrzymać całego klastra)
MAX_WAIT = 60.0


def lock_key(name: str) -> int:
    """Stały 63-bitowy klucz blokady doradczej z nazwy."""
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "big") >> 1


@contextlib.asynccontextmanager
async def cluster_lock(
    sessionmaker: async_sessionmaker[AsyncSession], name: str, *, wait: float = MAX_WAIT
) -> AsyncIterator[bool]:
    """Czeka na blokadę ``name`` w całym klastrze. Zwraca ``True``, gdy ją trzyma (``False``: SQLite albo
    przekroczony czas oczekiwania, wtedy działamy jak dawniej, tylko z blokadą w procesie)."""
    key = lock_key(name)
    async with sessionmaker() as s:
        if s.get_bind().dialect.name != "postgresql":
            yield False
            return
        held = False
        loop = asyncio.get_running_loop()
        deadline = loop.time() + wait
        while True:
            if await s.scalar(select(func.pg_try_advisory_lock(key))):
                held = True
                break
            if loop.time() >= deadline:
                log.warning("Blokada %s nie została zwolniona w %.0f s, idziemy dalej", name, wait)
                break
            await asyncio.sleep(0.2)
        try:
            yield held
        finally:
            if held:
                with contextlib.suppress(Exception):
                    await s.scalar(select(func.pg_advisory_unlock(key)))
            await s.rollback()
