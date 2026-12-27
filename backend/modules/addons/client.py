# SPDX-License-Identifier: LicenseRef-ABPM
"""Trasy dodatku dla aplikacji (``/api/ext/v1/addons/<id>/...``).

Dodatek wystawia je osobnym routerem ``router.client_api`` i bierze w nich osobę z ``host.client_actor``. Token,
zakres, uprawnienie i włączenie dodatku sprawdza platforma (A35), dopiero potem woła tu trasę. Trasy dodatku pod
``/api/x/<id>`` (sesja XBPM) są dla tokenu aplikacji nieosiągalne.

``CLIENT`` trzyma wywołanie z aplikacji na czas żądania: ``Host`` stosuje wtedy reguły kanału aplikacji, więc nie
zależy to od tego, czy dodatek o nich pamięta.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from modules.identity import Principal


@dataclass
class ClientCall:
    principal: Principal
    client_id: str
    client_name: str
    ip: str | None
    #: czy opublikowany proces (wiersz) jest dostępny w tej aplikacji („Dostępny w”, przełącznik integracji)
    process_allowed: Callable[[AsyncSession, Any], Awaitable[bool]]
    #: czy agent (wiersz) jest dostępny w tej aplikacji (przełącznik administratora i agenta)
    agent_allowed: Callable[[AsyncSession, Any], Awaitable[bool]]
    #: przebiegi procesów uruchomione w tym żądaniu (powiadomienia push)
    started: list[str] = field(default_factory=list)


CLIENT: ContextVar[ClientCall | None] = ContextVar("xbpm_addon_client", default=None)

__all__ = ["CLIENT", "ClientCall"]
