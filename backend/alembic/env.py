# SPDX-License-Identifier: LicenseRef-ABPM
"""Środowisko migracji (async). URL: -x url=..., baza wybrana w Ustawieniach albo ABPM_DATABASE_URL."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import event
from sqlalchemy.engine import Connection

import app.models  # noqa: F401  — rejestruje tabele modułów
from app.core.config import get_settings
from app.core.db import Base, create_engine
from app.core.db_target import effective_url

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def _url() -> str:
    # wprost podany adres, potem baza wybrana w Ustawieniach, na końcu ABPM_DATABASE_URL
    return (
        config.attributes.get("url")
        or context.get_x_argument(as_dictionary=True).get("url")
        or effective_url(get_settings())
    )


from modules.knowledge.store import include_object  # noqa: E402


def _configure(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=connection.dialect.name == "sqlite",
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = create_engine(_url())
    if engine.dialect.name == "sqlite":
        # batch_alter_table w SQLite kasuje i zakłada tabelę od nowa. Przy włączonych kluczach obcych kaskada
        # usunęłaby wtedy wszystko, co na nią wskazuje. PRAGMA działa tylko poza transakcją, więc przy połączeniu.
        @event.listens_for(engine.sync_engine, "connect")
        def _no_foreign_keys(dbapi_conn, _) -> None:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=OFF")
            cur.close()

    async with engine.connect() as conn:
        await conn.run_sync(_configure)
    await engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    asyncio.run(run_online())
