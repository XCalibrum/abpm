# SPDX-License-Identifier: LicenseRef-ABPM
"""Porty modułu ``guests``: usługi wyzwalające z formularzem i stroną oraz poczta systemowa."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import codes
from app.core.errors import DomainError, NotFound
from app.core.outbound import HttpFactory
from app.mail_content import MailContent
from modules import guests, identity, mail, pages, settings, triggers

#: rodzaj elementu z gośćmi: usługa wyzwalająca (formularz albo strona)
TRIGGER = "trigger"
#: przedrostek rodzaju dla elementów dodatków: ``x.<dodatek>``
ADDON = "x."
#: ``(sesja, dodatek, element)`` -> ``{"owner_id", "name", "path", "external"}`` albo ``None``
AddonSubject = Callable[[AsyncSession, str, str], Awaitable[dict[str, Any] | None]]


class TriggerSubjects:
    def __init__(self, bridge_url: str = "") -> None:
        #: adres mostu z konfiguracji serwera, gdy w Ustawieniach pole jest puste
        self.bridge_url = bridge_url
        #: elementy dodatków, podpina je moduł ``addons`` przy starcie
        self.addon_subject: AddonSubject | None = None

    async def _addon(
        self, s: AsyncSession, kind: str, subject_id: str
    ) -> tuple[guests.Subject, str] | None:
        """Element dodatku i jego właściciel."""
        if not kind.startswith(ADDON) or self.addon_subject is None:
            return None
        found = await self.addon_subject(s, kind.removeprefix(ADDON), subject_id)
        if found is None:
            return None
        path = str(found.get("path") or "")
        if path and found.get("external"):
            path = f"{await self._public_base(s)}{path}"
        to = str(found.get("to") or f"/addons/{kind.removeprefix(ADDON)}")
        return guests.Subject(kind, subject_id, str(found["name"]), path, to), str(
            found["owner_id"]
        )

    async def _public_base(self, s: AsyncSession) -> str:
        if not await settings.get_value(s, settings.BRIDGE_ENABLED):
            return ""
        configured = str(await settings.get_value(s, settings.BRIDGE_URL)).strip().rstrip("/")
        return configured or self.bridge_url.rstrip("/")

    async def owned(
        self, s: AsyncSession, p: identity.Principal, kind: str, subject_id: str
    ) -> guests.Subject:
        """Kod gościa to wejście do usługi, więc jak adres z tokenem: tylko właściciel i administrator."""
        if kind.startswith(ADDON):
            item = await self._addon(s, kind, subject_id)
            if item is None:
                raise NotFound("element z gośćmi", subject_id)
            p.require(identity.Permission.PROCESS_MANAGE)
            if not identity.access.can_edit(p, item[1]):
                raise DomainError(
                    "guests.forbidden",
                    "Gośćmi zarządza właściciel albo administrator.",
                    status_code=403,
                )
            return item[0]
        svc = await triggers.get(s, subject_id)
        p.require(
            identity.Permission.OBJECT_MANAGE
            if svc.kind == triggers.PAGE
            else identity.Permission.TRIGGER_MANAGE
        )
        identity.access.ensure_edit(p, svc, "usługa wyzwalająca")
        subject = await self.find(s, kind, subject_id)
        if subject is None:
            raise DomainError(
                "guests.not_supported",
                "Gości mają tylko usługi z formularzem albo stroną.",
                status_code=422,
            )
        return subject

    async def find(self, s: AsyncSession, kind: str, subject_id: str) -> guests.Subject | None:
        if kind.startswith(ADDON):
            item = await self._addon(s, kind, subject_id)
            return item[0] if item else None
        try:
            svc = await triggers.get(s, subject_id)
        except NotFound:
            return None
        if kind != TRIGGER or svc.kind not in ("form", triggers.PAGE):
            return None
        if svc.kind == triggers.PAGE:
            link = await pages.publication_preview(s, str(svc.page_id))
            path = str(link["path"] or "") if link["enabled"] else ""
            if path and link["external"]:
                path = f"{await self._public_base(s)}{path}"
        else:
            token = triggers.stored_token(svc)
            path = f"/public/form/{token}" if token else ""
            # usługa dostępna z zewnątrz: link w wiadomości prowadzi przez most, gość bywa poza siecią firmy
            if path and svc.config.get("external") is True:
                path = f"{await self._public_base(s)}{path}"
        return guests.Subject(kind, svc.id, svc.name, path, f"/config/triggers/{svc.id}/guests")


class GuestSourcePort:
    """Dostęp gości dla narzędzi Budowniczego: te same prawa co na ekranie gości."""

    def __init__(self, service: guests.Guests) -> None:
        self.guests = service

    async def __call__(
        self, s: AsyncSession, p: identity.Principal, service_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        subject = await self.guests.subjects.owned(s, p, TRIGGER, service_id)
        return await guests.set_by_tool(s, p, subject, changes)


class PageGuestsPort:
    """Goście strony publicznej (port ``pages.PageGuests``): lista należy do usługi „Strona”."""

    def __init__(self, service: guests.Guests) -> None:
        self.guests = service

    async def authenticate(
        self, s: AsyncSession, page_id: str, session: str
    ) -> guests.Visitor | None:
        sid = await triggers.page_service_id(s, page_id)
        return await self.guests.authenticate(s, TRIGGER, sid, session) if sid else None

    async def can_request(self, s: AsyncSession, page_id: str) -> bool:
        sid = await triggers.page_service_id(s, page_id)
        return bool(sid) and await self.guests.can_request(s, TRIGGER, str(sid))

    async def request_code(self, s: AsyncSession, page_id: str, email: str, ip: str) -> None:
        if sid := await triggers.page_service_id(s, page_id):
            self.guests.request_code(TRIGGER, sid, email, ip)

    async def login(self, s: AsyncSession, page_id: str, email: str, code: str, ip: str) -> str:
        sid = await triggers.page_service_id(s, page_id)
        token, _ = await self.guests.login(s, TRIGGER, sid or "-", email, code, ip)
        return token

    async def logout(self, s: AsyncSession, session: str) -> None:
        await self.guests.logout(s, session)


class GuestMail:
    def __init__(self, http: HttpFactory, auth: mail.MailAuthPort, content: MailContent) -> None:
        self.http = http
        self.auth = auth
        self.content = content

    async def ready(self, s: AsyncSession) -> bool:
        return (await mail.load(s)).can_send

    async def prepare(
        self, s: AsyncSession, letter: guests.Letter
    ) -> Callable[[], Awaitable[None]]:
        cfg = await mail.load(s)
        locale = letter.language or await self.content.main_language(s)
        link = ""
        path = letter.subject.path
        base = "" if path.startswith(("http://", "https://")) else cfg.app_url
        if path and (base or path.startswith("http")):
            # po „#”, więc adres i kod nie trafiają do logów serwerów po drodze
            code = codes.normalize_code(letter.code)
            link = f"{base}{path}#e={quote(letter.email)}&k={code}"
        values = {
            "nazwa": letter.name,
            "usługa": letter.subject.name,
            "kod": letter.code,
            "link": link,
            "ważny do": self.content.when(letter.expires_at, locale),
        }
        template = "guest_welcome" if letter.first else "guest_code"
        composed = await self.content.compose(s, template, values, [locale])

        async def deliver() -> None:
            auth = None
            if cfg.credential_id:
                auth = await self.auth.resolve(cfg.credential_id, cfg.mailbox)
            await mail.send(
                cfg,
                self.http.policy,
                letter.email,
                composed.subject,
                composed.text,
                auth,
                rich=composed.rich,
            )

        return deliver
