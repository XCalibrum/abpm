# SPDX-License-Identifier: LicenseRef-ABPM
"""API eksportu i importu elementów konfiguracji (uprawnienie zależy od rodzaju elementu)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container
from modules import mcp_gateway
from modules.identity import Permission, Principal
from modules.identity.deps import current_user
from modules.transfer import service

router = APIRouter(prefix="/transfer", tags=["transfer"])


def _check(kind: str, p: Principal) -> None:
    perm = service.PERMISSIONS.get(kind)
    if perm is None:
        raise NotFound("rodzaj elementu", kind)
    p.require(perm)


@router.post("/bundle/import", status_code=201)
async def import_bundle(
    body: dict[str, Any],
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, list[str]]:
    p.require(Permission.OBJECT_MANAGE)
    result = await service.import_bundle(s, p, body)
    await s.commit()
    return result


@router.get("/{kind}/{item_id}/export")
async def export_item(
    kind: str,
    item_id: str,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    _check(kind, p)
    return await service.export_item(s, kind, item_id, p)


@router.post("/{kind}/import", status_code=201)
async def import_item(
    kind: str,
    body: dict[str, Any],
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    _check(kind, p)
    created = await service.import_item(s, p, kind, body)
    await s.commit()
    if (
        kind == "mcp"
    ):  # wykrycie od razu tylko dla HTTP, polecenie stdio startuje dopiero na żądanie
        server = await mcp_gateway.get_server(s, created["id"])
        if server.transport == "http":
            await mcp_gateway.discover(s, server, gateway=get_container(request).services)
            await s.commit()
    return created
