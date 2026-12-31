# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto ma dostęp do elementu: wskazane osoby i członkowie wskazanych grup. Czytane na żywo."""

from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.guests.models import GuestGrant, GuestMember, GuestPerson
from modules.guests.store import Person


def covered_ids(kind: str, subject_id: str) -> Select[str]:
    """Id osób z katalogu z dostępem (wprost albo przez grupę), razem z wyłączonymi."""
    grants = (
        select(GuestGrant)
        .where(GuestGrant.kind == kind, GuestGrant.subject_id == subject_id)
        .subquery()
    )
    direct = select(grants.c.person_id).where(grants.c.person_id != "")
    member = select(GuestMember.person_id).join(grants, grants.c.group_id == GuestMember.group_id)
    return select(GuestPerson.id).where(GuestPerson.id.in_(direct.union(member)))


async def resolve(s: AsyncSession, kind: str, subject_id: str, email: str) -> Person | None:
    """Osoba, która wejdzie pod tym adresem, albo ``None``."""
    if not email:
        return None
    entry = await s.scalar(
        select(GuestPerson).where(
            GuestPerson.email == email,
            GuestPerson.active.is_(True),
            GuestPerson.id.in_(covered_ids(kind, subject_id)),
        )
    )
    return Person(email, entry.name, entry.language, entry.id) if entry else None
