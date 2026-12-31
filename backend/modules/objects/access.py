# SPDX-License-Identifier: LicenseRef-ABPM
"""Dostęp do obiektów: te same zasady co przy innych zasobach (``identity.access``), osobno od uprawnień roli.

Widoczny obiekt: właściciel, administrator, wskazani użytkownicy i grupy albo wszyscy (publiczny). Rekordy widocznego
obiektu czyta i zmienia ten, kto ma ``record.view`` albo ``record.manage``. Definicję zmienia tylko właściciel albo
administrator.

Dostępy pośrednie (kto jest „patrzącym”):

* agent: człowiek, który uruchomił przebieg,
* krok procesu: właściciel procesu,
* strona: jej autor (oglądający stronę czytają jej dane bez udostępnienia obiektu).
"""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Issue, NotFound, ValidationFailed
from modules.identity import Principal, User, access, principal_for
from modules.objects.models import ObjectDef

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def can_view(p: Principal, obj: ObjectDef) -> bool:
    return access.can_view(p, obj.owner_id, obj.visibility, obj.id)


def can_edit(p: Principal, obj: ObjectDef) -> bool:
    return access.can_edit(p, obj.owner_id)


def ensure_view(p: Principal, obj: ObjectDef) -> None:
    """Cudzy prywatny obiekt wygląda jak nieistniejący."""
    if not can_view(p, obj):
        raise NotFound("obiekt", obj.id)


def ensure_edit(p: Principal, obj: ObjectDef) -> None:
    ensure_view(p, obj)
    if not can_edit(p, obj):
        raise Forbidden("Definicję obiektu zmienia tylko właściciel albo administrator.")


async def load(s: AsyncSession, p: Principal, object_id: str) -> ObjectDef:
    obj = await s.get(ObjectDef, object_id)
    if obj is None:
        raise NotFound("obiekt", object_id)
    ensure_view(p, obj)
    return obj


async def principal(s: AsyncSession, user_id: str | None) -> Principal | None:
    """Aktywne konto jako patrzący; ``None``, gdy go nie ma (wtedy widać tylko obiekty publiczne)."""
    user = await s.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        return None
    return await principal_for(s, user)


def visible_to(viewer: Principal | None, obj: ObjectDef) -> bool:
    return obj.visibility == "public" if viewer is None else can_view(viewer, obj)


async def ensure_user_view(s: AsyncSession, user_id: str | None, object_id: str) -> None:
    """Dla pracy w tle: czy to konto widzi obiekt (z jego udostępnieniami i grupami)."""
    obj = await s.get(ObjectDef, object_id)
    if obj is None or not visible_to(await principal(s, user_id), obj):
        raise NotFound("obiekt", object_id)


async def hidden_from(s: AsyncSession, viewer: Principal | None) -> frozenset[str]:
    """Identyfikatory obiektów, których patrzący nie widzi."""
    rows = await s.scalars(select(ObjectDef))
    return frozenset(o.id for o in rows if not visible_to(viewer, o))


def referenced(document: Any) -> set[str]:
    """Identyfikatory zapisane gdziekolwiek w definicji (procesu, strony, skilla)."""
    if document is None:
        return set()
    return set(_UUID.findall(json.dumps(document, ensure_ascii=False, default=str)))


async def private_refs(s: AsyncSession, viewer: Principal | None, document: Any) -> list[str]:
    """Obiekty wskazane w definicji, których patrzący nie widzi."""
    ids = referenced(document)
    if not ids:
        return []
    rows = await s.scalars(select(ObjectDef).where(ObjectDef.id.in_(ids)))
    return [o.id for o in rows if not visible_to(viewer, o)]


async def ensure_usable_refs(
    s: AsyncSession, p: Principal, document: Any, field: str, before: Any = None
) -> None:
    """Przy zapisie wolno wskazać tylko widoczny obiekt. Wskazania zapisane wcześniej zostają."""
    new = referenced(document) - referenced(before)
    if new and await private_refs(s, p, list(new)):
        message = "Wybrany obiekt nie istnieje albo jest prywatny. Wybierz inny."
        raise ValidationFailed(message, [Issue("access.private", message, field)])
