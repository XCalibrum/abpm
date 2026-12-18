# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto zmienia ikonę elementu (strażnik ``files.icons.GUARDS``, wpinany w ``app.wiring``).

Ikonę zmienia ten, kto może edytować element: uprawnienie rodzaju (to samo, co w API modułu) i własność albo
administrator. Ikonę konta zmienia jego właściciel albo administrator.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, NotFound
from modules import builder, objects, pages, sharing
from modules.identity import Principal, access


async def guard(s: AsyncSession, actor: Principal, kind: str, element_id: str) -> None:
    if kind == "user":
        if actor.user_id != element_id and not access.is_admin(actor):
            raise Forbidden()
        return
    perm = builder.ICON_PERMS.get(kind)
    if perm is None:
        raise NotFound("rodzaj elementu", kind)
    if not actor.can(perm):
        raise Forbidden()
    if access.is_admin(actor):
        return  # administrator edytuje wszystko, ikona bez elementu nikomu nie szkodzi
    if kind in sharing.KINDS:
        await sharing.ensure_edit(s, actor, kind, element_id)
    elif kind == "object":
        access.ensure_edit(actor, await objects.get(s, element_id), "obiekt")
    elif kind == "page":
        access.ensure_edit(actor, await pages.get(s, element_id), "strona")
    else:
        raise NotFound("rodzaj elementu", kind)
