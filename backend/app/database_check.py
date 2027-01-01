# SPDX-License-Identifier: LicenseRef-ABPM
"""Baza docelowa: adres z formularza, próba połączenia, rozpoznanie zawartości i zakładanie tabel."""

from __future__ import annotations

import asyncio
import os
import re
import ssl
from pathlib import Path
from typing import Any, Literal

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import BaseModel, Field
from sqlalchemy import create_mock_engine, func, select, text
from sqlalchemy.engine import URL, Connection, make_url
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core import db_target
from app.core.config import Settings
from app.core.db import Base, create_engine
from app.core.errors import DomainError
from app.database_copy import problems, tables
from modules import audit, engine, identity, objects, processes
from modules.credentials import CredentialStore

BACKEND = Path(__file__).resolve().parents[1]
CONNECT_SECONDS = 15
MIN_POSTGRES = 130000
_FILE = re.compile(r"[\w][\w.-]{0,80}\.db")

State = Literal["missing", "empty", "xbpm", "newer", "foreign", "current"]


class Target(BaseModel):
    """Dokąd. Login i hasło PostgreSQL tylko z Poświadczeń. ``previous`` to baza sprzed ostatniego przełączenia."""

    kind: Literal["postgresql", "sqlite", "previous"]
    host: str = Field(default="", max_length=255)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(default="", max_length=120)
    credential_id: str | None = None
    ssl: Literal["disable", "require", "verify-full"] = "require"


def _bad(code: str, message: str, technical: str | None = None) -> DomainError:
    return DomainError(f"database.{code}", message, status_code=422, technical=technical)


async def target_url(t: Target, settings: Settings, credentials: CredentialStore) -> str:
    if t.kind == "previous":
        stored = db_target.load(settings)
        if stored is None or not stored.previous:
            raise _bad("no_previous", "Nie ma poprzedniej bazy, do której można wrócić.")
        return stored.previous
    name = t.database.strip()
    if t.kind == "sqlite":
        if not _FILE.fullmatch(name):
            raise _bad("file", "Podaj samą nazwę pliku z końcówką .db, na przykład xbpm.db.")
        path = Path(os.path.abspath(settings.data_dir)) / name  # noqa: ASYNC240
        return f"sqlite+aiosqlite:///{path.as_posix()}"
    if not t.host.strip() or not name:
        raise _bad("address", "Podaj serwer i nazwę bazy.")
    if not t.credential_id:
        raise _bad("credential", "Wybierz poświadczenie z loginem i hasłem do bazy.")
    found = await credentials.resolve(t.credential_id)
    if found.kind != "basic":
        raise _bad("credential", "Wybierz poświadczenie rodzaju login i hasło.")
    return URL.create(
        "postgresql+asyncpg",
        username=found.secret.get("username"),
        password=found.secret.get("password"),
        host=t.host.strip(),
        port=t.port,
        database=name,
        query={"ssl": t.ssl},
    ).render_as_string(hide_password=False)


def _chain(exc: BaseException | None) -> list[BaseException]:
    out: list[BaseException] = []
    while exc is not None and exc not in out:
        out.append(exc)
        exc = getattr(exc, "orig", None) or exc.__cause__ or exc.__context__
    return out


def sqlstate(exc: BaseException) -> str:
    return next((str(s) for e in _chain(exc) if (s := getattr(e, "sqlstate", None))), "")


def explain(exc: BaseException) -> str:
    """Błąd bazy jednym zdaniem, bez adresu z hasłem."""
    state, chain = sqlstate(exc), _chain(exc)
    if state.startswith("28"):
        return "Baza odrzuciła login albo hasło, albo nie przyjmuje połączeń z tego adresu."
    if state == "3D000":
        return "Na tym serwerze nie ma bazy o takiej nazwie."
    if state == "42501":
        return "Konto nie ma prawa zakładać tabel w tej bazie."
    if state == "55P03":
        return "Baza jest zajęta przez inne połączenie. Spróbuj ponownie za chwilę."
    if state == "53100":
        return "Na serwerze bazy skończyło się miejsce."
    if any(isinstance(e, ssl.SSLError) for e in chain) or "SSL" in str(exc):
        return "Nie udało się zestawić szyfrowanego połączenia. Sprawdź ustawienie szyfrowania."
    if any(isinstance(e, TimeoutError) for e in chain):
        return "Serwer bazy nie odpowiedział na czas. Sprawdź adres, port i zaporę."
    if any(isinstance(e, OSError) for e in chain):
        return "Nie można połączyć się z serwerem bazy. Sprawdź adres, port i zaporę."
    return "Baza zwróciła błąd."


def head() -> str:
    return ScriptDirectory(str(BACKEND / "alembic")).get_current_head() or ""


async def _identity(conn: AsyncConnection) -> str:
    """Po czym poznać tę samą bazę pod innym adresem."""
    if conn.dialect.name == "sqlite":
        row: Any = (await conn.exec_driver_sql("PRAGMA database_list")).first()
        return os.path.normcase(os.path.realpath(row[2])) if row and row[2] else ""  # noqa: ASYNC240
    found = await conn.scalar(
        text(
            "SELECT extract(epoch FROM pg_postmaster_start_time())::text || ':' || oid::text "
            "FROM pg_database WHERE datname = current_database()"
        )
    )
    return str(found)


async def _can_create(url: str) -> bool:
    """Bazy nie ma. Czy to konto może ją założyć (pytamy bazę ``postgres``)?"""
    engine_ = create_engine(
        make_url(url).set(database="postgres").render_as_string(hide_password=False)
    )
    try:
        async with asyncio.timeout(CONNECT_SECONDS), engine_.connect() as conn:
            return bool(
                await conn.scalar(
                    text(
                        "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user"
                    )
                )
            )
    except Exception:
        return False
    finally:
        await engine_.dispose()


async def create_database(url: str) -> None:
    parsed = make_url(url)
    engine_ = create_engine(parsed.set(database="postgres").render_as_string(hide_password=False))
    try:
        async with engine_.connect() as conn:
            conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
            name = conn.dialect.identifier_preparer.quote_identifier(parsed.database or "")
            await conn.execute(text(f"CREATE DATABASE {name} ENCODING 'UTF8' TEMPLATE template0"))
    finally:
        await engine_.dispose()


async def _contents(conn: AsyncConnection) -> dict[str, int]:
    counted = {
        "users": identity.User,
        "processes": processes.Process,
        "records": objects.ObjectRecord,
        "audit": audit.AuditLog,
    }
    return {
        key: int(await conn.scalar(select(func.count()).select_from(model)) or 0)
        for key, model in counted.items()
    }


async def inspect_target(url: str, source_url: str) -> dict[str, Any]:
    """Co jest w bazie docelowej i co ewentualnie przeszkadza (``problems``)."""
    out: dict[str, Any] = {
        "target": db_target.describe(url),
        "state": "empty",
        "version": None,
        "can_create": False,
        "contents": None,
        "problems": [],
        "data_problems": [],
    }
    parsed = make_url(url)
    sqlite = parsed.get_backend_name() == "sqlite"
    if sqlite and not await asyncio.to_thread(Path(parsed.database or "").is_file):
        out |= {"state": "missing", "can_create": True}
    else:
        engine_ = create_engine(url, pool_size=1, max_overflow=1)
        try:
            async with asyncio.timeout(CONNECT_SECONDS * 2), engine_.connect() as conn:
                await _look(conn, out, sqlite)
                out["identity"] = await _identity(conn)
        except Exception as exc:
            if sqlstate(exc) != "3D000":
                raise _bad("connect", explain(exc), type(exc).__name__) from exc
            out |= {"state": "missing", "can_create": await _can_create(url)}
            if not out["can_create"]:
                out["problems"].append("no_create_database")
        finally:
            await engine_.dispose()
    source = create_engine(source_url, pool_size=1, max_overflow=1)
    try:
        async with source.connect() as conn:
            if out.pop("identity", None) == await _identity(conn):
                out["state"] = "current"
            out["data_problems"] = await problems(conn, "sqlite" if sqlite else "postgresql")
    finally:
        await source.dispose()
    return out


async def _look(conn: AsyncConnection, out: dict[str, Any], sqlite: bool) -> None:
    if sqlite:
        out["version"] = f"SQLite {await conn.scalar(text('SELECT sqlite_version()'))}"
        listed = "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    else:
        out["version"] = f"PostgreSQL {await conn.scalar(text('SHOW server_version'))}"
        if int(await conn.scalar(text("SHOW server_version_num")) or 0) < MIN_POSTGRES:
            out["problems"].append("old_server")
        if str(await conn.scalar(text("SHOW server_encoding"))).upper() != "UTF8":
            out["problems"].append("encoding")
        if not await conn.scalar(
            text("SELECT coalesce(has_schema_privilege(current_schema(), 'CREATE'), false)")
        ):
            out["problems"].append("no_create_table")
        listed = "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
    names = {str(r[0]) for r in await conn.execute(text(listed))}
    if not names:
        return
    if "alembic_version" not in names or "users" not in names:
        out["state"] = "foreign"
        return
    revision = str(await conn.scalar(text("SELECT version_num FROM alembic_version")) or "")
    script = ScriptDirectory(str(BACKEND / "alembic"))
    if revision not in {r.revision for r in script.walk_revisions()}:
        out["state"] = "newer"
        return
    if {"processes", "object_records", "audit_logs"} <= names:
        out["contents"] = await _contents(conn)
        if any(out["contents"].values()):
            out["state"] = "xbpm"
    else:
        out["state"] = "xbpm"


def upgrade(url: str) -> None:
    """Zakłada tabele albo podnosi je do bieżącej wersji (te same migracje co przy starcie). Wołane w wątku."""
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["configure_logger"] = False
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")


def init_script() -> str:
    """Skrypt zakładający pustą bazę PostgreSQL w bieżącej wersji: dla administratora baz, który robi to sam."""
    out = [
        "-- XBPM: puste tabele dla PostgreSQL 13 albo nowszego (kodowanie UTF8).",
        "-- Uruchom w nowej, pustej bazie na koncie, którym będzie się łączyć aplikacja.",
        "BEGIN;",
    ]

    def dump(statement: Any, *_: Any, **__: Any) -> None:
        out.append(str(statement.compile(dialect=mock.dialect)).strip() + ";")

    mock = create_mock_engine("postgresql+asyncpg://", dump)
    Base.metadata.create_all(mock, checkfirst=False)
    out += [
        "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL, "
        "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num));",
        f"INSERT INTO alembic_version (version_num) VALUES ('{head()}');",  # noqa: S608
        "COMMIT;",
        "-- Szybsze szukanie w historii przebiegów. Rozszerzenie pg_trgm może wymagać prawa administratora,",
        "-- bez niego aplikacja też działa.",
        "CREATE EXTENSION IF NOT EXISTS pg_trgm;",
        *[f"{s};" for s in engine.pg_index_ddl()],
    ]
    return "\n\n".join(out) + "\n"


def schema_revision(conn: Connection) -> str:
    return str(conn.scalar(text("SELECT version_num FROM alembic_version")) or "")


def table_count() -> int:
    return len(tables())
