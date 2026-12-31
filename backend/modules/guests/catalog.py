# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog gości i grup oraz ustawienia wspólne. Kodów tu nie ma: powstają osobno przy każdym elemencie."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from modules import audit
from modules.guests import fields, store
from modules.guests.models import (
    Guest,
    GuestGrant,
    GuestGroup,
    GuestMember,
    GuestPerson,
    GuestSession,
)
from modules.guests.ports import Records, Subjects
from modules.identity import Principal

MAX_IMPORT = 1000
MAX_IMPORT_TEXT = 100_000
MAX_MEMBERS = 1000


class PersonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=320)
    name: str = Field(default="", max_length=200)
    language: str = Field(default="", max_length=12)
    groups: list[str] = Field(default_factory=list, max_length=100)


class PersonChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, max_length=320)
    name: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=12)
    active: bool | None = None
    groups: list[str] | None = Field(default=None, max_length=100)


class ImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: adresy wklejone w dowolnej postaci, po jednym w linii albo po przecinku, opcjonalnie z nazwą
    text: str = Field(min_length=1, max_length=MAX_IMPORT_TEXT)
    language: str = Field(default="", max_length=12)
    #: grupa, do której trafiają wklejone osoby (także te już będące w katalogu)
    group_id: str = Field(default="", max_length=36)


class GroupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    kind: Literal["list", "records"] = "list"
    source: store.RecordSource = Field(default_factory=store.RecordSource)


class MembersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str] = Field(min_length=1, max_length=MAX_MEMBERS)


def _audit(s: AsyncSession, actor: Principal, action: str, target: str, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="guest",
        target_id=target,
        data=data,
    )


def _touch(row: GuestPerson | GuestGroup, actor: Principal) -> None:
    """Skład grup leży w osobnej tabeli, więc jego zmianę trzeba odnotować na wpisie ręcznie."""
    row.updated_by = actor.user_id
    row.updated_at = utcnow()


# --- goście -------------------------------------------------------------------------------------------------


def person_dict(row: GuestPerson) -> dict[str, Any]:
    return {
        "id": row.id,
        "email": row.email,
        "name": row.name,
        "language": row.language,
        "active": row.active,
    }


async def get_person(s: AsyncSession, person_id: str) -> GuestPerson:
    row = await s.get(GuestPerson, person_id, populate_existing=True)
    if row is None:
        raise NotFound("gość", person_id)
    return row


async def people(
    s: AsyncSession,
    q: str,
    limit: int,
    offset: int,
    ids: Sequence[str] = (),
    not_in: str = "",
) -> dict[str, Any]:
    where: list[ColumnElement[bool]] = []
    if ids:
        where.append(GuestPerson.id.in_(ids))
    if not_in:
        members = select(GuestMember.person_id).where(GuestMember.group_id == not_in)
        where.append(GuestPerson.id.not_in(members))
    if needle := q.strip():
        where.append(
            GuestPerson.email.icontains(needle, autoescape=True)
            | GuestPerson.name.icontains(needle, autoescape=True)
        )
    total = await s.scalar(select(func.count()).select_from(GuestPerson).where(*where)) or 0
    rows = await s.scalars(
        select(GuestPerson)
        .where(*where)
        .order_by(func.lower(GuestPerson.name), GuestPerson.email, GuestPerson.id)
        .limit(limit)
        .offset(offset)
    )
    return {"items": [person_dict(r) for r in rows], "total": total}


async def _used_by(s: AsyncSession, subjects: Subjects, where: Any) -> list[dict[str, Any]]:
    rows = await s.execute(select(GuestGrant.kind, GuestGrant.subject_id).where(where).distinct())
    out = []
    for kind, subject_id in rows.all():
        subject = await subjects.find(s, kind, subject_id)
        if subject is not None:
            out.append(
                {"kind": kind, "subject_id": subject_id, "name": subject.name, "to": subject.to}
            )
    return sorted(out, key=lambda x: str(x["name"]).lower())


async def person_view(s: AsyncSession, subjects: Subjects, person_id: str) -> dict[str, Any]:
    row = await get_person(s, person_id)
    groups = await s.execute(
        select(GuestGroup.id, GuestGroup.name)
        .join(GuestMember, GuestMember.group_id == GuestGroup.id)
        .where(GuestMember.person_id == person_id)
        .order_by(func.lower(GuestGroup.name))
    )
    return person_dict(row) | {
        "groups": [{"id": i, "name": n} for i, n in groups.all()],
        "used_by": await _used_by(s, subjects, GuestGrant.person_id == person_id),
    }


async def _free_email(s: AsyncSession, address: str) -> None:
    if await s.scalar(select(GuestPerson.id).where(GuestPerson.email == address)):
        raise Conflict("guests.exists", "Gość z tym adresem już jest w katalogu.")


async def _list_groups(s: AsyncSession, ids: Sequence[str]) -> list[str]:
    """Id grup z listą osób, bez powtórzeń. Do grupy z rekordów nie dopisuje się ludzi."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return []
    found = set(
        await s.scalars(
            select(GuestGroup.id).where(GuestGroup.id.in_(wanted), GuestGroup.kind == "list")
        )
    )
    if len(found) != len(wanted):
        raise ValidationFailed(
            "Popraw dane.",
            [Issue("guests.group", "Wybierz grupę z listą osób.", "groups")],
        )
    return wanted


async def add_person(s: AsyncSession, actor: Principal, body: PersonIn) -> str:
    address = fields.email(body.email)
    await _free_email(s, address)
    groups = await _list_groups(s, body.groups)
    row = GuestPerson(
        email=address,
        name=fields.name(body.name),
        language=fields.language(body.language),
        created_by=actor.user_id,
    )
    s.add(row)
    await s.flush()
    s.add_all(GuestMember(group_id=g, person_id=row.id) for g in groups)
    await s.flush()
    _audit(s, actor, "guest.add", row.id, email=address)
    return row.id


async def _end_access(s: AsyncSession, person_id: str) -> None:
    """Sesje i czekające wysyłki wyłączonego gościa przy wszystkich elementach."""
    mine = select(Guest.id).where(Guest.person_id == person_id)
    await s.execute(delete(GuestSession).where(GuestSession.guest_id.in_(mine)))
    await s.execute(
        update(Guest)
        .where(Guest.person_id == person_id, Guest.send_state == "queued")
        .values(send_state="", send_due_at=None)
    )


async def change_person(
    s: AsyncSession, actor: Principal, person_id: str, body: PersonChange
) -> None:
    row = await get_person(s, person_id)
    changed = []
    if body.email is not None and (address := fields.email(body.email)) != row.email:
        await _free_email(s, address)
        row.email = address
        changed.append("email")
        # stary adres traci dostęp od razu, nowy dostanie własny kod
        await _end_access(s, row.id)
    if body.name is not None and fields.name(body.name) != row.name:
        row.name = fields.name(body.name)
        changed.append("name")
    if body.language is not None and body.language != row.language:
        row.language = fields.language(body.language)
        changed.append("language")
    if body.active is not None and body.active != row.active:
        row.active = body.active
        changed.append("active")
        if not body.active:
            await _end_access(s, row.id)
    if body.groups is not None:
        groups = await _list_groups(s, body.groups)
        mine = select(GuestMember.group_id).where(GuestMember.person_id == person_id)
        # widok zapisuje sam i zawsze wysyła grupy: te same nie są zmianą
        if set(groups) != set(await s.scalars(mine)):
            await s.execute(delete(GuestMember).where(GuestMember.person_id == person_id))
            s.add_all(GuestMember(group_id=g, person_id=row.id) for g in groups)
            changed.append("groups")
            _touch(row, actor)
    await s.flush()
    _audit(s, actor, "guest.update", row.id, email=row.email, fields=changed)


async def delete_person(s: AsyncSession, actor: Principal, person_id: str) -> None:
    row = await get_person(s, person_id)
    address = row.email
    await store.drop_rows(s, Guest.person_id == person_id)
    await s.execute(delete(GuestMember).where(GuestMember.person_id == person_id))
    await s.execute(delete(GuestGrant).where(GuestGrant.person_id == person_id))
    await s.delete(row)
    await s.flush()
    _audit(s, actor, "guest.delete", person_id, email=address)


async def import_people(s: AsyncSession, actor: Principal, body: ImportIn) -> dict[str, Any]:
    language = fields.language(body.language)
    entries, bad = fields.parse(body.text)
    if len(entries) > MAX_IMPORT:
        raise ValidationFailed(
            "Za dużo adresów naraz.",
            [Issue("guests.too_many", f"Wklej najwyżej {MAX_IMPORT} adresów.", "text")],
        )
    groups = await _list_groups(s, [body.group_id] if body.group_id else [])
    rows = await s.execute(
        select(GuestPerson.email, GuestPerson.id).where(
            GuestPerson.email.in_([e for e, _ in entries])
        )
    )
    known: dict[str, str] = {str(e): str(i) for e, i in rows.all()}
    added = 0
    ids = []
    for address, person_name in entries:
        if address not in known:
            row = GuestPerson(
                email=address, name=person_name, language=language, created_by=actor.user_id
            )
            s.add(row)
            await s.flush()
            ids.append(row.id)
            added += 1
        else:
            ids.append(known[address])
    for group_id in groups:
        await _join(s, group_id, ids)
    if added or (groups and ids):
        _audit(s, actor, "guest.import", body.group_id or "catalog", added=added)
    return {"added": added, "existing": len(known), "invalid": bad[:100], "bad": len(bad)}


# --- grupy --------------------------------------------------------------------------------------------------


async def get_group(s: AsyncSession, group_id: str) -> GuestGroup:
    row = await s.get(GuestGroup, group_id, populate_existing=True)
    if row is None:
        raise NotFound("grupa gości", group_id)
    return row


async def _counts(s: AsyncSession, ids: Sequence[str]) -> dict[str, int]:
    rows = await s.execute(
        select(GuestMember.group_id, func.count())
        .where(GuestMember.group_id.in_(ids))
        .group_by(GuestMember.group_id)
    )
    return {str(k): int(v) for k, v in rows.all()}


def group_dict(row: GuestGroup, count: int) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "kind": row.kind,
        #: liczba osób, dla grupy z rekordów nieznana z góry
        "count": count if row.kind == "list" else None,
    }


async def groups(
    s: AsyncSession, q: str, limit: int, offset: int, ids: Sequence[str] = (), kind: str = ""
) -> dict[str, Any]:
    where: list[ColumnElement[bool]] = []
    if ids:
        where.append(GuestGroup.id.in_(ids))
    if kind:
        where.append(GuestGroup.kind == kind)
    if needle := q.strip():
        where.append(GuestGroup.name.icontains(needle, autoescape=True))
    total = await s.scalar(select(func.count()).select_from(GuestGroup).where(*where)) or 0
    rows = list(
        await s.scalars(
            select(GuestGroup)
            .where(*where)
            .order_by(func.lower(GuestGroup.name), GuestGroup.id)
            .limit(limit)
            .offset(offset)
        )
    )
    counts = await _counts(s, [r.id for r in rows])
    return {"items": [group_dict(r, counts.get(r.id, 0)) for r in rows], "total": total}


async def group_view(s: AsyncSession, subjects: Subjects, group_id: str) -> dict[str, Any]:
    row = await get_group(s, group_id)
    count = (await _counts(s, [row.id])).get(row.id, 0)
    return group_dict(row, count) | {
        "source": store.RecordSource.model_validate(row.source).model_dump(),
        "used_by": await _used_by(s, subjects, GuestGrant.group_id == group_id),
    }


async def _free_name(s: AsyncSession, value: str, but: str = "") -> str:
    cleaned = fields.name(value)
    if not cleaned:
        raise ValidationFailed(
            "Popraw dane.", [Issue("guests.group_name", "Podaj nazwę grupy.", "name")]
        )
    taken = await s.scalar(
        select(GuestGroup.id).where(
            func.lower(GuestGroup.name) == cleaned.lower(), GuestGroup.id != but
        )
    )
    if taken:
        raise Conflict("guests.group_exists", "Grupa o tej nazwie już istnieje.")
    return cleaned


async def _source(
    s: AsyncSession, actor: Principal, records: Records, body: GroupIn
) -> dict[str, Any]:
    if body.kind != "records":
        return {}
    if not body.source.object_id:
        raise ValidationFailed(
            "Popraw dane.", [Issue("guests.field", "Wybierz obiekt z gośćmi.", "object_id")]
        )
    await records.check(s, actor, body.source, set())
    return body.source.model_dump()


async def add_group(s: AsyncSession, actor: Principal, records: Records, body: GroupIn) -> str:
    row = GuestGroup(
        name=await _free_name(s, body.name),
        description=fields.name(body.description)[:500],
        kind=body.kind,
        source=await _source(s, actor, records, body),
        created_by=actor.user_id,
    )
    s.add(row)
    await s.flush()
    _audit(s, actor, "guest.group_add", row.id, name=row.name, kind=row.kind)
    return row.id


async def change_group(
    s: AsyncSession, actor: Principal, records: Records, group_id: str, body: GroupIn
) -> None:
    """Rodzaj grupy się nie zmienia: lista osób i rekordy to różne rzeczy."""
    row = await get_group(s, group_id)
    if body.kind != row.kind:
        raise ValidationFailed(
            "Popraw dane.", [Issue("guests.kind", "Rodzaju grupy nie można zmienić.", "kind")]
        )
    row.name = await _free_name(s, body.name, row.id)
    row.description = fields.name(body.description)[:500]
    source = await _source(s, actor, records, body)
    changed = source != row.source
    row.source = source
    await s.flush()
    _audit(s, actor, "guest.group_update", row.id, name=row.name, source_changed=changed)


async def delete_group(s: AsyncSession, actor: Principal, group_id: str) -> None:
    row = await get_group(s, group_id)
    name = row.name
    await s.execute(delete(GuestMember).where(GuestMember.group_id == group_id))
    await s.execute(delete(GuestGrant).where(GuestGrant.group_id == group_id))
    await s.delete(row)
    await s.flush()
    _audit(s, actor, "guest.group_delete", group_id, name=name)


async def members(
    s: AsyncSession, group_id: str, q: str, limit: int, offset: int
) -> dict[str, Any]:
    await get_group(s, group_id)
    where = [GuestMember.group_id == group_id]
    if needle := q.strip():
        where.append(
            GuestPerson.email.icontains(needle, autoescape=True)
            | GuestPerson.name.icontains(needle, autoescape=True)
        )
    base = select(GuestPerson).join(GuestMember, GuestMember.person_id == GuestPerson.id)
    total = await s.scalar(select(func.count()).select_from(base.where(*where).subquery())) or 0
    rows = await s.scalars(
        base.where(*where)
        .order_by(func.lower(GuestPerson.name), GuestPerson.email, GuestPerson.id)
        .limit(limit)
        .offset(offset)
    )
    return {"items": [person_dict(r) for r in rows], "total": total}


async def _join(s: AsyncSession, group_id: str, ids: Sequence[str]) -> int:
    have = set(
        await s.scalars(
            select(GuestMember.person_id).where(
                GuestMember.group_id == group_id, GuestMember.person_id.in_(ids)
            )
        )
    )
    new = [i for i in dict.fromkeys(ids) if i not in have]
    s.add_all(GuestMember(group_id=group_id, person_id=i) for i in new)
    await s.flush()
    return len(new)


async def add_members(s: AsyncSession, actor: Principal, group_id: str, body: MembersIn) -> int:
    await _list_groups(s, [group_id])
    found = list(await s.scalars(select(GuestPerson.id).where(GuestPerson.id.in_(body.ids))))
    added = await _join(s, group_id, found)
    if added:
        _touch(await get_group(s, group_id), actor)
    _audit(s, actor, "guest.group_members", group_id, added=added)
    return added


async def remove_member(s: AsyncSession, actor: Principal, group_id: str, person_id: str) -> None:
    _touch(await get_group(s, group_id), actor)
    await s.execute(
        delete(GuestMember).where(
            GuestMember.group_id == group_id, GuestMember.person_id == person_id
        )
    )
    _audit(s, actor, "guest.group_members", group_id, removed=person_id)


# --- ustawienia ---------------------------------------------------------------------------------------------


async def set_settings(
    s: AsyncSession, actor: Principal, body: store.GuestSettings
) -> dict[str, Any]:
    await store.save_config(s, store.SYSTEM, body)
    _audit(s, actor, "guest.settings", "system", **body.model_dump())
    return body.model_dump()
