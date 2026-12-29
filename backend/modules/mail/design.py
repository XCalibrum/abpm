# SPDX-License-Identifier: LicenseRef-ABPM
"""Wygląd wiadomości i własne teksty, w tym samym wierszu co konto pocztowe (``config["design"]``)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError
from modules.mail.models import MailSettings
from modules.mail.service import ROW_ID, get_row
from modules.mail.templates import TEMPLATES, missing

DEFAULT_COLOR = "#2563eb"
MAX_SUBJECT = 200
MAX_BODY = 20_000
MAX_FOOTER = 5_000
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_IMAGE_ID = re.compile(r"[A-Za-z0-9-]{0,36}")


@dataclass(frozen=True)
class Design:
    #: pusty = logo firmy z Ustawień
    logo_id: str = ""
    header_id: str = ""
    color: str = DEFAULT_COLOR
    #: Markdown w języku głównym
    footer: str = ""
    #: ramka i stopka także w wiadomościach agentów (``send_email``)
    agent_frame: bool = False
    #: własny temat i treść w języku głównym, pusty napis = tekst gotowy
    templates: dict[str, dict[str, str]] = field(default_factory=dict)


def design_of(row: MailSettings | None) -> Design:
    data: dict[str, Any] = dict(row.config.get("design") or {}) if row else {}
    return Design(
        logo_id=str(data.get("logo_id", "")),
        header_id=str(data.get("header_id", "")),
        color=str(data.get("color") or DEFAULT_COLOR),
        footer=str(data.get("footer", "")),
        agent_frame=bool(data.get("agent_frame", False)),
        templates={
            key: {k: str(v) for k, v in value.items()}
            for key, value in (data.get("templates") or {}).items()
        },
    )


async def load_design(s: AsyncSession) -> Design:
    return design_of(await get_row(s))


def _invalid(reason: str) -> DomainError:
    return DomainError("mail.bad_design", reason, status_code=422)


def merge(current: Design, changes: dict[str, Any]) -> Design:
    """Zmiana częściowa po sprawdzeniu. Bez zapisu, więc służy też podglądowi niezapisanych tekstów."""
    values: dict[str, Any] = {
        k: getattr(current, k)
        for k in ("logo_id", "header_id", "color", "footer", "agent_frame", "templates")
    }
    for key in ("logo_id", "header_id"):
        if key in changes:
            if not _IMAGE_ID.fullmatch(str(changes[key])):
                raise _invalid("Nieprawidłowa grafika.")
            values[key] = str(changes[key])
    if "color" in changes:
        color = str(changes["color"]).strip() or DEFAULT_COLOR
        if not _COLOR.fullmatch(color):
            raise _invalid("Kolor podaj jako #rrggbb, np. #2563eb.")
        values["color"] = color.lower()
    if "footer" in changes:
        footer = str(changes["footer"]).strip()
        if len(footer) > MAX_FOOTER:
            raise _invalid(f"Stopka może mieć do {MAX_FOOTER} znaków.")
        values["footer"] = footer
    if "agent_frame" in changes:
        values["agent_frame"] = bool(changes["agent_frame"])
    templates = {key: dict(value) for key, value in current.templates.items()}
    for key, change in (changes.get("templates") or {}).items():
        template = TEMPLATES.get(key)
        if template is None:
            raise _invalid("Nie ma takiej wiadomości.")
        item = templates.get(key, {})
        if "subject" in change:
            subject = str(change["subject"]).strip()
            if "\r" in subject or "\n" in subject or len(subject) > MAX_SUBJECT:
                raise _invalid(f"Temat musi być w jednej linii, do {MAX_SUBJECT} znaków.")
            item["subject"] = subject
        if "body" in change:
            body = str(change["body"]).strip()
            if len(body) > MAX_BODY:
                raise _invalid(f"Treść może mieć do {MAX_BODY} znaków.")
            if body and (absent := missing(template, body)):
                names = ", ".join(f"{{{name}}}" for name in absent)
                raise _invalid(f"W treści brakuje wstawki {names}.")
            item["body"] = body
        templates[key] = {k: v for k, v in item.items() if v}
    values["templates"] = {k: v for k, v in templates.items() if v}
    return Design(**values)


async def save_design(s: AsyncSession, changes: dict[str, Any]) -> tuple[Design, list[str]]:
    row = await get_row(s)
    if row is None:
        row = MailSettings(id=ROW_ID, config={})
        s.add(row)
    before = design_of(row)
    after = merge(before, changes)
    data = {k: getattr(after, k) for k in after.__dataclass_fields__}
    row.config = {**row.config, "design": data}
    row.updated_at = utcnow()
    await s.flush()
    return after, [k for k in data if data[k] != getattr(before, k)]
