# SPDX-License-Identifier: LicenseRef-ABPM
"""Migracje na PostgreSQL: do góry, w dół do zera, ponownie do góry, bez różnic względem modeli.

Uruchamiane tylko z ``ABPM_TEST_PG_URL`` (CI ma usługę PostgreSQL). Test czyści bazę przed sobą i po sobie.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.db import Base, create_engine
from modules.knowledge.store import include_object

BACKEND = Path(__file__).resolve().parents[1]
PG_URL = os.environ.get("ABPM_TEST_PG_URL")

pytestmark = pytest.mark.skipif(not PG_URL, reason="wymaga ABPM_TEST_PG_URL (PostgreSQL)")


def _config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={PG_URL}"]})()
    return cfg


async def _on_connection[T](fn: Callable[[Connection], T]) -> T:
    assert PG_URL
    engine = create_engine(PG_URL)
    try:
        async with engine.begin() as conn:
            return await conn.run_sync(fn)
    finally:
        await engine.dispose()


def _wipe(conn: Connection) -> None:
    conn.execute(text("DROP SCHEMA public CASCADE"))
    conn.execute(text("CREATE SCHEMA public"))


def _diff(conn: Connection) -> list[object]:
    ctx = MigrationContext.configure(
        conn, opts={"include_object": include_object, "compare_type": True}
    )
    return list(compare_metadata(ctx, Base.metadata))


def _tables(conn: Connection) -> set[str]:
    rows = conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
    return {r[0] for r in rows}


def test_upgrade_downgrade_upgrade_and_no_drift() -> None:
    asyncio.run(_on_connection(_wipe))
    cfg = _config()
    try:
        command.upgrade(cfg, "head")
        drift = asyncio.run(_on_connection(_diff))
        assert drift == [], f"Migracje rozjechały się z modelami na PostgreSQL: {drift}"

        command.downgrade(cfg, "base")
        left = asyncio.run(_on_connection(_tables)) - {"alembic_version"}
        assert left == set(), f"Po downgrade do zera zostały tabele: {sorted(left)}"

        command.upgrade(cfg, "head")
        assert asyncio.run(_on_connection(_diff)) == []
    finally:
        asyncio.run(_on_connection(_wipe))
