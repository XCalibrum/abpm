# SPDX-License-Identifier: LicenseRef-ABPM
"""To, co robi właściciel elementu: lista gości, dodawanie, kody, wysyłka, wyłączanie i ustawienia.

Kody widzi tylko człowiek w tych odpowiedziach. Nie trafiają do logów, audytu, eksportu ani do narzędzi agentów.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import codes
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from modules import audit, mail
from modules.guests import store
from modules.guests.models import Guest, GuestAccess, GuestSession
from modules.guests.ports import Records, Subject
from modules.identity import Principal

#: do jednej osoby nie częściej
SEND_EVERY = timedelta(minutes=1)
MAX_IMPORT = 1000
#: rekordów wczytywanych na listę jednym żądaniem
SYNC_BATCH = 500
MAX_IMPORT_TEXT = 100_000
_LANGUAGE = re.compile(r"([a-z]{2,3}([-_][A-Za-z]{2,4})?)?")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u200e\u200f\u202a-\u202e\u2066-\u2069]+")
_EMAIL_IN_LINE = re.compile(r"[^\s<>,;\"']+@[^\s<>,;\"']+")


class GuestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=320)
    name: str = Field(default="", max_length=200)
    language: str = Field(default="", max_length=12)


class GuestChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=12)
    active: bool | None = None


class ImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: adresy wklejone w dowolnej postaci, po jednym w linii albo po przecinku, opcjonalnie z nazwą
    text: str = Field(min_length=1, max_length=MAX_IMPORT_TEXT)
    language: str = Field(default="", max_length=12)


def _name(raw: str) -> str:
    return _CONTROL.sub(" ", raw).strip()[:200]


def _language(raw: str) -> str:
    value = raw.strip()
    if not _LANGUAGE.fullmatch(value):
        raise ValidationFailed(
            "Popraw dane.", [Issue("guests.language", "Wybierz język z listy.", "language")]
        )
    return value


class InviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: puste = wszyscy włączeni goście
    ids: list[str] = Field(default_factory=list, max_length=100)


def parse(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """``([(email, nazwa)], [niepoprawne fragmenty])`` z wklejonego tekstu, bez powtórzeń."""
    found: dict[str, str] = {}
    bad: list[str] = []
    for line in text.splitlines():
        parts = re.split(r"[,;]", line) if line.count("@") > 1 else [line]
        for part in parts:
            if not part.strip():
                continue
            match = _EMAIL_IN_LINE.search(part)
            try:
                email = mail.normalize_address(match.group(0) if match else part)
            except DomainError:
                bad.append(part.strip()[:200])
                continue
            rest = part[: match.start()] + part[match.end() :] if match else ""
            found.setdefault(email, _name(rest.strip(" \t<>,;\"'()")))
    return list(found.items()), bad


def to_dict(guest: Guest, sessions: int = 0, problem: str = "") -> dict[str, Any]:
    code = store.current_code(guest)
    locked = guest.locked_until if guest.locked_until and guest.locked_until > utcnow() else None
    return {
        "id": guest.id,
        "email": guest.email,
        "name": guest.name,
        "language": guest.language,
        "record_id": guest.record_id,
        #: "" (działa), "gone" (rekord nie istnieje albo nie pasuje), "duplicate" (adres w kilku rekordach)
        "problem": problem,
        "active": guest.active,
        "code": codes.pretty(code) if code else None,
        "code_expires_at": guest.code_expires_at if code else None,
        "locked_until": locked,
        "last_login_at": guest.last_login_at,
        "logged_in": sessions > 0,
        "send_state": guest.send_state,
        "send_error": guest.send_error,
        "sent_at": guest.sent_at,
    }


async def _sessions(s: AsyncSession, ids: Sequence[str]) -> dict[str, int]:
    rows = await s.execute(
        select(GuestSession.guest_id, func.count())
        .where(GuestSession.guest_id.in_(ids), GuestSession.expires_at > utcnow())
        .group_by(GuestSession.guest_id)
    )
    return {str(k): int(v) for k, v in rows.all()}


async def _get(s: AsyncSession, subject: Subject, guest_id: str) -> Guest:
    guest = await s.get(Guest, guest_id, populate_existing=True)
    if guest is None or guest.kind != subject.kind or guest.subject_id != subject.id:
        raise NotFound("gość", guest_id)
    return guest


async def view(s: AsyncSession, subject: Subject, guest_id: str) -> dict[str, Any]:
    guest = await _get(s, subject, guest_id)
    return to_dict(guest, (await _sessions(s, [guest.id])).get(guest.id, 0))


def _need_mail(ready: bool) -> None:
    if not ready:
        raise DomainError(
            "guests.no_mail",
            "Uzupełnij serwer SMTP i adres nadawcy w Ustawieniach, w zakładce Poczta.",
            status_code=422,
        )


def _audit(
    s: AsyncSession, actor: Principal, action: str, subject: Subject, target: str, **data: Any
) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="guest",
        target_id=target,
        data={"subject_kind": subject.kind, "subject_id": subject.id, "name": subject.name, **data},
    )


async def _problem(
    s: AsyncSession, records: Records, config: store.AccessConfig, guest: Guest
) -> str:
    if guest.record_id is None:
        return ""
    people = await records.by_email(s, config, guest.email) if config.object_id else []
    if len(people) > 1:
        return "duplicate"
    return "" if [p.record_id for p in people] == [guest.record_id] else "gone"


async def overview(
    s: AsyncSession, subject: Subject, records: Records, q: str, limit: int, offset: int
) -> dict[str, Any]:
    where = [Guest.kind == subject.kind, Guest.subject_id == subject.id]
    if needle := q.strip():
        where.append(
            Guest.email.icontains(needle, autoescape=True)
            | Guest.name.icontains(needle, autoescape=True)
        )
    total = await s.scalar(select(func.count()).select_from(Guest).where(*where)) or 0
    rows = list(
        await s.scalars(
            select(Guest)
            .where(*where)
            .order_by(func.lower(Guest.name), Guest.email, Guest.id)
            .limit(limit)
            .offset(offset)
        )
    )
    sessions = await _sessions(s, [g.id for g in rows])
    config = await store.access_of(s, subject.kind, subject.id)
    sends = await s.execute(
        select(Guest.send_state, func.count())
        .where(Guest.kind == subject.kind, Guest.subject_id == subject.id, Guest.send_state != "")
        .group_by(Guest.send_state)
    )
    return {
        "items": [
            to_dict(g, sessions.get(g.id, 0), await _problem(s, records, config, g)) for g in rows
        ],
        "total": total,
        "config": config.model_dump(),
        "sends": {"queued": 0, "sent": 0, "error": 0} | {str(k): int(v) for k, v in sends.all()},
    }


async def sync(
    s: AsyncSession, actor: Principal, subject: Subject, records: Records, offset: int
) -> dict[str, Any]:
    """Dokłada na listę rekordy z obiektu (porcjami). Wejście i tak sprawdza rekord na żywo."""
    config = await store.access_of(s, subject.kind, subject.id)
    if not config.object_id:
        return {"added": 0, "next": None}
    await records.check(s, actor, config)
    people, total = await records.page(s, config, SYNC_BATCH, offset)
    rows = await s.scalars(
        select(Guest).where(
            Guest.kind == subject.kind,
            Guest.subject_id == subject.id,
            Guest.email.in_([p.email for p in people]),
        )
    )
    known = {g.email: (g.record_id, g.name, g.language) for g in rows}
    added = 0
    for person in people:
        have = known.get(person.email)
        if have is not None and (
            have[0] is None or have == (person.record_id, person.name, person.language)
        ):
            continue
        same = await records.by_email(s, config, person.email)
        # przy powtórzonym adresie jeden wiersz na liście pokazuje, co poprawić
        if len(same) != 1 and have is not None:
            continue
        _, created = await store.adopt(s, subject.kind, subject.id, person, config.code_hours)
        known[person.email] = (person.record_id, person.name, person.language)
        added += int(created)
    if added:
        _audit(s, actor, "guest.sync", subject, subject.id, added=added)
    following = offset + SYNC_BATCH
    return {"added": added, "next": following if following < total else None}


async def invite(
    s: AsyncSession, actor: Principal, subject: Subject, body: InviteIn, mail_ready: bool
) -> int:
    """Ustawia wysyłkę kodu wielu gościom naraz. Pomija wyłączonych i tych, którym wysłano przed chwilą."""
    _need_mail(mail_ready)
    now = utcnow()
    where = [
        Guest.kind == subject.kind,
        Guest.subject_id == subject.id,
        Guest.active.is_(True),
        (Guest.send_requested_at.is_(None)) | (Guest.send_requested_at <= now - SEND_EVERY),
    ]
    if body.ids:
        where.append(Guest.id.in_(body.ids))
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
    count = int(done.rowcount)  # type: ignore[attr-defined]
    _audit(s, actor, "guest.invite", subject, subject.id, count=count)
    return count


async def set_config(
    s: AsyncSession,
    actor: Principal,
    subject: Subject,
    records: Records,
    body: store.AccessConfig,
) -> dict[str, Any]:
    if body.object_id:
        await records.check(s, actor, body)
    row = await s.get(GuestAccess, (subject.kind, subject.id))
    if row is None:
        row = GuestAccess(kind=subject.kind, subject_id=subject.id, config={})
        s.add(row)
    row.config = body.model_dump()
    logged = {k: v for k, v in row.config.items() if k != "filters"}
    _audit(s, actor, "guest.settings", subject, subject.id, **logged)
    await s.flush()
    return body.model_dump()


#: ustawienia mówiące, skąd są goście (resztę, np. ważność kodu, zmienia tylko człowiek na ekranie)
SOURCE_KEYS = ("object_id", "email_field", "name_field", "language_field", "filters", "prefill")


async def set_source(
    s: AsyncSession,
    actor: Principal,
    subject: Subject,
    records: Records,
    changes: dict[str, Any],
) -> dict[str, Any]:
    """Zmienia samo źródło gości z rekordów, reszta ustawień zostaje. Zwraca źródło, bez listy gości i kodów."""
    now = (await store.access_of(s, subject.kind, subject.id)).model_dump()
    wanted = {k: v for k, v in changes.items() if k in SOURCE_KEYS}
    try:
        body = store.AccessConfig.model_validate({**now, **wanted})
    except ValueError:
        raise ValidationFailed(
            "Popraw źródło gości.",
            [Issue("guests.source", "Niepoprawne pole, filtr albo mapowanie.", "config")],
        ) from None
    saved = await set_config(s, actor, subject, records, body)
    return {k: saved[k] for k in SOURCE_KEYS}


async def _exists(s: AsyncSession, subject: Subject, emails: Sequence[str]) -> set[str]:
    rows = await s.scalars(
        select(Guest.email).where(
            Guest.kind == subject.kind, Guest.subject_id == subject.id, Guest.email.in_(emails)
        )
    )
    return set(rows)


async def _create(
    s: AsyncSession,
    actor: Principal,
    subject: Subject,
    email: str,
    name: str,
    language: str,
    hours: int,
) -> Guest:
    guest = Guest(
        kind=subject.kind,
        subject_id=subject.id,
        email=email,
        name=name,
        language=language,
        created_by=actor.user_id,
    )
    s.add(guest)
    await s.flush()  # id gościa wiąże skrót i szyfrogram kodu
    await store.issue_code(s, guest, hours)
    return guest


async def add(s: AsyncSession, actor: Principal, subject: Subject, body: GuestIn) -> str:
    """Nowy gość od razu ma kod. Zwraca jego id."""
    email = mail.normalize_address(body.email)
    if await _exists(s, subject, [email]):
        raise Conflict("guests.exists", "Ten adres jest już na liście gości.")
    hours = (await store.access_of(s, subject.kind, subject.id)).code_hours
    guest = await _create(
        s, actor, subject, email, _name(body.name), _language(body.language), hours
    )
    _audit(s, actor, "guest.add", subject, guest.id, email=email)
    return guest.id


async def add_many(
    s: AsyncSession, actor: Principal, subject: Subject, body: ImportIn
) -> dict[str, Any]:
    language = _language(body.language)
    entries, bad = parse(body.text)
    if len(entries) > MAX_IMPORT:
        raise ValidationFailed(
            "Za dużo adresów naraz.",
            [Issue("guests.too_many", f"Wklej najwyżej {MAX_IMPORT} adresów.", "text")],
        )
    existing = await _exists(s, subject, [e for e, _ in entries]) if entries else set()
    hours = (await store.access_of(s, subject.kind, subject.id)).code_hours
    added = 0
    for email, name in entries:
        if email not in existing:
            await _create(s, actor, subject, email, name, language, hours)
            added += 1
    if added:
        _audit(s, actor, "guest.import", subject, subject.id, added=added)
    return {"added": added, "existing": len(existing), "invalid": bad[:100], "bad": len(bad)}


async def change(
    s: AsyncSession, actor: Principal, subject: Subject, guest_id: str, body: GuestChange
) -> None:
    guest = await _get(s, subject, guest_id)
    fields = []
    if body.name is not None:
        guest.name = _name(body.name)
        fields.append("name")
    if body.language is not None:
        guest.language = _language(body.language)
        fields.append("language")
    if body.active is not None and body.active != guest.active:
        guest.active = body.active
        fields.append("active")
        if not body.active:
            await store.end_sessions(s, guest.id)
            if guest.send_state == "queued":
                guest.send_state, guest.send_due_at = "", None
    await s.flush()
    _audit(s, actor, "guest.update", subject, guest.id, email=guest.email, fields=fields)


async def remove(s: AsyncSession, actor: Principal, subject: Subject, guest_id: str) -> None:
    guest = await _get(s, subject, guest_id)
    email = guest.email
    await store.end_sessions(s, guest.id)
    await s.delete(guest)
    await s.flush()
    _audit(s, actor, "guest.delete", subject, guest_id, email=email)


async def new_code(s: AsyncSession, actor: Principal, subject: Subject, guest_id: str) -> None:
    guest = await _get(s, subject, guest_id)
    hours = (await store.access_of(s, subject.kind, subject.id)).code_hours
    await store.issue_code(s, guest, hours)
    guest.failures, guest.locked_until = 0, None
    _audit(s, actor, "guest.code", subject, guest.id, email=guest.email)


async def send(
    s: AsyncSession, actor: Principal, subject: Subject, guest_id: str, mail_ready: bool
) -> None:
    """Ustawia wysyłkę bieżącego kodu (nowy powstaje tylko, gdy obecny stracił ważność)."""
    guest = await _get(s, subject, guest_id)
    _need_mail(mail_ready)
    if not guest.active:
        raise DomainError(
            "guests.inactive", "Ten gość jest wyłączony. Najpierw go włącz.", status_code=422
        )
    if not await store.queue_send(s, guest.id, throttle=SEND_EVERY):
        raise DomainError(
            "guests.too_soon", "Kod wysłano przed chwilą. Spróbuj za minutę.", status_code=429
        )
    _audit(s, actor, "guest.send", subject, guest.id, email=guest.email)


async def logout(s: AsyncSession, actor: Principal, subject: Subject, guest_id: str) -> None:
    guest = await _get(s, subject, guest_id)
    ended = await store.end_sessions(s, guest.id)
    _audit(s, actor, "guest.logout", subject, guest.id, email=guest.email, sessions=ended)
