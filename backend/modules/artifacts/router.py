# SPDX-License-Identifier: LicenseRef-ABPM
"""API artefaktów: lista wyników uruchomienia i pobranie pliku."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from modules.artifacts import service
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(tags=["artifacts"])


@router.get("/runs/{run_id}/artifacts")
async def list_artifacts(
    run_id: str, _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {"items": [service.to_dict(a) for a in await service.for_run(s, run_id)]}


@router.get("/artifacts/{artifact_id}/download")
async def download(
    artifact_id: str,
    request: Request,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> FileResponse:
    path, name = await service.file_path(s, get_container(request).runs.runs_dir, artifact_id)
    # zawsze jako załącznik — przeglądarka nie wykona pliku HTML/SVG z wyniku agenta
    return FileResponse(path, filename=name, content_disposition_type="attachment")
