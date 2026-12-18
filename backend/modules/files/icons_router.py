# SPDX-License-Identifier: LicenseRef-ABPM
"""API ikon elementów: mapa wersji, obraz ikony, oryginał do kadrowania, zapis i usunięcie."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.files import icons
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(prefix="/icons", tags=["icons"])

_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "sandbox; default-src 'none'",
}


def _image(ctype: str, data: bytes, cache: str) -> Response:
    return Response(content=data, media_type=ctype, headers={**_HEADERS, "Cache-Control": cache})


@router.get("")
async def list_versions(
    kind: str | None = None,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, int]:
    return await icons.versions(s, kind)


@router.get("/{kind}/{element_id}")
async def get_icon(
    kind: str,
    element_id: str,
    v: str = "",
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    ctype, data = await icons.icon_bytes(s, kind, element_id)
    # adres z wersją (?v=) jest niezmienny, bez niej przeglądarka pyta za każdym razem
    cache = "private, max-age=31536000, immutable" if v else "private, no-cache"
    return _image(ctype, data, cache)


@router.get("/{kind}/{element_id}/source")
async def get_source(
    kind: str,
    element_id: str,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    ctype, data = await icons.source_bytes(s, kind, element_id)
    return _image(ctype, data, "private, no-cache")


@router.get("/{kind}/{element_id}/meta")
async def get_meta(
    kind: str,
    element_id: str,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any] | None:
    return await icons.describe(s, kind, element_id)


@router.put("/{kind}/{element_id}")
async def put_icon(
    kind: str,
    element_id: str,
    icon: UploadFile,
    source: UploadFile | None = None,
    crop: str = Form(""),
    user: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any] | None:
    await icons.ensure_can_edit(s, user, kind, element_id)
    icon_data = await icon.read(icons.MAX_ICON_BYTES + 1)
    source_data = await source.read(icons.MAX_SOURCE_BYTES + 1) if source else b""
    await icons.save_icon(
        s,
        kind,
        element_id,
        icon_data,
        source=source_data,
        crop=crop,
        updated_by=user.user_id,
    )
    await s.commit()
    return await icons.describe(s, kind, element_id)


@router.delete("/{kind}/{element_id}", status_code=204)
async def delete_icon(
    kind: str,
    element_id: str,
    user: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    await icons.ensure_can_edit(s, user, kind, element_id)
    await icons.delete_icon(s, kind, element_id)
    await s.commit()
    return Response(status_code=204)
