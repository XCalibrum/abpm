# SPDX-License-Identifier: LicenseRef-ABPM
"""API stron. Edycja: ``object.manage``. Oglądanie i dane komponentów: autor, ``object.manage`` albo udostępnienie."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from app.deps import db_session, page_params
from modules.identity import FolderMeta, Permission, Principal, audited_route, move_to_folder
from modules.identity.deps import current_user, require
from modules.pages import data, portable, service
from modules.pages.models import Page
from modules.pages.spec import PageSpec

router = APIRouter(prefix="/pages", tags=["pages"], route_class=audited_route(Page))
manage = require(Permission.OBJECT_MANAGE)


class SharesIn(BaseModel):
    users: list[str] = Field(default_factory=list, max_length=200)
    roles: list[str] = Field(default_factory=list, max_length=20)


@router.get("")
async def list_pages(
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strony widoczne dla zalogowanego: wszystkie dla ``object.manage``, inaczej udostępnione albo własne."""
    limit, offset = page_params(limit, offset, 100)
    rows, total = await service.list_visible(s, me, q[:100], limit, offset)
    return {"items": [service.summary(r) for r in rows], "total": total}


@router.get("/share-targets")
async def share_targets(
    _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Komu można udostępnić stronę: aktywni użytkownicy i role (bez uprawnienia ``user.manage``)."""
    return await service.share_targets(s)


@router.post("/import", status_code=201)
async def import_page(
    body: dict[str, Any], p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Nowa strona z pliku ``abpm.page/1``; obiekty są wskazane kluczem i muszą już istnieć."""
    page = await portable.import_page(s, p, body)
    await s.commit()
    return service.to_dict(page)


@router.post("", status_code=201)
async def create_page(
    body: PageSpec, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    page = await service.create(s, p, body)
    await s.commit()
    return service.to_dict(page)


@router.get("/{page_id}/export")
async def export_page(
    page_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await portable.export_page(s, await service.get(s, page_id))


@router.get("/{page_id}")
async def get_page(
    page_id: str,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.view_for(s, me, page_id)
    can_edit = me.can(Permission.OBJECT_MANAGE)
    # szkic dostaje tylko edytor (``draft=true``), pozostali widzą wersję opublikowaną
    body = service.to_dict(page) if draft and can_edit else service.to_view(page)
    return {**body, "can_edit": can_edit}


@router.patch("/{page_id}/meta")
async def page_meta(
    page_id: str,
    body: FolderMeta,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder strony (przeciągnięcie kafelka)."""
    item = await service.get(s, page_id)
    await move_to_folder(s, p, item, body)
    await s.commit()
    return service.to_dict(item)


@router.put("/{page_id}")
async def update_page(
    page_id: str,
    body: PageSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.update(s, p, page_id, body)
    await s.commit()
    return service.to_dict(page)


@router.delete("/{page_id}", status_code=204)
async def delete_page(
    page_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.delete(s, p, page_id)
    await s.commit()


def _params(raw: str) -> dict[str, str]:
    """Wartości filtrów strony jako JSON ``{"nazwa": "wartość"}``."""
    if not raw:
        return {}
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or len(value) > 20:
            raise ValueError
        return {str(k)[:40]: str(v)[:200] for k, v in value.items()}
    except ValueError:
        raise ValidationFailed(
            "Popraw filtry strony.",
            [Issue("pages.bad_params", "Filtry mają niepoprawny format.", "params")],
        ) from None


@router.get("/{page_id}/components/{component_id}/data")
async def component_data(
    page_id: str,
    component_id: str,
    request: Request,
    params: str = "",
    offset: int = 0,
    draft: bool = False,
    window_from: str = "",
    window_to: str = "",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Dane jednego komponentu (agregacje po stronie serwera). Dostęp jak do samej strony. Oś czasu przyjmuje
    okno widoku ``window_from`` i ``window_to`` (ISO)."""
    page = await service.view_for(s, me, page_id)
    use_draft = draft and me.can(Permission.OBJECT_MANAGE)
    return await data.component_data(
        s,
        service.to_spec(page, draft=use_draft),
        component_id,
        _params(params),
        max(0, offset),
        (_moment(window_from, "window_from"), _moment(window_to, "window_to")),
    )


def _moment(raw: str, path: str) -> datetime | None:
    if not raw:
        return None
    value = data.moment(raw[:40])
    if value is None:
        raise ValidationFailed(
            "Popraw zakres osi czasu.",
            [Issue("pages.bad_window", "Data ma niepoprawny format.", path)],
        )
    return value


@router.get("/{page_id}/components/{component_id}/records/{record_id}")
async def component_record(
    page_id: str,
    component_id: str,
    record_id: str,
    params: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Pełny rekord z osi czasu do podglądu tylko do odczytu. Dostęp jak do strony, rekord musi spełniać filtr
    komponentu. Odczyt trafia do audytu."""
    page = await service.view_for(s, me, page_id)
    use_draft = draft and me.can(Permission.OBJECT_MANAGE)
    out = await data.record_detail(
        s,
        service.to_spec(page, draft=use_draft),
        component_id,
        record_id,
        _params(params),
        actor_id=me.user_id,
    )
    await s.commit()
    return out


@router.get("/{page_id}/shares")
async def get_shares(
    page_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get(s, page_id)
    return await service.shares_of(s, page_id)


@router.put("/{page_id}/shares")
async def put_shares(
    page_id: str,
    body: SharesIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await service.set_shares(s, p, page_id, body.users, body.roles)
    await s.commit()
    return out


class PublishIn(BaseModel):
    note: str = Field(default="", max_length=500)


@router.post("/{page_id}/publish")
async def publish_page(
    page_id: str,
    body: PublishIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.publish(s, p, page_id, body.note)
    await s.commit()
    return service.to_dict(page)


@router.post("/{page_id}/versions/{version}/restore")
async def restore_page_version(
    page_id: str,
    version: int,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.restore(s, p, page_id, version)
    await s.commit()
    return service.to_dict(page)


@router.post("/{page_id}/discard-draft")
async def discard_page_draft(
    page_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    page = await service.discard_draft(s, p, page_id)
    await s.commit()
    return service.to_dict(page)


@router.get("/{page_id}/versions")
async def list_versions(
    page_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    page = await service.get(s, page_id)
    rows = await service.versions(s, page_id)
    return {
        "published_version": page.published_version,
        "items": [
            {"version": v.version, "note": v.note, "created_at": v.created_at.isoformat()}
            for v in rows
        ],
    }
