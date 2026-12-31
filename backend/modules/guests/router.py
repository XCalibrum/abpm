# SPDX-License-Identifier: LicenseRef-ABPM
"""API gości: przy elemencie (``/guests``, rozstrzyga port ``subjects``) i katalog (``/guest-catalog``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.deps import db_session, get_container
from modules.guests import catalog, owner, store
from modules.guests.models import GuestGroup, GuestPerson
from modules.guests.ports import Subject
from modules.identity import Permission, Principal, audited_route
from modules.identity.deps import current_user, require

router = APIRouter(prefix="/guests/{kind}/{subject_id}", tags=["guests"])
catalog_router = APIRouter(
    prefix="/guest-catalog",
    tags=["guests"],
    route_class=audited_route(GuestPerson, GuestGroup),
)
#: usługa wyzwalająca albo element dodatku (``x.<dodatek>``)
KIND = r"^(trigger|x\.[a-z][a-z0-9-]{1,13})$"

manage = require(Permission.GUEST_MANAGE)
#: kto wskazuje gości przy swoich elementach, widzi katalog, ale go nie zmienia
_READERS = (
    Permission.GUEST_MANAGE,
    Permission.TRIGGER_MANAGE,
    Permission.OBJECT_MANAGE,
    Permission.PROCESS_MANAGE,
)


async def reader(p: Principal = Depends(current_user)) -> Principal:
    if not any(p.can(x) for x in _READERS):
        raise DomainError("guests.forbidden", "Brak dostępu do listy gości.", status_code=403)
    return p


class Target:
    def __init__(self, subject: Subject, actor: Principal, s: AsyncSession) -> None:
        self.subject, self.actor, self.s = subject, actor, s


async def target(
    request: Request,
    kind: str = Path(pattern=KIND),
    subject_id: str = Path(max_length=36),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Target:
    subject = await get_container(request).guests.subjects.owned(s, p, kind, subject_id)
    return Target(subject, p, s)


@router.get("")
async def list_guests(
    request: Request,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    t: Target = Depends(target),
) -> dict[str, Any]:
    records = get_container(request).guests.records
    out = await owner.overview(t.s, t.subject, records, q, limit, offset)
    out["mail_ready"] = await get_container(request).guests.mailer.ready(t.s)
    return out


@router.put("/access")
async def save_access(
    body: owner.AccessIn, request: Request, t: Target = Depends(target)
) -> dict[str, Any]:
    records = get_container(request).guests.records
    out = await owner.set_access(t.s, t.actor, t.subject, records, body)
    await t.s.commit()
    return out


@router.post("/sync")
async def sync_guests(
    request: Request,
    source: int = Query(default=0, ge=0),
    offset: int = Query(default=0, ge=0),
    t: Target = Depends(target),
) -> dict[str, Any]:
    records = get_container(request).guests.records
    cursor = owner.Cursor(source=source, offset=offset)
    out = await owner.sync(t.s, t.actor, t.subject, records, cursor)
    await t.s.commit()
    return out


@router.post("/invite", status_code=202)
async def invite_guests(
    body: owner.InviteIn, request: Request, t: Target = Depends(target)
) -> dict[str, Any]:
    guests = get_container(request).guests
    ready = await guests.mailer.ready(t.s)
    count = await owner.invite(t.s, t.actor, t.subject, body, ready)
    await t.s.commit()
    guests.kick()
    return {"queued": count}


@router.patch("/{guest_id}")
async def block_guest(
    guest_id: str, body: owner.BlockIn, t: Target = Depends(target)
) -> dict[str, Any]:
    await owner.block(t.s, t.actor, t.subject, guest_id, body)
    await t.s.commit()
    return await owner.view(t.s, t.subject, guest_id)


@router.delete("/{guest_id}", status_code=204)
async def delete_guest(guest_id: str, t: Target = Depends(target)) -> None:
    await owner.remove(t.s, t.actor, t.subject, guest_id)
    await t.s.commit()


@router.post("/{guest_id}/code")
async def new_code(guest_id: str, t: Target = Depends(target)) -> dict[str, Any]:
    await owner.new_code(t.s, t.actor, t.subject, guest_id)
    await t.s.commit()
    return await owner.view(t.s, t.subject, guest_id)


@router.post("/{guest_id}/send", status_code=202)
async def send_code(guest_id: str, request: Request, t: Target = Depends(target)) -> dict[str, Any]:
    guests = get_container(request).guests
    await owner.send(t.s, t.actor, t.subject, guest_id, await guests.mailer.ready(t.s))
    await t.s.commit()
    out = await owner.view(t.s, t.subject, guest_id)
    guests.kick()
    return out


@router.post("/{guest_id}/logout", status_code=204)
async def logout_guest(guest_id: str, t: Target = Depends(target)) -> None:
    await owner.logout(t.s, t.actor, t.subject, guest_id)
    await t.s.commit()


# --- katalog ------------------------------------------------------------------------------------------------


def _ids(raw: str) -> list[str]:
    return [x for x in raw.split(",") if x][:200]


@catalog_router.get("/people")
async def list_people(
    q: str = Query(default="", max_length=200),
    ids: str = Query(default="", max_length=8000),
    not_in: str = Query(default="", max_length=36),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(reader),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await catalog.people(s, q, limit, offset, _ids(ids), not_in)


@catalog_router.post("/people", status_code=201)
async def add_person(
    body: catalog.PersonIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    person_id = await catalog.add_person(s, p, body)
    await s.commit()
    return await catalog.person_view(s, get_container(request).guests.subjects, person_id)


@catalog_router.post("/people/import")
async def import_people(
    body: catalog.ImportIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await catalog.import_people(s, p, body)
    await s.commit()
    return out


@catalog_router.get("/people/{person_id}")
async def get_person(
    person_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await catalog.person_view(s, get_container(request).guests.subjects, person_id)


@catalog_router.patch("/people/{person_id}")
async def change_person(
    person_id: str,
    body: catalog.PersonChange,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await catalog.change_person(s, p, person_id, body)
    await s.commit()
    return await catalog.person_view(s, get_container(request).guests.subjects, person_id)


@catalog_router.delete("/people/{person_id}", status_code=204)
async def delete_person(
    person_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await catalog.delete_person(s, p, person_id)
    await s.commit()


@catalog_router.get("/groups")
async def list_groups(
    q: str = Query(default="", max_length=200),
    ids: str = Query(default="", max_length=8000),
    kind: str = Query(default="", max_length=8),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(reader),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await catalog.groups(s, q, limit, offset, _ids(ids), kind)


@catalog_router.post("/groups", status_code=201)
async def add_group(
    body: catalog.GroupIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    guests = get_container(request).guests
    group_id = await catalog.add_group(s, p, guests.records, body)
    await s.commit()
    return await catalog.group_view(s, guests.subjects, group_id)


@catalog_router.get("/groups/{group_id}")
async def get_group(
    group_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await catalog.group_view(s, get_container(request).guests.subjects, group_id)


@catalog_router.put("/groups/{group_id}")
async def change_group(
    group_id: str,
    body: catalog.GroupIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    guests = get_container(request).guests
    await catalog.change_group(s, p, guests.records, group_id, body)
    await s.commit()
    return await catalog.group_view(s, guests.subjects, group_id)


@catalog_router.delete("/groups/{group_id}", status_code=204)
async def delete_group(
    group_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await catalog.delete_group(s, p, group_id)
    await s.commit()


@catalog_router.get("/groups/{group_id}/members")
async def list_members(
    group_id: str,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await catalog.members(s, group_id, q, limit, offset)


@catalog_router.post("/groups/{group_id}/members")
async def add_members(
    group_id: str,
    body: catalog.MembersIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    added = await catalog.add_members(s, p, group_id, body)
    await s.commit()
    return {"added": added}


@catalog_router.delete("/groups/{group_id}/members/{person_id}", status_code=204)
async def remove_member(
    group_id: str,
    person_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await catalog.remove_member(s, p, group_id, person_id)
    await s.commit()


@catalog_router.get("/settings")
async def get_settings(
    request: Request, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    ready = await get_container(request).guests.mailer.ready(s)
    return (await store.settings_of(s)).model_dump() | {"mail_ready": ready}


@catalog_router.put("/settings")
async def save_settings(
    body: store.GuestSettings,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await catalog.set_settings(s, p, body)
    await s.commit()
    return out | {"mail_ready": await get_container(request).guests.mailer.ready(s)}
