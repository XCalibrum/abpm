# SPDX-License-Identifier: LicenseRef-ABPM
"""API dyktowania. Instaluje i usuwa administrator (``settings.manage``), dyktuje każdy zalogowany."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request

from app.core.errors import DomainError
from app.deps import get_container
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.voice.service import MAX_BYTES, Voice

router = APIRouter(prefix="/voice", tags=["voice"])
manage = require(Permission.SETTINGS_MANAGE)


def get_voice(request: Request) -> Voice:
    state = request.app.state
    if getattr(state, "voice", None) is None:
        state.voice = Voice(Path(get_container(request).settings.data_dir))
    return state.voice  # type: ignore[no-any-return]


@router.get("/status")
async def status(
    voice: Voice = Depends(get_voice), _: Principal = Depends(current_user)
) -> dict[str, Any]:
    return voice.status()


@router.post("/install", status_code=202)
async def install(
    voice: Voice = Depends(get_voice), _: Principal = Depends(manage)
) -> dict[str, Any]:
    voice.install()
    return voice.status()


@router.delete("/install")
async def remove(
    voice: Voice = Depends(get_voice), _: Principal = Depends(manage)
) -> dict[str, Any]:
    await voice.remove()
    return voice.status()


@router.post("/transcribe")
async def transcribe(
    request: Request, voice: Voice = Depends(get_voice), _: Principal = Depends(current_user)
) -> dict[str, str]:
    """Treść żądania to WAV 16 kHz mono PCM16. Nagranie nie jest zapisywane."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise DomainError("voice.too_long", "Nagranie jest za długie.", status_code=413)
    return {"text": await voice.transcribe(bytes(data))}
