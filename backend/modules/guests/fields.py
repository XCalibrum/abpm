# SPDX-License-Identifier: LicenseRef-ABPM
"""Czyszczenie tego, co wpisuje człowiek: nazwy, języki i wklejone adresy."""

from __future__ import annotations

import re

from app.core.errors import DomainError, Issue, ValidationFailed
from modules import mail

_LANGUAGE = re.compile(r"([a-z]{2,3}([-_][A-Za-z]{2,4})?)?")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u200e\u200f\u202a-\u202e\u2066-\u2069]+")
_EMAIL_IN_LINE = re.compile(r"[^\s<>,;\"']+@[^\s<>,;\"']+")


def name(raw: str) -> str:
    return _CONTROL.sub(" ", raw).strip()[:200]


def language(raw: str) -> str:
    value = raw.strip()
    if not _LANGUAGE.fullmatch(value):
        raise ValidationFailed(
            "Popraw dane.", [Issue("guests.language", "Wybierz język z listy.", "language")]
        )
    return value


def email(raw: str) -> str:
    return mail.normalize_address(raw).lower()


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
                address = email(match.group(0) if match else part)
            except DomainError:
                bad.append(part.strip()[:200])
                continue
            rest = part[: match.start()] + part[match.end() :] if match else ""
            found.setdefault(address, name(rest.strip(" \t<>,;\"'()")))
    return list(found.items()), bad
