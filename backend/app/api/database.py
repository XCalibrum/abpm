# SPDX-License-Identifier: LicenseRef-ABPM
"""Baza danych samej aplikacji: która działa, sprawdzenie nowej, przeniesienie danych. Tylko rola administratora."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text

from app import database_move
from app.core import db_target
from app.core.errors import Conflict, Forbidden
from app.database_check import Target, init_script, inspect_target, table_count, target_url
from app.deps import get_container
from modules.identity import Principal, Role
from modules.identity.deps import current_user

router = APIRouter(prefix="/database", tags=["database"])


async def admin(p: Principal = Depends(current_user)) -> Principal:
    """Sama rola administratora: prawo nadane innej roli nie wystarcza, bo baza to wszystkie dane naraz."""
    if Role.ADMINISTRATOR.value not in p.roles:
        raise Forbidden("Bazę danych aplikacji zmienia tylko administrator.")
    return p


def _idle(request: Request) -> None:
    if database_move.running(get_container(request).settings):
        raise Conflict("database.busy", "Przenoszenie bazy już trwa.")


class MoveIn(Target):
    mode: Literal["move", "switch"] = "move"
    confirm: str = ""


@router.get("")
async def current(request: Request, _: Principal = Depends(admin)) -> dict[str, Any]:
    c = get_container(request)
    stored = db_target.load(c.settings)
    out: dict[str, Any] = {
        "current": db_target.describe(c.db.url),
        "chosen": stored is not None,
        "switched_at": stored.switched_at if stored else None,
        "previous": db_target.describe(stored.previous) if stored and stored.previous else None,
        "move": database_move.status(c.settings),
        "tables": table_count(),
        "version": None,
        "bytes": None,
    }
    async with c.db.engine.connect() as conn:
        if conn.dialect.name == "sqlite":
            out["version"] = f"SQLite {await conn.scalar(text('SELECT sqlite_version()'))}"
            pages = await conn.scalar(text("PRAGMA page_count")) or 0
            out["bytes"] = pages * (await conn.scalar(text("PRAGMA page_size")) or 0)
        else:
            out["version"] = f"PostgreSQL {await conn.scalar(text('SHOW server_version'))}"
            out["bytes"] = await conn.scalar(text("SELECT pg_database_size(current_database())"))
    return out


@router.get("/move")
async def move_status(request: Request, _: Principal = Depends(admin)) -> dict[str, Any] | None:
    return database_move.status(get_container(request).settings)


@router.get("/init-script")
async def script(_: Principal = Depends(admin)) -> Response:
    return Response(
        init_script(),
        media_type="application/sql; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="xbpm-postgresql.sql"'},
    )


@router.post("/check")
async def check(request: Request, body: Target, _: Principal = Depends(admin)) -> dict[str, Any]:
    c = get_container(request)
    _idle(request)
    url = await target_url(body, c.settings, c.credentials)
    return await inspect_target(url, c.db.url)


@router.post("/move", status_code=202)
async def move(request: Request, body: MoveIn, p: Principal = Depends(admin)) -> dict[str, Any]:
    c = get_container(request)
    _idle(request)
    url = await target_url(body, c.settings, c.credentials)
    return await database_move.start(
        request.app.state, mode=body.mode, target=url, confirm=body.confirm, actor=p.user_id
    )


@router.delete("/move", status_code=204)
async def stop(request: Request, _: Principal = Depends(admin)) -> None:
    database_move.cancel(get_container(request).settings)
