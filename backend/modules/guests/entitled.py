# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto ma dostęp do elementu: wskazane osoby, członkowie grup i rekordy z grup opartych o obiekt. Czytane na żywo."""

from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.guests.models import GuestGrant, GuestGroup, GuestMember, GuestPerson
from modules.guests.ports import Records
from modules.guests.store import Person, RecordSource


def _grants(kind: str, subject_id: str) -> Select[GuestGrant]:
    return select(GuestGrant).where(GuestGrant.kind == kind, GuestGrant.subject_id == subject_id)


def covered_ids(kind: str, subject_id: str) -> Select[str]:
    """Id osób z katalogu z dostępem (wprost albo przez grupę), razem z wyłączonymi."""
    grants = _grants(kind, subject_id).subquery()
    direct = select(grants.c.person_id).where(grants.c.person_id != "")
    member = (
        select(GuestMember.person_id)
        .join(grants, grants.c.group_id == GuestMember.group_id)
        .join(GuestGroup, GuestGroup.id == GuestMember.group_id)
        .where(GuestGroup.kind == "list")
    )
    return select(GuestPerson.id).where(GuestPerson.id.in_(direct.union(member)))


async def record_groups(s: AsyncSession, kind: str, subject_id: str) -> list[GuestGroup]:
    """Grupy z rekordów wskazane przy elemencie."""
    ids = select(_grants(kind, subject_id).subquery().c.group_id)
    rows = await s.scalars(
        select(GuestGroup)
        .where(GuestGroup.id.in_(ids), GuestGroup.kind == "records")
        .order_by(GuestGroup.name, GuestGroup.id)
    )
    return list(rows)


def source_of(group: GuestGroup) -> RecordSource:
    return RecordSource.model_validate(group.source)


async def resolve(
    s: AsyncSession, records: Records, kind: str, subject_id: str, email: str
) -> Person | None:
    """Osoba, która wejdzie pod tym adresem, albo ``None``.

    Wyłączony wpis w katalogu zamyka drogę także przez rekord. Gdy adres ma tylko rekordy, musi to być dokładnie
    jeden rekord, bo inaczej nie wiadomo, kto wchodzi."""
    if not email:
        return None
    entry = await s.scalar(select(GuestPerson).where(GuestPerson.email == email))
    if entry is not None and not entry.active:
        return None
    listed = entry is not None and (
        await s.scalar(covered_ids(kind, subject_id).where(GuestPerson.id == entry.id))
    )
    found: dict[str, Person] = {}
    for group in await record_groups(s, kind, subject_id):
        for person in await records.by_email(s, source_of(group), email):
            found.setdefault(str(person.record_id), person)
    one = next(iter(found.values())) if len(found) == 1 else None
    if listed and entry is not None:
        return Person(
            email,
            entry.name or (one.name if one else ""),
            entry.language or (one.language if one else ""),
            one.record_id if one else None,
            entry.id,
        )
    return one
