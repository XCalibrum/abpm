# SPDX-License-Identifier: LicenseRef-ABPM
"""API przewodników. Czytać i wykonywać może każdy zalogowany, zmieniać tylko z uprawnieniem ``guide.manage``."""

from __future__ import annotations

import base64
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, page_params
from modules import objects
from modules.guides import service, targets
from modules.guides.models import Guide
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    access,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import current_user, require

router = APIRouter(prefix="/guides", tags=["guides"], route_class=audited_route(Guide))
manage = require(Permission.GUIDE_MANAGE)


@router.get("")
async def list_guides(
    q: str = "",
    scope: Literal["all", "mine", "public"] = "all",
    folder_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 500)
    items, total = await service.search(
        s, me, q=q[:100], scope=scope, folder_id=folder_id, limit=limit, offset=offset
    )
    return {"items": items, "total": total}


@router.get("/menus")
async def menus(me: Principal = Depends(manage)) -> dict[str, Any]:
    """Pozycje menu, które można wskazać w kroku."""
    return {"items": targets.catalog()}


@router.get("/listen")
async def listen_installed(me: Principal = Depends(manage)) -> dict[str, Any]:
    """Czy edytor ma pokazać przełącznik odsłuchu (jest dodatek z mową)."""
    return {"installed": service.reader() is not None}


@router.get("/targets/objects/{object_id}/records")
async def browse_object_records(
    object_id: str,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rekordy obiektu do wyboru w kroku „Zweryfikuj”."""
    limit, offset = page_params(limit, offset, 100)
    await objects.access.load(s, me, object_id)
    out = await targets.browse_records(s, object_id, q=q[:100], limit=limit, offset=offset)
    if out is None:
        raise NotFound("obiekt", object_id)
    return out


@router.get("/targets/{menu}")
async def browse_menu(
    menu: str,
    folder_id: str | None = None,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Elementy pozycji menu do wyboru w oknie: foldery bieżącego poziomu, szukanie, strony."""
    target = targets.target_of(menu)
    if target is None:
        raise NotFound("pozycja menu", menu)
    limit, offset = page_params(limit, offset, 100)
    return await targets.browse(
        s, me, target, folder_id=folder_id, q=q[:100], limit=limit, offset=offset
    )


class ImportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: dict[str, Any]


@router.post("/import", status_code=201)
async def import_guide(
    body: ImportBody, me: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    out = await service.import_guide(s, me, body.file)
    await s.commit()
    return out


@router.post("", status_code=201)
async def create_guide(
    body: service.GuideSpec,
    lenient: bool = False,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """``lenient`` zapisuje też kroki z brakami (użytkownik zdecydował w oknie), nazwa zawsze jest wymagana."""
    item = await service.create(s, me, body, strict=not lenient)
    out = await service.to_dict(s, item, me)
    await s.commit()
    return out


@router.get("/{guide_id}")
async def get_guide(
    guide_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await service.to_dict(s, await service.get(s, me, guide_id), me)


@router.put("/{guide_id}")
async def update_guide(
    guide_id: str,
    body: service.GuideSpec,
    lenient: bool = False,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    item = await service.update(s, me, guide_id, body, strict=not lenient)
    out = await service.to_dict(s, item, me)
    await s.commit()
    return out


@router.patch("/{guide_id}/meta")
async def guide_meta(
    guide_id: str,
    body: ResourceMeta,
    me: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    item = await service.get(s, me, guide_id)
    access.ensure_edit(me, item, service.KIND)
    await move_to_folder(s, me, item, body)
    out = await service.to_dict(s, item, me)
    await s.commit()
    return out


@router.delete("/{guide_id}", status_code=204)
async def delete_guide(
    guide_id: str, me: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.delete(s, me, guide_id)
    await s.commit()


@router.get("/{guide_id}/export")
async def export_guide(
    guide_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await service.export(s, me, guide_id)


@router.get("/{guide_id}/progress")
async def get_progress(
    guide_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    out = await service.progress(s, me, guide_id)
    await s.commit()
    return out


@router.post("/{guide_id}/start")
async def start_guide(
    guide_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    out = await service.start(s, me, guide_id)
    await s.commit()
    return out


@router.post("/{guide_id}/steps/{step_id}/done")
async def mark_step(
    guide_id: str,
    step_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await service.mark(s, me, guide_id, step_id)
    await s.commit()
    return out


@router.delete("/{guide_id}/steps/{step_id}/done")
async def unmark_step(
    guide_id: str,
    step_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await service.mark(s, me, guide_id, step_id, done=False)
    await s.commit()
    return out


@router.get("/{guide_id}/steps/{step_id}/listen")
async def listen_state(
    guide_id: str,
    step_id: str,
    locale: str = "pl",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Czy dymek ma pokazać ikonę odsłuchu."""
    _, language = await service.speech_of(s, me, guide_id, step_id, locale)
    return {"available": await service.can_listen(language)}


@router.post("/{guide_id}/steps/{step_id}/listen")
async def listen_step(
    guide_id: str,
    step_id: str,
    locale: str = "pl",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    text, language = await service.speech_of(s, me, guide_id, step_id, locale)
    await s.rollback()  # synteza trwa: nie trzymamy transakcji
    return {"audio": base64.b64encode(await service.say(text, language)).decode()}


@router.post("/{guide_id}/reset")
async def reset_guide(
    guide_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    out = await service.reset(s, me, guide_id)
    await s.commit()
    return out
