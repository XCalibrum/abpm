# SPDX-License-Identifier: LicenseRef-ABPM
"""API właściciela: goście jednego elementu. Kto może nimi zarządzać, rozstrzyga port ``subjects``."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from modules.guests import owner
from modules.guests.ports import Subject
from modules.guests.store import AccessConfig
from modules.identity import Principal
from modules.identity.deps import current_user

router = APIRouter(prefix="/guests/{kind}/{subject_id}", tags=["guests"])
#: usługa wyzwalająca albo element dodatku (``x.<dodatek>``)
KIND = r"^(trigger|x\.[a-z][a-z0-9-]{1,13})$"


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


@router.put("/settings")
async def save_settings(
    body: AccessConfig, request: Request, t: Target = Depends(target)
) -> dict[str, Any]:
    records = get_container(request).guests.records
    out = await owner.set_config(t.s, t.actor, t.subject, records, body)
    await t.s.commit()
    return out


@router.post("/sync")
async def sync_records(
    request: Request, offset: int = Query(default=0, ge=0), t: Target = Depends(target)
) -> dict[str, Any]:
    records = get_container(request).guests.records
    out = await owner.sync(t.s, t.actor, t.subject, records, offset)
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


@router.post("", status_code=201)
async def add_guest(body: owner.GuestIn, t: Target = Depends(target)) -> dict[str, Any]:
    guest_id = await owner.add(t.s, t.actor, t.subject, body)
    await t.s.commit()
    return await owner.view(t.s, t.subject, guest_id)


@router.post("/import")
async def import_guests(body: owner.ImportIn, t: Target = Depends(target)) -> dict[str, Any]:
    out = await owner.add_many(t.s, t.actor, t.subject, body)
    await t.s.commit()
    return out


@router.patch("/{guest_id}")
async def change_guest(
    guest_id: str, body: owner.GuestChange, t: Target = Depends(target)
) -> dict[str, Any]:
    await owner.change(t.s, t.actor, t.subject, guest_id, body)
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
