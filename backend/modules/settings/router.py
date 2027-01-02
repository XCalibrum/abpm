# SPDX-License-Identifier: LicenseRef-ABPM
"""API ustawień: lista, zmiana wartości, status Claude CLI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.settings import claude_cli, copilot_cli, cursor_cli, openhands, service
from modules.settings.registry import (
    CANVAS_DIRECTION,
    CANVAS_PHOTO,
    CANVAS_STYLE,
    CLAUDE_CLI_PATH,
    COPILOT_CLI_PATH,
    CURSOR_CLI_PATH,
    LOGO,
    LOOK,
    LOOK_PHOTO,
    OPENHANDS_PYTHON,
    PAGE_LOOK,
    PAGE_PHOTO,
    REGISTRY,
    SEASON,
    THEME,
)

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingBody(BaseModel):
    value: Any


@router.get("")
async def list_settings(
    _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {"items": await service.list_items(s)}


@router.get("/public")
async def public_settings(s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    """Bez logowania: ustawienia potrzebne ekranowi logowania (styl graficzny, logo firmy) i schematowi procesu."""
    return {
        "look": str(await service.get_value(s, LOOK)),
        "photo": bool(await service.get_value(s, LOOK_PHOTO)),
        "page_photo": bool(await service.get_value(s, PAGE_PHOTO)),
        "canvas_photo": bool(await service.get_value(s, CANVAS_PHOTO)),
        "canvas": str(await service.get_value(s, CANVAS_STYLE)),
        "page_style": str(await service.get_value(s, PAGE_LOOK)),
        "direction": str(await service.get_value(s, CANVAS_DIRECTION)),
        "logo": str(await service.get_value(s, LOGO) or ""),
        "season": str(await service.get_value(s, SEASON)),
        "theme": str(await service.get_value(s, THEME)),
    }


@router.get("/claude-cli")
async def claude_cli_status(
    _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    configured = str(await service.get_value(s, CLAUDE_CLI_PATH))
    await s.close()  # sprawdzenie CLI trwa do kilku sekund — bez trzymania połączenia z bazą
    return (await claude_cli.detect(configured)).to_dict()


@router.get("/copilot-cli")
async def copilot_cli_status(
    _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    configured = str(await service.get_value(s, COPILOT_CLI_PATH))
    await s.close()
    return (await copilot_cli.detect(configured)).to_dict()


@router.get("/cursor-cli")
async def cursor_cli_status(
    _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    configured = str(await service.get_value(s, CURSOR_CLI_PATH))
    await s.close()
    return (await cursor_cli.detect(configured)).to_dict()


@router.get("/openhands")
async def openhands_status(
    _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    configured = str(await service.get_value(s, OPENHANDS_PYTHON))
    await s.close()
    return (await openhands.detect(configured)).to_dict()


@router.put("/{key}")
async def put_setting(
    key: str,
    body: SettingBody,
    p: Principal = Depends(require(Permission.SETTINGS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    definition = REGISTRY.get(key)
    if definition is not None and definition.kind == "path":
        # ścieżka programu uruchamianego przez XBPM = wykonanie kodu na serwerze
        p.require(Permission.SERVER_EXECUTE)
    return await service.put(s, key, body.value, user_id=p.user_id, username=p.username)
