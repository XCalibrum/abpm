# SPDX-License-Identifier: LicenseRef-ABPM
"""Logowanie gościa kodem jednorazowym, jego sesje i wysyłka kodów.

Trasy publiczne (formularz, strona) wołają ``request_code``, ``login``, ``authenticate`` i ``logout``. Odpowiedzi nie
zdradzają, kto jest gościem. Wysyłka to kolejka w wierszu gościa: przeżywa restart i działa przy dwóch węzłach.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import codes
from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.ratelimit import RateLimiter
from modules import audit, mail
from modules.guests import store
from modules.guests.models import Guest, GuestSession
from modules.guests.ports import Letter, Mailer, Records, Subjects

log = logging.getLogger("abpm.guests")

MAX_FAILURES = 10
LOCK = timedelta(minutes=15)
SEND_EVERY = timedelta(minutes=1)
#: po nieudanej próbie czekamy tyle, a po ostatniej zostaje stan „błąd”
RETRY = (timedelta(seconds=30), timedelta(minutes=5))
#: węzeł, który przejął wysyłkę i zginął, oddaje ją po tym czasie
CLAIM = timedelta(minutes=5)
TICK_SECONDS = 10
BATCH = 20
#: prośby o kod czekające w pamięci na obsłużenie, ponad to są pomijane
MAX_PENDING = 200

BAD_LOGIN = "Adres lub kod się nie zgadza albo kod stracił ważność. Poproś o nowy kod."
TOO_MANY = "Zbyt wiele prób z tego adresu. Spróbuj za chwilę."


@dataclass(frozen=True)
class Visitor:
    """Zalogowany gość. Jego słowa nadal są obce: wiemy, kto pisze, ale nie ufamy treści."""

    id: str
    email: str
    name: str
    language: str
    record_id: str | None


def _visitor(guest: Guest) -> Visitor:
    return Visitor(guest.id, guest.email, guest.name, guest.language, guest.record_id)


class Guests:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        subjects: Subjects,
        mailer: Mailer,
        records: Records,
    ) -> None:
        self.records = records
        self.sessionmaker = sessionmaker
        self.subjects = subjects
        self.mailer = mailer
        self._login_limit = RateLimiter(limit=30, window=60.0)
        self._request_limit = RateLimiter(limit=10, window=60.0)
        self._tasks: set[asyncio.Task[None]] = set()
        self._draining = False
        self._again = False

    # --- prośba o kod -------------------------------------------------------------------------------------------

    def request_code(self, kind: str, subject_id: str, email: str, ip: str) -> None:
        """„Wyślij mi kod”. Wszystko dzieje się po odpowiedzi, więc jest ona taka sama dla każdego adresu."""
        # limit na adres i element: za mostem goście mogą mieć jeden adres, a jeden element nie blokuje innych
        if not self._request_limit.allow(f"{subject_id}:{ip}"):
            raise DomainError("guests.rate_limited", TOO_MANY, status_code=429)
        if len(self._tasks) < MAX_PENDING:
            self._spawn(self._request(kind, subject_id, email.strip().lower()[:254]))

    async def _request(self, kind: str, subject_id: str, email: str) -> None:
        async with self.sessionmaker() as s:
            if not await self.can_request(s, kind, subject_id):
                return
            try:
                guest = await self._resolve(s, kind, subject_id, email)
            except IntegrityError:  # równoległa prośba założyła ten sam wiersz i ona wyśle
                return
            if guest is None or not guest.active:
                await s.commit()
                return
            queued = await store.queue_send(s, guest.id, throttle=SEND_EVERY)
            await s.commit()
        if queued:
            self.kick()

    async def _resolve(
        self, s: AsyncSession, kind: str, subject_id: str, email: str
    ) -> Guest | None:
        """Gość o tym adresie. Rekord dodany po ustawieniu źródła dostaje wiersz przy pierwszej prośbie."""
        guest = await store.find_email(s, kind, subject_id, email)
        if guest is not None and guest.record_id is None:
            return guest
        config = await store.access_of(s, kind, subject_id)
        people = await self.records.by_email(s, config, email) if config.object_id else []
        # dwa rekordy z tym samym adresem: nie wiadomo, kto wchodzi
        if len(people) != 1:
            return None
        return (await store.adopt(s, kind, subject_id, people[0], config.code_hours))[0]

    async def valid(self, s: AsyncSession, guest: Guest) -> bool:
        """Gość z rekordu działa, dopóki rekord istnieje, pasuje do filtra i jako jedyny ma ten adres."""
        if guest.record_id is None:
            return True
        config = await store.access_of(s, guest.kind, guest.subject_id)
        if not config.object_id:
            return False
        people = await self.records.by_email(s, config, guest.email)
        return [p.record_id for p in people] == [guest.record_id]

    async def prefill(
        self, s: AsyncSession, kind: str, subject_id: str, visitor: Visitor
    ) -> dict[str, Any]:
        """``{klucz pola formularza: wartość z rekordu gościa}``, tylko pola wskazane przez właściciela."""
        config = await store.access_of(s, kind, subject_id)
        if visitor.record_id is None or not config.object_id or not config.prefill:
            return {}
        values = await self.records.values(
            s, config, visitor.record_id, set(config.prefill.values())
        )
        return {
            field: values[source]
            for field, source in config.prefill.items()
            if values.get(source) not in (None, "")
        }

    async def can_request(self, s: AsyncSession, kind: str, subject_id: str) -> bool:
        """Czy ekran logowania pokazuje „Wyślij mi kod” (poczta działa i właściciel tego nie wyłączył)."""
        config = await store.access_of(s, kind, subject_id)
        return config.code_request and await self.mailer.ready(s)

    # --- logowanie i sesje --------------------------------------------------------------------------------------

    @staticmethod
    async def _find(s: AsyncSession, kind: str, subject_id: str, email: str) -> Guest | None:
        guest: Guest | None = await s.scalar(
            select(Guest).where(
                Guest.kind == kind, Guest.subject_id == subject_id, Guest.email == email
            )
        )
        return guest

    async def login(
        self, s: AsyncSession, kind: str, subject_id: str, email: str, code: str, ip: str
    ) -> tuple[str, Visitor]:
        """Wymienia kod na sesję: ``(token, gość)``. Kod działa raz i od razu powstaje następny. Robi ``commit``.

        Każda odmowa wygląda tak samo: zły adres, zły albo zużyty kod, blokada i wyłączony gość."""
        if not self._login_limit.allow(f"{subject_id}:{ip}"):
            raise DomainError("guests.rate_limited", TOO_MANY, status_code=429)
        bad = DomainError("guests.bad_login", BAD_LOGIN, status_code=401)
        guest = await self._find(s, kind, subject_id, email.strip().lower()[:254])
        guest_id = guest.id if guest else ""
        now = utcnow()
        # próba jest najpierw liczona, dopiero potem sprawdzana: równoległe zgadywanie nie przekroczy limitu
        counted = await s.execute(
            update(Guest)
            .where(
                Guest.id == guest_id,
                Guest.active.is_(True),
                (Guest.locked_until.is_(None)) | (Guest.locked_until <= now),
                Guest.failures < MAX_FAILURES,
            )
            .values(failures=Guest.failures + 1)
        )
        if guest is None or counted.rowcount != 1:  # type: ignore[attr-defined]
            await s.commit()
            raise bad
        given = codes.normalize_code(code)
        digest = store.code_digest(guest.id, given)
        right = (
            len(given) == codes.CODE_LENGTH
            and guest.code_hash is not None
            and hmac.compare_digest(digest, guest.code_hash)
            and guest.code_expires_at is not None
            and guest.code_expires_at > now
        )
        config = await store.access_of(s, kind, subject_id)
        right = right and await self.valid(s, guest)
        if right:
            _, fresh = store.code_values(guest.id, config.code_hours, now)
            swapped = await s.execute(
                update(Guest)
                .where(Guest.id == guest.id, Guest.code_hash == digest, Guest.active.is_(True))
                .values(**fresh, failures=0, locked_until=None, last_login_at=now)
            )
            right = swapped.rowcount == 1  # type: ignore[attr-defined]
        if not right:
            await self._maybe_lock(s, guest.id, ip)
            await s.commit()
            raise bad
        token = secrets.token_urlsafe(32)
        await s.execute(
            delete(GuestSession).where(
                GuestSession.guest_id == guest.id, GuestSession.expires_at <= now
            )
        )
        s.add(
            GuestSession(
                token_hash=codes.digest(token),
                guest_id=guest.id,
                expires_at=now + timedelta(hours=config.session_hours),
            )
        )
        # prośba o kod sprzed zalogowania jest już niepotrzebna
        await s.execute(
            update(Guest)
            .where(Guest.id == guest.id, Guest.send_state == "queued")
            .values(send_state="", send_due_at=None)
        )
        send = config.send_after_login and await self.mailer.ready(s)
        if send:
            await store.queue_send(s, guest.id, throttle=None)
        self._audit(s, "guest.login", guest, ip)
        visitor = _visitor(guest)
        await s.commit()
        if send:
            self.kick()
        return token, visitor

    async def _maybe_lock(self, s: AsyncSession, guest_id: str, ip: str) -> None:
        locked = await s.execute(
            update(Guest)
            .where(Guest.id == guest_id, Guest.failures >= MAX_FAILURES)
            .values(failures=0, locked_until=utcnow() + LOCK)
        )
        if locked.rowcount == 1:  # type: ignore[attr-defined]
            guest = await s.get(Guest, guest_id)
            if guest is not None:
                self._audit(s, "guest.login_locked", guest, ip)

    @staticmethod
    def _audit(s: AsyncSession, action: str, guest: Guest, ip: str) -> None:
        audit.record(
            s,
            action=action,
            actor_type=audit.ActorType.API,
            actor_id=f"guest:{guest.id}",
            target_type="guest",
            target_id=guest.id,
            data={"subject_kind": guest.kind, "subject_id": guest.subject_id},
            ip=ip,
        )

    async def authenticate(
        self, s: AsyncSession, kind: str, subject_id: str, token: str
    ) -> Visitor | None:
        """Sprawdzane przy każdym żądaniu: wyłączony albo usunięty gość wypada od razu, a sesja z jednego elementu
        nie działa w drugim."""
        if not token:
            return None
        guest = await s.scalar(
            select(Guest)
            .join(GuestSession, GuestSession.guest_id == Guest.id)
            .where(
                GuestSession.token_hash == codes.digest(token),
                GuestSession.expires_at > utcnow(),
                Guest.active.is_(True),
                Guest.kind == kind,
                Guest.subject_id == subject_id,
            )
        )
        if guest is None or not await self.valid(s, guest):
            return None
        return _visitor(guest)

    async def logout(self, s: AsyncSession, token: str) -> None:
        await s.execute(delete(GuestSession).where(GuestSession.token_hash == codes.digest(token)))
        await s.commit()

    # --- wysyłka ------------------------------------------------------------------------------------------------

    def _spawn(self, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()) is not None:
            # sama nazwa klasy: treść wyjątku bazy albo poczty mogłaby nieść adres albo kod
            log.warning("Wysyłka kodu gościa przerwana: %s", type(exc).__name__)

    def kick(self) -> None:
        """Wysyła to, co czeka, bez czekania na zegar."""
        if self._draining:
            self._again = True
            return
        self._draining = True
        self._spawn(self._kicked())

    async def _kicked(self) -> None:
        try:
            while True:
                self._again = False
                await self.send_due()
                if not self._again:
                    return
        finally:
            self._draining = False

    async def send_due(self) -> int:
        """Wysyła wszystkie kody, którym przyszła pora. Zwraca liczbę podjętych prób."""
        done = 0
        while True:
            now = utcnow()
            async with self.sessionmaker() as s:
                ids = list(
                    await s.scalars(
                        select(Guest.id)
                        .where(Guest.send_state == "queued", Guest.send_due_at <= now)
                        .order_by(Guest.send_due_at)
                        .limit(BATCH)
                    )
                )
            if not ids:
                return done
            for guest_id in ids:
                done += await self._send_one(guest_id)

    async def _send_one(self, guest_id: str) -> int:
        now = utcnow()
        async with self.sessionmaker() as s:
            claimed = await s.execute(
                update(Guest)
                .where(Guest.id == guest_id, Guest.send_state == "queued", Guest.send_due_at <= now)
                .values(send_due_at=now + CLAIM, send_tries=Guest.send_tries + 1)
            )
            await s.commit()
            if claimed.rowcount != 1:  # type: ignore[attr-defined]
                return 0
        error, retry = "", False
        requested, tries = None, 0
        try:
            async with self.sessionmaker() as s:
                guest = await s.get(Guest, guest_id)
                if guest is None:
                    return 0
                requested, tries = guest.send_requested_at, guest.send_tries
                if not guest.active:
                    await self._finish(guest_id, requested, send_state="", send_due_at=None)
                    return 0
                subject = await self.subjects.find(s, guest.kind, guest.subject_id)
                if subject is None or not await self.valid(s, guest):
                    await self._finish(guest_id, requested, send_state="", send_due_at=None)
                    return 0
                code = store.current_code(guest)
                if code is None:
                    config = await store.access_of(s, guest.kind, guest.subject_id)
                    code = await store.issue_code(s, guest, config.code_hours)
                assert guest.code_expires_at is not None
                letter = Letter(
                    subject,
                    guest.email,
                    guest.name,
                    guest.language,
                    codes.pretty(code),
                    guest.code_expires_at,
                    first=guest.sent_at is None and guest.last_login_at is None,
                )
                deliver = await self.mailer.prepare(s, letter)
                await s.commit()
            await deliver()
        except DomainError as exc:
            error, retry = exc.message[:300], not mail.maybe_sent(exc)
        except Exception as exc:
            log.warning("Nie udało się wysłać kodu gościa %s: %s", guest_id, type(exc).__name__)
            error = "Nie udało się wysłać wiadomości."
        if not error:
            values: dict[str, Any] = {
                "send_state": "sent",
                "send_due_at": None,
                "send_error": "",
                "sent_at": utcnow(),
            }
        elif retry and 0 < tries <= len(RETRY):
            values = {"send_due_at": utcnow() + RETRY[tries - 1], "send_error": error}
        else:
            values = {"send_state": "error", "send_due_at": None, "send_error": error}
        await self._finish(guest_id, requested, **values)
        return 1

    async def _finish(self, guest_id: str, requested: Any, **values: Any) -> None:
        """Zapisuje wynik, chyba że w międzyczasie przyszła nowsza prośba albo wysyłkę odwołano."""
        same = (
            Guest.send_requested_at.is_(None)
            if requested is None
            else Guest.send_requested_at == requested
        )
        async with self.sessionmaker() as s:
            await s.execute(
                update(Guest)
                .where(Guest.id == guest_id, Guest.send_state == "queued", same)
                .values(**values)
            )
            await s.commit()

    async def loop(self) -> None:
        """Ponowienia i porządki, tylko na węźle prowadzącym pracę w tle."""
        while True:
            try:
                await self.send_due()
                async with self.sessionmaker() as s:
                    await s.execute(delete(GuestSession).where(GuestSession.expires_at <= utcnow()))
                    await s.commit()
            except Exception:
                log.exception("Praca w tle gości przerwana")
            await asyncio.sleep(TICK_SECONDS)

    async def drain(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
