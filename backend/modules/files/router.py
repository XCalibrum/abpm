# SPDX-License-Identifier: LicenseRef-ABPM
"""API plików: dodanie (formularz rekordu) i pobranie z właściwym typem zawartości (podgląd obrazów)."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.files import service
from modules.files.icons_router import router as icons_router
from modules.files.images_router import router as images_router
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(prefix="/files", tags=["files"])

__all__ = ["icons_router", "images_router", "router"]


@router.post("", status_code=201)
async def upload(
    file: UploadFile,
    user: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    data = await file.read(service.MAX_FILE_BYTES + 1)
    stored = await service.save(
        s,
        data,
        file.filename or "plik",
        file.content_type or "application/octet-stream",
        created_by=user.user_id,
    )
    await s.commit()
    return service.ref(stored)


@router.get("/{file_id}")
async def download(
    file_id: str,
    download: bool = False,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    f, data = await service.content_for(s, p, file_id)
    inline = f.content_type in service.INLINE_TYPES and not download
    disposition = "inline" if inline else "attachment"
    return Response(
        content=data,
        media_type=f.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(f.name)}",
            "X-Content-Type-Options": "nosniff",
            # plik z zewnątrz nie wykona skryptu w kontekście aplikacji
            "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'",
            "Cache-Control": "private, max-age=86400, immutable",
        },
    )
