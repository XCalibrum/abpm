# SPDX-License-Identifier: LicenseRef-ABPM
"""To, co robi właściciel elementu: kto ma dostęp, lista gości z kodami, zaproszenia i blokady.

Kody widzi tylko człowiek w tych odpowiedziach. Nie trafiają do logów, audytu, eksportu ani do narzędzi agentów.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import codes
from app.core.db import utcnow
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from modules import audit
from modules.guests import catalog, entitled, store
from modules.guests.models import Guest, GuestGrant, GuestGroup, GuestPerson, GuestSession
from modules.guests.ports import Records, Subject
from modules.identity import Permission, Principal

#: do jednej osoby nie częściej
SEND_EVERY = timedelta(minutes=1)
#: gości dokładanych na listę jednym żądaniem
SYNC_BATCH = 500
MAX_GRANTS = 1000


class AccessIn(BaseModel):
    """Kto ma dostęp do elementu i które pola formularza wypełnia rekord gościa."""

    model_config = ConfigDict(extra="forbid")

    people: list[str] = Field(default_factory=list, max_length=MAX_GRANTS)
    groups: list[str] = Field(default_factory=list, max_length=100)
    prefill: dict[str, str] = Field(default_factory=dict, max_length=50)


class BlockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: ``False`` blokuje gościa tylko przy tym elemencie
    active: bool


class InviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str] = Field(default_factory=list, max_length=MAX_GRANTS)
    #: wszyscy włączeni goście elementu
    all: bool = False


class Cursor(BaseModel):
    #: 0 = katalog, dalej kolejne grupy z rekordów
    source: int = 0
    offset: int = 0


def to_dict(guest: Guest, sessions: int = 0, problem: str = "") -> dict[str, Any]:
    code = store.current_code(guest)
    locked = guest.locked_until if guest.locked_until and guest.locked_until > utcnow() else None
    return {
        "id": guest.id,
        "email": guest.email,
        "name": guest.name,
        "language": guest.language,
        "person_id": guest.person_id,
        "record_id": guest.record_id,
        #: "" (działa), "gone" (bez dostępu), "disabled" (wyłączony w Gościach), "duplicate" (adres w kilku rekordach)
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


async def _problem(s: AsyncSession, records: Records, guest: Guest) -> str:
    person = await entitled.resolve(s, records, guest.kind, guest.subject_id, guest.email)
    if person is not None and (person.person_id, person.record_id) == (
        guest.person_id,
        guest.record_id,
    ):
        return ""
    off = await s.scalar(
        select(GuestPerson.id).where(
            GuestPerson.email == guest.email, GuestPerson.active.is_(False)
        )
    )
    if off:
        return "disabled"
    found: set[str] = set()
    for group in await entitled.record_groups(s, guest.kind, guest.subject_id):
        for match in await records.by_email(s, entitled.source_of(group), guest.email):
            found.add(str(match.record_id))
    if len(found) > 1:
        return "duplicate"
    # dostęp jest, tylko wiersz jeszcze go nie odzwierciedla (np. doszedł rekord): naprawi go wejście
    return "" if person is not None else "gone"


async def access_view(s: AsyncSession, subject: Subject) -> dict[str, Any]:
    rows = list(
        await s.scalars(
            select(GuestGrant).where(
                GuestGrant.kind == subject.kind, GuestGrant.subject_id == subject.id
            )
        )
    )
    config = await store.config_of(s, subject.kind, subject.id)
    record_groups = await entitled.record_groups(s, subject.kind, subject.id)
    return {
        "people": [r.person_id for r in rows if r.person_id],
        "groups": [r.group_id for r in rows if r.group_id],
        "prefill": config.prefill,
        #: obiekty grup z rekordów, z których można wypełniać formularz
        "objects": list(dict.fromkeys(entitled.source_of(g).object_id for g in record_groups)),
    }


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
    sends = await s.execute(
        select(Guest.send_state, func.count())
        .where(Guest.kind == subject.kind, Guest.subject_id == subject.id, Guest.send_state != "")
        .group_by(Guest.send_state)
    )
    return {
        "items": [to_dict(g, sessions.get(g.id, 0), await _problem(s, records, g)) for g in rows],
        "total": total,
        "access": await access_view(s, subject),
        "sends": {"queued": 0, "sent": 0, "error": 0} | {str(k): int(v) for k, v in sends.all()},
    }


async def _prune(s: AsyncSession, subject: Subject) -> None:
    """Zdejmuje z listy osoby, którym zabrano dostęp. Zablokowane zostają, żeby blokada nie przepadła."""
    covered = entitled.covered_ids(subject.kind, subject.id)
    where = [
        Guest.kind == subject.kind,
        Guest.subject_id == subject.id,
        Guest.active.is_(True),
        (Guest.person_id.is_(None)) | (Guest.person_id.not_in(covered)),
    ]
    if await entitled.record_groups(s, subject.kind, subject.id):
        # czy rekord nadal pasuje, pokazuje lista, a o wejściu i tak rozstrzyga odczyt na żywo
        where.append(Guest.record_id.is_(None))
    await store.drop_rows(s, *where)


async def set_access(
    s: AsyncSession, actor: Principal, subject: Subject, records: Records, body: AccessIn
) -> dict[str, Any]:
    before = await access_view(s, subject)
    people = list(dict.fromkeys(body.people))
    groups = list(dict.fromkeys(body.groups))
    known = set(await s.scalars(select(GuestPerson.id).where(GuestPerson.id.in_(people))))
    rows = list(await s.scalars(select(GuestGroup).where(GuestGroup.id.in_(groups))))
    if len(known) != len(people) or len(rows) != len(groups):
        raise ValidationFailed(
            "Popraw dostęp.",
            [Issue("guests.unknown", "Wybranego gościa albo grupy już nie ma.", "access")],
        )
    sources = [entitled.source_of(g) for g in rows if g.kind == "records"]
    # grupa z rekordów wpuszcza ich właścicieli i pokazuje adresy: dodaje ją ktoś, kto te rekordy może czytać
    for group in rows:
        if group.kind == "records" and group.id not in before["groups"]:
            await records.check(s, actor, entitled.source_of(group), set())
    if body.prefill and body.prefill != before["prefill"]:
        await _check_prefill(s, actor, records, sources, set(body.prefill.values()))
    await s.execute(
        delete(GuestGrant).where(
            GuestGrant.kind == subject.kind, GuestGrant.subject_id == subject.id
        )
    )
    s.add_all(GuestGrant(kind=subject.kind, subject_id=subject.id, person_id=i) for i in people)
    s.add_all(GuestGrant(kind=subject.kind, subject_id=subject.id, group_id=i) for i in groups)
    await s.flush()
    prefill = body.prefill if sources else {}
    await store.save_config(s, (subject.kind, subject.id), store.SubjectConfig(prefill=prefill))
    await _prune(s, subject)
    _audit(
        s,
        actor,
        "guest.access",
        subject,
        subject.id,
        people=len(people),
        groups=groups,
        prefill=prefill,
    )
    return await access_view(s, subject)


async def _check_prefill(
    s: AsyncSession,
    actor: Principal,
    records: Records,
    sources: list[store.RecordSource],
    keys: set[str],
) -> None:
    """Każde wypełniane pole musi być jawnym polem obiektu którejś z wybranych grup."""
    missing = set(keys)
    for source in sources:
        for key in list(missing):
            try:
                await records.check(s, actor, source, {key})
            except ValidationFailed:
                continue
            missing.discard(key)
    if missing:
        raise ValidationFailed(
            "Popraw dostęp.",
            [Issue("guests.field", "Wybierz jawne pole z obiektu wybranej grupy.", "prefill")],
        )


async def sync(
    s: AsyncSession, actor: Principal, subject: Subject, records: Records, cursor: Cursor
) -> dict[str, Any]:
    """Dokłada na listę wszystkich z dostępem (porcjami). O wejściu i tak rozstrzyga odczyt na żywo."""
    if cursor.source == 0 and cursor.offset == 0:
        await _prune(s, subject)
    groups = await entitled.record_groups(s, subject.kind, subject.id)
    hours = (await store.settings_of(s)).code_hours
    people: list[store.Person] = []
    total = 0
    if cursor.source == 0:
        covered = entitled.covered_ids(subject.kind, subject.id)
        where = [GuestPerson.id.in_(covered), GuestPerson.active.is_(True)]
        total = await s.scalar(select(func.count()).select_from(GuestPerson).where(*where)) or 0
        rows = await s.scalars(
            select(GuestPerson)
            .where(*where)
            .order_by(GuestPerson.id)
            .limit(SYNC_BATCH)
            .offset(cursor.offset)
        )
        people = [store.Person(r.email, r.name, r.language, None, r.id) for r in rows]
    elif cursor.source <= len(groups):
        source = entitled.source_of(groups[cursor.source - 1])
        people, total = await records.page(s, source, SYNC_BATCH, cursor.offset)
    known = {
        g.email: g
        for g in await s.scalars(
            select(Guest).where(
                Guest.kind == subject.kind,
                Guest.subject_id == subject.id,
                Guest.email.in_([p.email for p in people]),
            )
        )
    }
    added = 0
    for person in people:
        have = known.get(person.email)
        if not groups:
            # sam katalog: wiadomo, kto to, bez dodatkowych odczytów
            resolved: store.Person | None = person
        else:
            resolved = await entitled.resolve(s, records, subject.kind, subject.id, person.email)
        if resolved is None:
            # przy powtórzonym adresie jeden wiersz na liście pokazuje, co poprawić
            if have is not None or person.record_id is None:
                continue
            resolved = person
        if have is not None and (
            have.person_id,
            have.record_id,
            have.name,
            have.language,
        ) == (resolved.person_id, resolved.record_id, resolved.name, resolved.language):
            continue
        known[person.email], created = await store.adopt(
            s, subject.kind, subject.id, resolved, hours
        )
        added += int(created)
    if added:
        _audit(s, actor, "guest.sync", subject, subject.id, added=added)
    following: dict[str, int] | None = None
    if cursor.offset + SYNC_BATCH < total:
        following = {"source": cursor.source, "offset": cursor.offset + SYNC_BATCH}
    elif cursor.source < len(groups):
        following = {"source": cursor.source + 1, "offset": 0}
    return {"added": added, "next": following}


async def invite(
    s: AsyncSession, actor: Principal, subject: Subject, body: InviteIn, mail_ready: bool
) -> int:
    """Ustawia wysyłkę kodu wybranym albo wszystkim. Pomija zablokowanych i tych, którym wysłano przed chwilą."""
    _need_mail(mail_ready)
    if not body.ids and not body.all:
        raise ValidationFailed(
            "Wybierz odbiorców.",
            [Issue("guests.nobody", "Zaznacz, komu wysłać zaproszenia.", "ids")],
        )
    now = utcnow()
    where = [
        Guest.kind == subject.kind,
        Guest.subject_id == subject.id,
        Guest.active.is_(True),
        (Guest.send_requested_at.is_(None)) | (Guest.send_requested_at <= now - SEND_EVERY),
    ]
    if not body.all:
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


#: ustawienia mówiące, skąd są goście z rekordów
SOURCE_KEYS = ("object_id", "email_field", "name_field", "language_field", "filters")


async def set_source(
    s: AsyncSession,
    actor: Principal,
    subject: Subject,
    records: Records,
    changes: dict[str, Any],
) -> dict[str, Any]:
    """Dostęp dla narzędzi agentów: grupa z rekordów tej usługi, wskazane grupy i pola z rekordu.

    Osób z katalogu narzędzie nie dodaje ani nie usuwa. Zwraca dostęp bez listy gości i kodów."""
    access = await access_view(s, subject)
    groups: list[str] = list(access["groups"])
    if "group_ids" in changes:
        groups = [str(i) for i in changes["group_ids"] or []]
    wanted = {k: v for k, v in changes.items() if k in SOURCE_KEYS}
    own_name = f"{subject.name[:180]} (rekordy)"
    own = await s.scalar(
        select(GuestGroup).where(GuestGroup.name == own_name, GuestGroup.kind == "records")
    )
    if wanted:
        p_records = {g.id for g in await entitled.record_groups(s, subject.kind, subject.id)}
        if wanted.get("object_id") == "":
            groups = [g for g in groups if g not in p_records]
        else:
            actor.require(Permission.GUEST_MANAGE)
            try:
                source = store.RecordSource.model_validate(
                    {**(own.source if own else {}), **wanted}
                )
            except ValueError:
                raise ValidationFailed(
                    "Popraw źródło gości.",
                    [Issue("guests.source", "Niepoprawne pole albo filtr.", "config")],
                ) from None
            body = catalog.GroupIn(name=own_name, kind="records", source=source)
            if own is None:
                group_id = await catalog.add_group(s, actor, records, body)
            else:
                group_id = own.id
                await catalog.change_group(s, actor, records, group_id, body)
            if group_id not in groups:
                groups.append(group_id)
    saved = await set_access(
        s,
        actor,
        subject,
        records,
        AccessIn(
            people=access["people"],
            groups=groups,
            prefill=changes.get("prefill", access["prefill"]) or {},
        ),
    )
    return {"groups": saved["groups"], "prefill": saved["prefill"]}


async def block(
    s: AsyncSession, actor: Principal, subject: Subject, guest_id: str, body: BlockIn
) -> None:
    guest = await _get(s, subject, guest_id)
    if body.active != guest.active:
        guest.active = body.active
        if not body.active:
            await store.end_sessions(s, guest.id)
            if guest.send_state == "queued":
                guest.send_state, guest.send_due_at = "", None
        await s.flush()
        _audit(s, actor, "guest.block", subject, guest.id, email=guest.email, active=body.active)


async def remove(s: AsyncSession, actor: Principal, subject: Subject, guest_id: str) -> None:
    """Sprząta wiersz kogoś, kto nie ma już dostępu."""
    guest = await _get(s, subject, guest_id)
    email = guest.email
    await store.end_sessions(s, guest.id)
    await s.delete(guest)
    await s.flush()
    _audit(s, actor, "guest.remove", subject, guest_id, email=email)


async def new_code(s: AsyncSession, actor: Principal, subject: Subject, guest_id: str) -> None:
    guest = await _get(s, subject, guest_id)
    await store.issue_code(s, guest, (await store.settings_of(s)).code_hours)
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
            "guests.inactive", "Ten gość jest zablokowany. Najpierw go odblokuj.", status_code=422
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
