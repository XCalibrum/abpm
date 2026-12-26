# SPDX-License-Identifier: LicenseRef-ABPM
"""API biblioteki formularzy. Wymaga ``form.use``: widać swoje i publiczne, zmienia się swoje."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.revision import guarded
from app.deps import db_session, page_params
from modules.form_library import service
from modules.form_library.models import FormTemplate
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    access,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import require

router = APIRouter(
    prefix="/form-templates", tags=["form-templates"], route_class=audited_route(FormTemplate)
)
use = require(Permission.FORM_USE)


@router.get("")
async def list_templates(
    q: str = "",
    scope: Literal["all", "mine", "public"] = "all",
    folder_id: str | None = None,
    fits: str | None = None,
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """``fits=klucz:rodzaj,…`` zostawia szablony pasujące do formularza zadania."""
    limit, offset = page_params(limit, offset, 500)
    items, total = await service.search(
        s,
        me,
        q=q[:100],
        scope=scope,
        folder_id=folder_id,
        fits=None if fits is None else service.parse_fits(fits),
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total}


@router.post("", status_code=201)
async def create_template(
    body: service.TemplateSpec,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    item = await service.create(s, me, body)
    await s.commit()
    return service.to_dict(item, me)


@router.get("/{template_id}")
async def get_template(
    template_id: str,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return service.to_dict(await service.get(s, me, template_id), me)


@router.put("/{template_id}")
async def update_template(
    template_id: str,
    body: service.TemplateSpec,
    base: str | None = Query(default=None, max_length=32),
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    async with guarded(
        s,
        FormTemplate,
        template_id,
        base,
        service.content,
        kind="form_library",
        what=service.KIND,
        subject="Szablon zmienił się",
    ):
        item = await service.update(s, me, template_id, body)
    await s.commit()
    return service.to_dict(item, me)


@router.patch("/{template_id}/meta")
async def template_meta(
    template_id: str,
    body: ResourceMeta,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder (przeciągnięcie kafelka) i widoczność (kłódka na kafelku)."""
    item = await service.get(s, me, template_id)
    access.ensure_edit(me, item, service.KIND)
    await move_to_folder(s, me, item, body)
    await s.commit()
    return service.to_dict(item, me)


@router.delete("/{template_id}", status_code=204)
async def delete_template(
    template_id: str,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.delete(s, me, template_id)
    await s.commit()
