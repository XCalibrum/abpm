# SPDX-License-Identifier: LicenseRef-ABPM
"""Port strony publicznej z dostępem „Gość z kodem”. Implementacja (A52 przez usługę „Strona”) w ``app/guest_ports.py``.

Moduł stron nie zna gości ani usług wyzwalających: pyta tylko, kim jest osoba z daną sesją na stronie o danym id.
"""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

#: sesja gościa idzie w nagłówku, nie w ciasteczku (most je usuwa, a w ramce przeglądarki je blokują)
HEADER = "x-xbpm-guest"


class Visitor(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def email(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def record_id(self) -> str | None: ...


class PageGuests(Protocol):
    async def authenticate(self, s: AsyncSession, page_id: str, session: str) -> Visitor | None: ...

    async def can_request(self, s: AsyncSession, page_id: str) -> bool: ...

    async def request_code(self, s: AsyncSession, page_id: str, email: str, ip: str) -> None: ...

    async def login(self, s: AsyncSession, page_id: str, email: str, code: str, ip: str) -> str:
        """Wymienia kod na token sesji (albo 401/429). Robi ``commit``."""

    async def logout(self, s: AsyncSession, session: str) -> None: ...
