# SPDX-License-Identifier: LicenseRef-ABPM
"""Zależność FastAPI dla ``/api/ext/v1``: token dostępu aplikacji zamiast sesji XBPM.

Tylko nagłówek ``Authorization: Bearer`` (bez ciasteczek, więc bez CSRF). Uprawnienia osoby liczone są przy każdym
żądaniu tak samo jak dla sesji (``principal_for``), a zakres tokenu tylko je zawęża.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError
from app.deps import db_session, get_container
from modules import settings, triggers
from modules.external_api import clients, oauth
from modules.external_api.clients import Client
from modules.identity import Principal, library, principal_for

log = logging.getLogger("abpm.ext")
#: jak często zapisywać „ostatnio użyto” zgody (bez zapisu przy każdym żądaniu)
_TOUCH = timedelta(minutes=5)


@dataclass(frozen=True)
class Caller:
    principal: Principal
    access: oauth.Access
    client: Client


async def ensure_enabled(request: Request, s: AsyncSession) -> None:
    """API wyłączone w Ustawieniach (albo wyłączone dla mostu) wygląda jak nieistniejące."""
    enabled = bool(await settings.get_value(s, settings.EXT_ENABLED))
    if enabled and getattr(request.state, "via_bridge", False):
        enabled = bool(await settings.get_value(s, settings.EXT_BRIDGE))
    if not enabled:
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)


async def web_base(request: Request, s: AsyncSession) -> str:
    """Adres XBPM w przeglądarce użytkownika (Ustawienia), a gdy pusty adres żądania."""
    configured = str(await settings.get_value(s, settings.EXT_WEB_URL)).strip().rstrip("/")
    return configured or str(request.base_url).rstrip("/")


async def api_base(request: Request, s: AsyncSession) -> str:
    """Adres, pod którym aplikacja woła API: przez most jego publiczny adres, inaczej adres żądania."""
    if getattr(request.state, "via_bridge", False):
        configured = str(await settings.get_value(s, settings.BRIDGE_URL)).strip().rstrip("/")
        public_url = configured or get_container(request).settings.bridge_public_url
        if public_url:
            return public_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def unauthorized(error: str = "invalid_token") -> DomainError:
    return DomainError(
        "ext.unauthorized",
        "Zaloguj się ponownie w aplikacji.",
        status_code=401,
        headers={"WWW-Authenticate": f'Bearer error="{error}"'},
    )


def scope(name: str) -> Callable[..., Awaitable[Caller]]:
    async def _dep(request: Request, s: AsyncSession = Depends(db_session)) -> Caller:
        await ensure_enabled(request, s)
        header = request.headers.get("authorization", "")
        if not header.lower().startswith("bearer ") or not header[7:].strip():
            raise unauthorized("invalid_request")
        try:
            access = await oauth.verify_access(s, header[7:].strip())
        except triggers.AuthRejected as exc:
            log.info("Token aplikacji odrzucony: %s", exc.reason)
            raise unauthorized() from None
        if name not in access.scopes:
            raise DomainError(
                "ext.scope",
                "Aplikacja nie ma zgody na tę operację. Zaloguj się w niej ponownie.",
                status_code=403,
                headers={"WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{name}"'},
            )
        client = clients.get(access.grant.client_id)
        if client is None:
            raise unauthorized()
        principal = await principal_for(s, access.user)
        library.set_actor(s, principal.user_id)
        request.state.user = principal
        now = utcnow()
        if access.grant.last_used_at is None or now - access.grant.last_used_at > _TOUCH:
            access.grant.last_used_at = now
            await s.commit()
        return Caller(principal, access, client)

    _dep.__name__ = f"ext_scope_{name.replace('.', '_')}"
    return _dep
