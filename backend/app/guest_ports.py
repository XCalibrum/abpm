# SPDX-License-Identifier: LicenseRef-ABPM
"""Porty modułu ``guests``: usługi wyzwalające z formularzem i stroną oraz poczta systemowa."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import codes
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.outbound import HttpFactory
from app.mail_content import MailContent
from modules import guests, identity, mail, objects, pages, settings, triggers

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


#: rekordów o jednym adresie czytanych przed filtrem
_SAME_EMAIL = 20


class GuestRecords:
    """Rekordy obiektu jako goście (port ``guests.Records``)."""

    async def _object(self, s: AsyncSession, config: guests.RecordSource) -> Any:
        """Opublikowany obiekt z jawnym polem e-mail albo ``None`` (wtedy nikt nie wchodzi z rekordu)."""
        if not config.object_id:
            return None
        try:
            obj = await objects.get_live(s, config.object_id)
        except DomainError:
            return None
        return obj if config.email_field in _readable(obj) else None

    async def check(
        self,
        s: AsyncSession,
        p: identity.Principal,
        config: guests.RecordSource,
        prefill: set[str],
    ) -> None:
        # adresy i dane z rekordów trafiają na listę gości, więc potrzebne jest prawo do ich czytania
        p.require(identity.Permission.RECORD_VIEW)
        await objects.access.load(s, p, config.object_id)
        obj = await objects.get_live(s, config.object_id)
        readable = _readable(obj)
        wanted = {
            "email_field": [config.email_field],
            "name_field": [config.name_field] if config.name_field else [],
            "language_field": [config.language_field] if config.language_field else [],
            "prefill": list(prefill),
        }
        issues = [
            Issue("guests.field", "Wybierz jawne pole tekstowe, liczbę, datę albo wybór.", where)
            for where, keys in wanted.items()
            if any(k not in readable for k in keys)
        ]
        if issues:
            raise ValidationFailed("Popraw źródło gości.", issues)
        await objects.records.query_records(s, obj, filters=config.filters, limit=1)

    @staticmethod
    def _person(config: guests.RecordSource, record: Any) -> guests.Person | None:
        try:
            email = mail.normalize_address(str(record.data.get(config.email_field) or "")).lower()
        except DomainError:
            return None
        name = str(record.data.get(config.name_field) or "") if config.name_field else ""
        language = (
            str(record.data.get(config.language_field) or "").strip().lower()
            if config.language_field
            else ""
        )
        return guests.Person(
            email,
            " ".join(name.split())[:200],
            language if len(language) == 2 and language.isalpha() else "",
            record.id,
        )

    async def by_email(
        self, s: AsyncSession, config: guests.RecordSource, email: str
    ) -> list[guests.Person]:
        obj = await self._object(s, config)
        if obj is None or not email:
            return []
        rows, _ = await objects.records.query_records(
            s,
            obj,
            filters=[objects.Filter(field=config.email_field, op="eq", value=email)],
            limit=_SAME_EMAIL,
        )
        tree = objects.records.as_tree(config.filters)
        found = [self._person(config, r) for r in rows if objects.records.matches(tree, r.data)]
        return [p for p in found if p is not None and p.email == email]

    async def page(
        self, s: AsyncSession, config: guests.RecordSource, limit: int, offset: int
    ) -> tuple[list[guests.Person], int]:
        obj = await self._object(s, config)
        if obj is None:
            return [], 0
        rows, total = await objects.records.query_records(
            s, obj, filters=config.filters, sort="created_at", limit=limit, offset=offset
        )
        found = [self._person(config, r) for r in rows]
        return [p for p in found if p is not None], total

    async def values(
        self, s: AsyncSession, config: guests.RecordSource, record_id: str, keys: set[str]
    ) -> dict[str, Any]:
        obj = await self._object(s, config)
        if obj is None:
            return {}
        try:
            record = await objects.records.get_record(s, obj, record_id)
        except NotFound:
            return {}
        readable = _readable(obj)
        return {k: record.data.get(k) for k in keys if k in readable}


def _readable(obj: Any) -> set[str]:
    """Pola, które mogą wyjść do gościa: widoczne, niepoufne, bez plików i odwołań."""
    return {
        f["key"]
        for f in obj.fields
        if not f.get("hidden")
        and not f.get("confidential")
        and f["type"] not in ("file", "reference")
    }


class GuestSourcePort:
    """Źródło gości dla narzędzi Budowniczego: te same prawa co na ekranie gości."""

    def __init__(self, service: guests.Guests) -> None:
        self.guests = service

    async def __call__(
        self, s: AsyncSession, p: identity.Principal, service_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        subject = await self.guests.subjects.owned(s, p, TRIGGER, service_id)
        return await guests.set_source(s, p, subject, self.guests.records, changes)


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
