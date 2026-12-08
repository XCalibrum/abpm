# SPDX-License-Identifier: LicenseRef-ABPM
"""Zależności FastAPI: bieżący użytkownik i wymagane uprawnienia.

Każdy endpoint biznesowy zależy od ``current_user`` albo ``require(...)`` — to jedyny punkt,
który zmieni się po włączeniu logowania.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from modules.identity import library, service, sessions
from modules.identity.service import Permission, Principal

_CACHE_ATTR = "identity_stub_principal"
COOKIE = "abpm_session"


def session_token(request: Request) -> str | None:
    """Token sesji: nagłówek Authorization Bearer albo ciasteczko (odnośniki, pobieranie plików)."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(COOKIE)


async def current_user(request: Request, s: AsyncSession = Depends(db_session)) -> Principal:
    settings = get_container(request).settings
    if settings.auth_enabled:
        authenticated = await sessions.authenticate(s, settings, session_token(request))
        request.state.user = authenticated
        library.set_actor(s, authenticated.user_id)
        return authenticated
    principal: Principal | None = getattr(request.app.state, _CACHE_ATTR, None)
    if principal is None:
        principal = await service.resolve_principal(s)
        await s.commit()
        setattr(request.app.state, _CACHE_ATTR, principal)
    library.set_actor(s, principal.user_id)
    request.state.user = principal  # szczegóły techniczne błędów (app.core.errors)
    return principal


def require(permission: Permission) -> Callable[..., Awaitable[Principal]]:
    async def _dep(principal: Principal = Depends(current_user)) -> Principal:
        principal.require(permission)
        return principal

    _dep.__name__ = f"require_{permission.value.replace('.', '_')}"
    return _dep
