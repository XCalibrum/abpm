# SPDX-License-Identifier: LicenseRef-ABPM
"""Ostatnie wiersze dziennika aplikacji (``settings.manage``): do zrozumienia błędu u klienta bez dostępu do serwera."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core import memlog
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/logs", tags=["logs"])


@router.get("")
async def recent_logs(
    level: str = "",
    q: str = "",
    limit: int = 200,
    _: Principal = Depends(require(Permission.SETTINGS_MANAGE)),
) -> dict[str, Any]:
    return {
        "items": memlog.recent(level=level[:10], q=q[:100], limit=limit),
        "capacity": memlog.CAPACITY,
    }
