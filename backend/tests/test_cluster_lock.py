# SPDX-License-Identifier: LicenseRef-ABPM
"""Blokada klastra (ADR-005): klucz stabilny, a na SQLite blokada niczego nie wstrzymuje."""

from __future__ import annotations

from app.core.locks import cluster_lock, lock_key


def test_lock_key_is_stable_and_fits_in_signed_bigint():
    assert lock_key("a") == lock_key("a") != lock_key("b")
    assert 0 <= lock_key("credential-refresh:x") < 2**63


async def _is_postgres(container) -> bool:
    async with container.db.sessionmaker() as s:
        return s.get_bind().dialect.name == "postgresql"


async def test_cluster_lock_is_a_noop_on_sqlite_and_held_on_postgres(container):
    pg = await _is_postgres(container)
    async with cluster_lock(container.db.sessionmaker, "x") as held:
        assert held is pg
        if not pg:  # na PostgreSQL druga blokada tego samego klucza czekałaby na pierwszą
            async with cluster_lock(container.db.sessionmaker, "x") as again:
                assert again is False
