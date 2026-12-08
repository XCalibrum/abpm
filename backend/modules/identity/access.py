# SPDX-License-Identifier: LicenseRef-ABPM
"""Dostęp do zasobów: własność i widoczność (``private`` / ``public``).

Zasady: prywatny zasób widzi właściciel i administrator; publiczny mogą oglądać i uruchamiać wszyscy, ale edytuje
tylko właściciel (albo administrator). Sprawdza je serwer — ukrycie przycisku w UI niczego nie zabezpiecza.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from sqlalchemy import ColumnElement, or_

from app.core.errors import Forbidden, NotFound
from modules.identity.service import Permission, Principal

Visibility = Literal["private", "public"]
MAX_TAGS = 10
MAX_TAG = 30


def is_admin(p: Principal) -> bool:
    return p.can(Permission.USER_MANAGE)


def can_view(p: Principal, owner_id: str, visibility: str) -> bool:
    return is_admin(p) or owner_id == p.user_id or visibility == "public"


def can_edit(p: Principal, owner_id: str) -> bool:
    return is_admin(p) or owner_id == p.user_id


def visible_clause(model: Any, p: Principal) -> ColumnElement[bool] | None:
    """Warunek SQL listy zasobów widocznych dla użytkownika (``None`` — bez ograniczeń)."""
    if is_admin(p):
        return None
    return or_(model.owner_id == p.user_id, model.visibility == "public")


def ensure_view(p: Principal, resource: Any, kind: str) -> None:
    """Cudzy prywatny zasób wygląda jak nieistniejący (404) — bez ujawniania, że jest."""
    if not can_view(p, resource.owner_id, resource.visibility):
        raise NotFound(kind, resource.id)


def ensure_edit(p: Principal, resource: Any, kind: str) -> None:
    ensure_view(p, resource, kind)
    if not can_edit(p, resource.owner_id):
        raise Forbidden()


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
