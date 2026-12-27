# SPDX-License-Identifier: LicenseRef-ABPM
"""API rozwiązywania adresów stron (A47). Tylko dla zalogowanych, o dostępie decyduje ``service``."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.deps import db_session
from modules.identity import Principal
from modules.identity.deps import current_user
from modules.links import service

router = APIRouter(prefix="/links", tags=["links"])
MAX_REFS = 50


def _external(request: Request) -> Any:
    """Rodzaje z dodatków (``x.<dodatek>.<nazwa>``), podpina ``app.main``."""
    return getattr(request.app.state, "external_kinds", None)


@router.get("/{kind}/{ref}")
async def resolve_one(
    kind: str,
    ref: str,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    found = await service.resolve(s, p, kind, ref, external=_external(request))
    if found is None:
        # jedna odpowiedź na brak, brak dostępu i niejednoznaczny skrót (bez podanej wartości)
        raise DomainError("links.not_found", "Nie znaleziono takiej strony.", status_code=404)
    return found.to_dict()


@router.get("")
async def resolve_many(
    request: Request,
    ref: list[str] = Query(default=[], max_length=MAX_REFS),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nazwy wielu elementów naraz (``ref=rodzaj:identyfikator``). Niedostępne są po prostu pominięte."""
    items: dict[str, Any] = {}
    for entry in dict.fromkeys(ref):
        kind, _, value = entry.partition(":")
        found = await service.resolve(s, p, kind, value, external=_external(request))
        if found is not None:
            items[entry] = found.to_dict()
    return {"items": items}
