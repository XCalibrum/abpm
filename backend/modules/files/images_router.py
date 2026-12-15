# SPDX-License-Identifier: LicenseRef-ABPM
"""API biblioteki zdjęć. Lista i zmiany wymagają ``form.use``, sam obraz jest publiczny (bez logowania)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, page_params
from modules.files import images
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/images", tags=["images"])
use = require(Permission.FORM_USE)


class RenameBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.get("")
async def list_images(
    q: str = "",
    limit: int = 24,
    offset: int = 0,
    _: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 100)
    items, total = await images.search(s, q[:100], limit, offset)
    return {"items": items, "total": total}


@router.post("", status_code=201)
async def upload_image(
    file: UploadFile,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    data = await file.read(images.MAX_IMAGE_BYTES + 1)
    row = await images.add(s, data, file.filename or "", me.user_id)
    await s.commit()
    return images.describe(row)


@router.get("/{image_id}/file")
async def image_file(image_id: str, v: str = "", s: AsyncSession = Depends(db_session)) -> Response:
    """Publiczny obraz. Adres z ``?v=`` (wersja) jest niezmienny, więc może leżeć długo w pamięci przeglądarki."""
    row = await images.get(s, image_id)
    await s.refresh(row, ["data"])
    return Response(
        content=row.data,
        media_type=row.content_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "public, max-age=31536000, immutable" if v else "public, max-age=300",
        },
    )


@router.patch("/{image_id}")
async def rename_image(
    image_id: str,
    body: RenameBody,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    row = await images.rename(s, image_id, body.name, me)
    await s.commit()
    return images.describe(row)


@router.delete("/{image_id}", status_code=204)
async def delete_image(
    image_id: str,
    me: Principal = Depends(use),
    s: AsyncSession = Depends(db_session),
) -> Response:
    await images.delete(s, image_id, me)
    await s.commit()
    return Response(status_code=204)
