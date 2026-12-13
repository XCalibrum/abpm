# SPDX-License-Identifier: LicenseRef-ABPM
"""API artefaktów: lista wyników uruchomienia i pobranie pliku (dostęp jak do samego uruchomienia)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container
from modules.artifacts import service
from modules.artifacts.models import Artifact
from modules.identity import Principal
from modules.identity.deps import current_user
from modules.runtime import AgentRun, visibility

router = APIRouter(tags=["artifacts"])


async def _visible_run(s: AsyncSession, p: Principal, run_id: str) -> None:
    run = await s.get(AgentRun, run_id)
    if run is None:
        raise NotFound("uruchomienie", run_id)
    await visibility.ensure(s, p, run)


async def _visible_artifact(s: AsyncSession, p: Principal, artifact_id: str) -> None:
    """Cudzy artefakt wygląda jak nieistniejący (404), tak samo jak cudze uruchomienie."""
    art = await s.get(Artifact, artifact_id)
    run = await s.get(AgentRun, art.run_id) if art is not None else None
    if run is None or not await visibility.can_access(s, p, run):
        raise NotFound("plik wyniku", artifact_id)


@router.get("/runs/{run_id}/artifacts")
async def list_artifacts(
    run_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await _visible_run(s, me, run_id)
    return {"items": [service.to_dict(a) for a in await service.for_run(s, run_id)]}


@router.get("/artifacts/{artifact_id}/download")
async def download(
    artifact_id: str,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> FileResponse:
    await _visible_artifact(s, me, artifact_id)
    path, name = await service.file_path(s, get_container(request).runs.runs_dir, artifact_id)
    # zawsze jako załącznik — przeglądarka nie wykona pliku HTML/SVG z wyniku agenta
    return FileResponse(path, filename=name, content_disposition_type="attachment")


IMAGE_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


@router.get("/artifacts/{artifact_id}/preview")
async def preview(
    artifact_id: str,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> FileResponse:
    """Obraz z wyniku agenta do wstawienia jako ``<img>`` (SVG w obrazku nie uruchamia skryptów).

    Dodatkowo CSP odcina skrypty i zasoby także przy otwarciu adresu bezpośrednio w karcie.
    """
    await _visible_artifact(s, me, artifact_id)
    path = (await service.file_path(s, get_container(request).runs.runs_dir, artifact_id))[0]
    media = IMAGE_TYPES.get(path.suffix.lower())
    if media is None:
        raise NotFound("obraz", artifact_id)
    return FileResponse(
        path,
        media_type=media,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )
