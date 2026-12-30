# SPDX-License-Identifier: LicenseRef-ABPM
"""Zależności FastAPI: bieżący użytkownik i wymagane uprawnienia.

Każdy endpoint biznesowy zależy od ``current_user`` albo ``require(...)`` — to jedyny punkt,
który zmieni się po włączeniu logowania.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.deps import db_session, get_container
from modules.identity import access, library, service, sessions
from modules.identity.models import User
from modules.identity.service import Permission, Principal

_CACHE_ATTR = "identity_stub_principal"
COOKIE = "abpm_session"
#: klucz ``scope`` z kontem, w którego imieniu system woła sam siebie (czat „Zarządzanie systemem”). ``scope``
#: buduje serwer, więc żądanie z sieci nie może go ustawić
ACTING_SCOPE = "abpm.acting_user"
#: jedyne trasy dostępne przed zmianą hasła nadanego przez administratora
_BEFORE_PASSWORD_CHANGE = ("/api/me", "/api/auth/password", "/api/auth/logout")


def session_token(request: Request) -> str | None:
    """Token sesji: nagłówek Authorization Bearer albo ciasteczko (odnośniki, pobieranie plików)."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(COOKIE)


async def current_user(request: Request, s: AsyncSession = Depends(db_session)) -> Principal:
    settings = get_container(request).settings
    if acting := request.scope.get(ACTING_SCOPE):
        user = await s.get(User, acting)
        if user is None or not user.is_active or user.must_change_password:
            raise DomainError("auth.required", "To konto nie może teraz działać.", status_code=401)
        principal_of_chat = await service.principal_for(s, user)
        request.state.user = principal_of_chat
        library.set_actor(s, principal_of_chat.user_id)
        return principal_of_chat
    if settings.auth_enabled:
        authenticated = await sessions.authenticate(s, settings, session_token(request))
        if authenticated.must_change_password and request.url.path not in _BEFORE_PASSWORD_CHANGE:
            raise DomainError(
                "auth.password_change_required",
                "Najpierw ustaw własne hasło.",
                status_code=403,
            )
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


def resource_guard(
    model: Any,
    param: str,
    kind: str,
    *,
    use: tuple[str, ...] = (),
    owner_only: tuple[str, ...] = (),
) -> Callable[..., Awaitable[None]]:
    """Zależność całego routera: każda trasa z ``{param}`` sprawdza dostęp do zasobu w jednym miejscu (nowa trasa
    jest chroniona bez dopisywania). Odczyt wymaga widoczności, zmiana własności. ``use`` to ostatnie człony tras,
    które nie są odczytem, a wystarczy im widoczność (test, wywołanie), ``owner_only`` to odczyty tylko dla właściciela.
    """

    async def _guard(request: Request, s: AsyncSession = Depends(db_session)) -> None:
        resource_id = request.path_params.get(param)
        if not resource_id:
            return  # trasy bez zasobu (także endpoint MCP z przepustką) uwierzytelniają się same
        p = await current_user(request, s)
        row = await s.get(model, resource_id)
        if row is None:
            return  # brak zasobu zgłasza sam endpoint
        tail = request.scope["route"].path.rsplit("/", 1)[-1]
        edit = tail in owner_only or (request.method != "GET" and tail not in use)
        (access.ensure_edit if edit else access.ensure_view)(p, row, kind)

    return _guard
