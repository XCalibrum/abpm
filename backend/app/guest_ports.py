# SPDX-License-Identifier: LicenseRef-ABPM
"""Porty modułu ``guests``: usługi wyzwalające z formularzem i stroną oraz poczta systemowa."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import codes
from app.core.errors import DomainError, NotFound
from app.core.outbound import HttpFactory
from app.mail_content import MailContent
from modules import guests, identity, mail, pages, triggers

#: rodzaj elementu z gośćmi: usługa wyzwalająca (formularz albo strona)
TRIGGER = "trigger"


class TriggerSubjects:
    async def owned(
        self, s: AsyncSession, p: identity.Principal, kind: str, subject_id: str
    ) -> guests.Subject:
        """Kod gościa to wejście do usługi, więc jak adres z tokenem: tylko właściciel i administrator."""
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
        try:
            svc = await triggers.get(s, subject_id)
        except NotFound:
            return None
        if kind != TRIGGER or svc.kind not in ("form", triggers.PAGE):
            return None
        if svc.kind == triggers.PAGE:
            link = await pages.publication_preview(s, str(svc.page_id))
            path = str(link["path"] or "") if link["enabled"] else ""
        else:
            token = triggers.stored_token(svc)
            path = f"/public/form/{token}" if token else ""
        return guests.Subject(kind, svc.id, svc.name, path)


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
        if cfg.app_url and letter.subject.path:
            # po „#”, więc adres i kod nie trafiają do logów serwerów po drodze
            code = codes.normalize_code(letter.code)
            link = f"{cfg.app_url}{letter.subject.path}#e={quote(letter.email)}&k={code}"
        values = {
            "nazwa": letter.name or letter.email,
            "usługa": letter.subject.name,
            "kod": letter.code,
            "link": link,
            "ważny do": self.content.when(letter.expires_at, locale),
        }
        composed = await self.content.compose(s, "guest_code", values, [locale])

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
