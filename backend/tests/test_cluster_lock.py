# SPDX-License-Identifier: LicenseRef-ABPM
"""Blokada klastra (ADR-005): klucz stabilny, a na SQLite blokada niczego nie wstrzymuje."""

from __future__ import annotations

from app.core.locks import cluster_lock, lock_key


def test_lock_key_is_stable_and_fits_in_signed_bigint():
    assert lock_key("a") == lock_key("a") != lock_key("b")
    assert 0 <= lock_key("credential-refresh:x") < 2**63


async def test_cluster_lock_is_a_noop_on_sqlite(container):
    async with cluster_lock(container.db.sessionmaker, "x") as held:
        assert held is False
        async with cluster_lock(container.db.sessionmaker, "x") as again:
            assert again is False
