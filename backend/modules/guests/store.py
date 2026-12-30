# SPDX-License-Identifier: LicenseRef-ABPM
"""Ustawienia, kody i wiersze gości przy elementach: wspólne dla właściciela, logowania i wysyłki."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import codes, crypto
from app.core.db import utcnow
from app.core.filter_expr import FilterGroup
from modules.guests.models import Guest, GuestAccess, GuestGrant, GuestSession

#: klucz wiersza z ustawieniami wspólnymi dla wszystkich elementów
SYSTEM = ("system", "")


class GuestSettings(BaseModel):
    """Ustawienia wspólne, zmieniane w Konfiguracji, w Gościach."""

    model_config = ConfigDict(extra="forbid")

    #: ważność każdego kodu (na prośbę i tworzonego ręcznie)
    code_hours: int = Field(default=24, ge=1, le=8760)
    session_hours: int = Field(default=12, ge=1, le=720)
    #: nowy kod pocztą od razu po zalogowaniu
    send_after_login: bool = False
    #: „Wyślij mi kod” na ekranie logowania
    code_request: bool = True


class RecordSource(BaseModel):
    """Rekordy obiektu jako grupa gości."""

    model_config = ConfigDict(extra="forbid")

    object_id: str = Field(default="", max_length=36)
    email_field: str = Field(default="", max_length=40)
    name_field: str = Field(default="", max_length=40)
    language_field: str = Field(default="", max_length=40)
    #: tylko rekordy spełniające filtr
    filters: FilterGroup = Field(default_factory=FilterGroup)


class SubjectConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: ``{klucz pola formularza: klucz pola obiektu}``, jedyne dane rekordu, które widzi gość
    prefill: dict[str, str] = Field(default_factory=dict, max_length=50)


@dataclass(frozen=True)
class Person:
    """Kto wchodzi pod danym adresem: z katalogu gości, z rekordu obiektu albo z obu."""

    email: str
    name: str
    language: str
    record_id: str | None = None
    person_id: str | None = None


async def settings_of(s: AsyncSession) -> GuestSettings:
    row = await s.get(GuestAccess, SYSTEM)
    return GuestSettings.model_validate(row.config) if row else GuestSettings()


async def config_of(s: AsyncSession, kind: str, subject_id: str) -> SubjectConfig:
    row = await s.get(GuestAccess, (kind, subject_id))
    return SubjectConfig.model_validate(row.config) if row else SubjectConfig()


async def save_config(s: AsyncSession, key: tuple[str, str], config: BaseModel) -> None:
    row = await s.get(GuestAccess, key)
    if row is None:
        row = GuestAccess(kind=key[0], subject_id=key[1], config={})
        s.add(row)
    row.config = config.model_dump()
    await s.flush()


def code_digest(guest_id: str, code: str) -> str:
    return codes.digest(f"{guest_id}:{code}")


def _context(guest_id: str) -> str:
    return f"guest:{guest_id}"


def code_values(guest_id: str, hours: int, now: datetime) -> tuple[str, dict[str, object]]:
    """Nowy kod i wartości kolumn, które go zapisują."""
    code = codes.new_code()
    return code, {
        "code_hash": code_digest(guest_id, code),
        "code_sealed": crypto.seal(code, _context(guest_id))[crypto.SEALED],
        "code_expires_at": now + timedelta(hours=hours),
    }


async def issue_code(s: AsyncSession, guest: Guest, hours: int) -> str:
    """Nowy kod. Licznika błędnych prób i blokady nie rusza: zdejmuje je tylko właściciel."""
    code, values = code_values(guest.id, hours, utcnow())
    for key, value in values.items():
        setattr(guest, key, value)
    await s.flush()
    return code


def current_code(guest: Guest) -> str | None:
    """Ważny kod do pokazania albo wysłania (``None`` = brak, po terminie albo nie da się go odczytać)."""
    if guest.code_sealed is None or guest.code_expires_at is None:
        return None
    if guest.code_expires_at <= utcnow():
        return None
    try:
        return str(crypto.unseal({crypto.SEALED: guest.code_sealed}, _context(guest.id)))
    except ValueError:
        return None


async def queue_send(s: AsyncSession, guest_id: str, *, throttle: timedelta | None) -> bool:
    """Ustawia wysyłkę kodu. ``False`` = do tej osoby prosiliśmy przed chwilą (atomowo, także przy dwóch węzłach)."""
    now = utcnow()
    where = [Guest.id == guest_id]
    if throttle is not None:
        where.append(
            (Guest.send_requested_at.is_(None)) | (Guest.send_requested_at <= now - throttle)
        )
    done = await s.execute(
        update(Guest)
        .where(*where)
        .values(
            send_state="queued",
            send_due_at=now,
            send_tries=0,
            send_error="",
            send_requested_at=now,
        )
    )
    return bool(done.rowcount == 1)  # type: ignore[attr-defined]


async def find_email(s: AsyncSession, kind: str, subject_id: str, email: str) -> Guest | None:
    guest: Guest | None = await s.scalar(
        select(Guest).where(
            Guest.kind == kind, Guest.subject_id == subject_id, Guest.email == email
        )
    )
    return guest


async def adopt(
    s: AsyncSession, kind: str, subject_id: str, person: Person, hours: int
) -> tuple[Guest, bool]:
    """Wiersz gościa dla osoby, która ma dostęp do elementu: ``(gość, czy nowy)``.

    Blokada przy elemencie idzie za osobą i rekordem także po zmianie adresu. Zmiana adresu albo tego, kim jest
    osoba pod adresem, kończy stare sesje i unieważnia kod."""
    mine = await find_email(s, kind, subject_id, person.email)
    same = []
    if person.person_id:
        same.append(Guest.person_id == person.person_id)
    if person.record_id:
        same.append(Guest.record_id == person.record_id)
    before: Guest | None = None
    for condition in same:
        before = await s.scalar(
            select(Guest)
            .where(
                Guest.kind == kind,
                Guest.subject_id == subject_id,
                Guest.email != person.email,
                condition,
            )
            .limit(1)
        )
        if before is not None:
            break
    created = False
    if mine is None and before is not None:
        mine, before = before, None
        mine.email = person.email
        await end_sessions(s, mine.id)
        await issue_code(s, mine, hours)
    elif mine is None:
        mine = Guest(
            kind=kind,
            subject_id=subject_id,
            email=person.email,
            person_id=person.person_id,
            record_id=person.record_id,
        )
        s.add(mine)
        await s.flush()
        await issue_code(s, mine, hours)
        created = True
    elif (mine.person_id, mine.record_id) != (person.person_id, person.record_id):
        await end_sessions(s, mine.id)
        await issue_code(s, mine, hours)
    if before is not None:
        mine.active = mine.active and before.active
        await end_sessions(s, before.id)
        await s.delete(before)
    mine.person_id, mine.record_id = person.person_id, person.record_id
    mine.name, mine.language = person.name, person.language
    await s.flush()
    return mine, created


async def end_sessions(s: AsyncSession, guest_id: str) -> int:
    done = await s.execute(delete(GuestSession).where(GuestSession.guest_id == guest_id))
    return int(done.rowcount)  # type: ignore[attr-defined]


async def drop_rows(s: AsyncSession, *where: object) -> int:
    """Kasuje wiersze gości przy elementach razem z sesjami."""
    mine = select(Guest.id).where(*where)  # type: ignore[arg-type]
    await s.execute(delete(GuestSession).where(GuestSession.guest_id.in_(mine)))
    done = await s.execute(delete(Guest).where(*where))  # type: ignore[arg-type]
    return int(done.rowcount)  # type: ignore[attr-defined]


async def forget(s: AsyncSession, kind: str, subject_id: str) -> None:
    """Element z gośćmi znika: razem z nim dostęp, kody, sesje i ustawienia. Katalog zostaje. Bez ``commit``."""
    await drop_rows(s, Guest.kind == kind, Guest.subject_id == subject_id)
    await s.execute(
        delete(GuestGrant).where(GuestGrant.kind == kind, GuestGrant.subject_id == subject_id)
    )
    await s.execute(
        delete(GuestAccess).where(GuestAccess.kind == kind, GuestAccess.subject_id == subject_id)
    )


async def reseal(s: AsyncSession, batch: int = 500) -> int:
    """Rotacja klucza: kody zaszyfrowane starym kluczem przechodzą na bieżący."""
    changed, last = 0, ""
    while True:
        rows = list(
            await s.scalars(
                select(Guest)
                .where(Guest.id > last, Guest.code_sealed.is_not(None))
                .order_by(Guest.id)
                .limit(batch)
            )
        )
        if not rows:
            return changed
        for row in rows:
            wrapped = {crypto.SEALED: row.code_sealed}
            if crypto.needs_rotation(wrapped):
                row.code_sealed = crypto.rotate(wrapped, _context(row.id))[crypto.SEALED]
                changed += 1
        last = rows[-1].id
        await s.commit()
