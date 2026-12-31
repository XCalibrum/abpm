# SPDX-License-Identifier: LicenseRef-ABPM
"""Porty modułu gości: czym jest element z gośćmi i jak wychodzi wiadomość. Implementacje w ``app/guest_ports.py``."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from modules.guests.store import Person, RecordSource
from modules.identity import Principal


@dataclass(frozen=True)
class Subject:
    kind: str
    id: str
    name: str
    #: ścieżka strony, na której gość się loguje (np. ``/public/form/…``), pusta gdy nie ma strony
    path: str = ""
    #: widok w aplikacji, w którym zarządza się gośćmi tego elementu
    to: str = ""


@dataclass(frozen=True)
class Letter:
    """Wiadomość z kodem do jednej osoby."""

    subject: Subject
    email: str
    name: str
    language: str
    code: str
    expires_at: datetime
    #: nic jeszcze do tej osoby nie wyszło i nie była zalogowana: wiadomość powitalna zamiast samego kodu
    first: bool = False


class Subjects(Protocol):
    async def owned(self, s: AsyncSession, p: Principal, kind: str, subject_id: str) -> Subject:
        """Element, którego gośćmi ``p`` może zarządzać, albo 404/403."""

    async def find(self, s: AsyncSession, kind: str, subject_id: str) -> Subject | None:
        """Element do wysyłki w tle (``None`` = już nie istnieje)."""


class Records(Protocol):
    """Rekordy obiektu jako goście, czytane na żywo. Zwracane są tylko rekordy spełniające filtr."""

    async def check(
        self, s: AsyncSession, p: Principal, source: RecordSource, prefill: set[str]
    ) -> None:
        """Obiekt, pola źródła i wypełniane pola oraz prawo do czytania rekordów, inaczej 403/422."""

    async def by_email(self, s: AsyncSession, source: RecordSource, email: str) -> list[Person]: ...

    async def page(
        self, s: AsyncSession, source: RecordSource, limit: int, offset: int
    ) -> tuple[list[Person], int]:
        """Strona rekordów z poprawnym adresem i liczba wszystkich pasujących rekordów."""

    async def values(
        self, s: AsyncSession, source: RecordSource, record_id: str, keys: set[str]
    ) -> dict[str, Any]:
        """Wartości wskazanych pól jednego rekordu (bez poufnych, plików i odwołań)."""


class Mailer(Protocol):
    async def ready(self, s: AsyncSession) -> bool: ...

    async def prepare(self, s: AsyncSession, letter: Letter) -> Callable[[], Awaitable[None]]:
        """Składa wiadomość. Zwrócone wywołanie wysyła ją już bez otwartej sesji bazy."""
