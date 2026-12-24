# SPDX-License-Identifier: LicenseRef-ABPM
"""Dostęp do zasobów: własność i widoczność (``private`` / ``public``).

Zasady: prywatny zasób widzi właściciel i administrator; publiczny mogą oglądać i uruchamiać wszyscy, ale edytuje
tylko właściciel (albo administrator). Sprawdza je serwer — ukrycie przycisku w UI niczego nie zabezpiecza.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Issue, NotFound, ValidationFailed
from modules.identity.service import Permission, Principal

Visibility = Literal["private", "public"]
MAX_TAGS = 10
MAX_TAG = 30


def is_admin(p: Principal) -> bool:
    return p.can(Permission.USER_MANAGE)


def can_view(p: Principal, owner_id: str, visibility: str, resource_id: str | None = None) -> bool:
    """Widzi właściciel, administrator, każdy (zasób publiczny) i wskazani użytkownicy (``resource_id`` na liście
    ``p.shared_ids``)."""
    if is_admin(p) or owner_id == p.user_id:
        return True
    if resource_id is not None and resource_id in p.shared_ids:
        return True  # udostępnienie wprost działa także w cudzym prywatnym folderze
    return visibility == "public" and resource_id not in p.hidden_ids


def can_edit(p: Principal, owner_id: str) -> bool:
    return is_admin(p) or owner_id == p.user_id


def visible_clause(model: Any, p: Principal) -> ColumnElement[bool] | None:
    """Warunek SQL listy zasobów widocznych dla użytkownika (``None`` — bez ograniczeń)."""
    if is_admin(p):
        return None
    shared = model.id.in_(p.shared_ids) if p.shared_ids else None
    public = model.visibility == "public"
    if p.hidden_ids:
        public = and_(public, model.id.not_in(p.hidden_ids))
    clauses = [model.owner_id == p.user_id, public]
    return or_(*clauses, shared) if shared is not None else or_(*clauses)


def ensure_view(p: Principal, resource: Any, kind: str) -> None:
    """Cudzy prywatny zasób wygląda jak nieistniejący (404) — bez ujawniania, że jest."""
    if not can_view(p, resource.owner_id, resource.visibility, resource.id):
        raise NotFound(kind, resource.id)


def ensure_edit(p: Principal, resource: Any, kind: str) -> None:
    ensure_view(p, resource, kind)
    if not can_edit(p, resource.owner_id):
        raise Forbidden()


async def ensure_usable(
    s: AsyncSession,
    p: Principal,
    model: Any,
    ids: Iterable[str | None],
    field: str,
    before: Iterable[str | None] = (),
) -> None:
    """Przy zapisie wolno wskazać tylko zasób, który się widzi. Wskazania zapisane wcześniej zostają (cudza zmiana
    widoczności nie blokuje edycji reszty), a brak zasobu zgłasza kontrola właściwa dla pola."""
    for item_id in set(ids) - set(before):
        row = await s.get(model, item_id) if item_id else None
        if row is not None and not can_view(p, row.owner_id, row.visibility, row.id):
            message = "Wybrany element nie istnieje albo jest prywatny. Wybierz inny."
            raise ValidationFailed(message, [Issue("access.private", message, field)])


async def ensure_bindable(
    s: AsyncSession,
    p: Principal,
    model: Any,
    ids: Iterable[str | None],
    field: str,
    before: Iterable[str | None] = (),
) -> None:
    """Poświadczenie wysyła sekret pod adres elementu (usługi, serwera MCP, źródła wiedzy, brokera), więc podpina je
    tylko ten, kto może je edytować (właściciel, administrator). Widoczność i udostępnienie wystarczą do wyboru w
    elementach właściciela, nie do wysłania sekretu pod własny adres. Wskazania z ``before`` zostają bez sprawdzania:
    wywołujący podaje je tylko wtedy, gdy adres elementu się nie zmienił."""
    await ensure_usable(s, p, model, ids, field, before)
    for item_id in set(ids) - set(before):
        row = await s.get(model, item_id) if item_id else None
        if row is not None and not can_edit(p, row.owner_id):
            message = (
                "To poświadczenie podpina tylko jego właściciel. Wybierz własne poświadczenie."
            )
            raise ValidationFailed(message, [Issue("access.credential_owner", message, field)])


def sharing(resource: Any) -> dict[str, str]:
    return {"owner_id": resource.owner_id, "visibility": resource.visibility}


def normalize_tags(tags: list[str]) -> list[str]:
    """Tagi: małe litery, pojedyncze spacje, bez pustych i powtórzeń, ograniczona długość i liczba."""
    out: list[str] = []
    for raw in tags:
        tag = re.sub(r"\s+", " ", raw.strip().lower())[:MAX_TAG]
        if tag and tag not in out:
            out.append(tag)
    return out[:MAX_TAGS]


def classification(resource: Any) -> dict[str, Any]:
    return {
        "owner_id": resource.owner_id,
        "visibility": resource.visibility,
        "folder_id": resource.folder_id,
        "tags": list(resource.tags or []),
    }
