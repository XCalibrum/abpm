# SPDX-License-Identifier: LicenseRef-ABPM
"""Link do ustawienia hasła z e-maila i wymuszanie logowania domenowego na koncie.

Token jest losowy, jednorazowy i krótkotrwały, w bazie leży tylko jego HMAC. Na konto przypada najwyżej jeden
ważny link. W adresie token stoi po ``#``, więc nie trafia do logów serwera ani nagłówka ``Referer``.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import utcnow
from app.core.errors import DomainError
from modules.identity import idp, security, service, sessions
from modules.identity.models import PasswordToken, User

#: link wysłany przez administratora i link zamówiony samodzielnie z ekranu logowania
ADMIN_HOURS = 24
SELF_HOURS = 1
#: nie częściej niż co tyle minut wysyłamy samodzielnie zamówiony link na to samo konto
SELF_COOLDOWN_MINUTES = 5
PAGE_PATH = "/public/password"


def _digest(settings: Settings, token: str) -> str:
    return security.token_digest(f"password:{token}", settings.resolved_secret_key())


def _invalid_link() -> DomainError:
    return DomainError(
        "auth.link_invalid",
        "Link wygasł albo został już użyty. Poproś o nowy.",
        status_code=400,
    )


def ensure_can_receive(user: User) -> str:
    """Adres, na który można wysłać link; błąd, gdy konto nie może mieć hasła w XBPM."""
    if user.auth_source == idp.SOURCE_DOMAIN:
        raise DomainError(
            "auth.domain_account",
            "To konto domenowe. Hasło zmienia się w domenie.",
            status_code=400,
        )
    if not user.is_active:
        raise DomainError("identity.disabled", "Najpierw włącz to konto.", status_code=400)
    if not user.email:
        raise DomainError(
            "identity.no_email", "Najpierw uzupełnij adres e-mail konta.", status_code=400
        )
    return user.email


async def issue(s: AsyncSession, settings: Settings, user: User, hours: int) -> str:
    """Nowy link unieważnia poprzedni."""
    await sessions.forget_links(s, user.id)
    token = security.new_session_token()
    s.add(
        PasswordToken(
            token_digest=_digest(settings, token),
            user_id=user.id,
            expires_at=utcnow() + timedelta(hours=hours),
        )
    )
    await s.flush()
    return token


async def revoke(s: AsyncSession, settings: Settings, token: str) -> None:
    await s.execute(
        delete(PasswordToken).where(PasswordToken.token_digest == _digest(settings, token))
    )


async def recently_issued(s: AsyncSession, user_id: str) -> bool:
    since = utcnow() - timedelta(minutes=SELF_COOLDOWN_MINUTES)
    found = await s.scalar(
        select(PasswordToken.user_id).where(
            PasswordToken.user_id == user_id, PasswordToken.created_at > since
        )
    )
    return found is not None


async def find(s: AsyncSession, settings: Settings, token: str) -> tuple[User, PasswordToken]:
    row = await s.get(PasswordToken, _digest(settings, token))
    if row is None or row.expires_at <= utcnow():
        raise _invalid_link()
    user = await s.get(User, row.user_id)
    if user is None or not user.is_active or user.auth_source == idp.SOURCE_DOMAIN:
        raise _invalid_link()
    return user, row


async def consume(s: AsyncSession, settings: Settings, token: str, password: str) -> User:
    """Ustawia hasło i kończy sesje. Za słabe hasło nie zużywa linku (transakcja się cofa)."""
    user, row = await find(s, settings, token)
    # usunięcie przed ustawieniem: z dwóch równoległych żądań przejdzie tylko jedno
    removed = await s.execute(
        delete(PasswordToken).where(PasswordToken.token_digest == row.token_digest)
    )
    if cast("CursorResult[Any]", removed).rowcount != 1:
        raise _invalid_link()
    await sessions.set_password(s, user, password)
    await sessions.end_sessions(s, user.id)
    return user


def message(app_url: str, user: User, token: str, hours: int) -> tuple[str, str]:
    """(temat, treść). Adres aplikacji pochodzi z konfiguracji, nigdy z nagłówków żądania."""
    body = (
        f"Dzień dobry, {user.display_name}!\n\n"
        "Ustaw hasło do konta w XBPM, otwierając ten link:\n"
        f"{app_url}{PAGE_PATH}#{token}\n\n"
        f"Do logowania służy adres {user.email}.\n"
        f"Link działa tylko raz i wygasa po {hours} godz.\n\n"
        "Jeśli ta wiadomość Cię nie dotyczy, zignoruj ją. Hasło się nie zmieni.\n"
    )
    return "XBPM: ustaw hasło", body


async def set_domain_only(s: AsyncSession, user: User, enabled: bool, actor_id: str) -> None:
    """Włączone: konto loguje się wyłącznie przez domenę (hasło w XBPM znika, sesje się kończą).

    Wyłączone: konto może znowu mieć hasło w XBPM, a połączenie z domeną (``external_id``) zostaje.
    """
    if enabled == (user.auth_source == idp.SOURCE_DOMAIN):
        return
    if not enabled:
        user.auth_source = idp.SOURCE_LOCAL
        await s.flush()
        return
    domain = await idp.enabled_domain(s)
    if not domain:
        raise DomainError(
            "identity.no_domain",
            "Najpierw włącz logowanie domenowe w Ustawieniach, w zakładce Logowanie.",
            status_code=400,
        )
    if user.id == actor_id:
        raise DomainError(
            "identity.self_domain",
            "Nie możesz wymusić logowania domenowego na własnym koncie.",
            status_code=400,
        )
    await service.ensure_local_admin_remains(s, user.id)
    user.auth_source = idp.SOURCE_DOMAIN
    user.auth_domain = domain
    user.password_hash = None
    user.must_change_password = False
    user.failed_logins = 0
    user.locked_until = None
    await sessions.forget_links(s, user.id)
    await sessions.end_sessions(s, user.id)
    await s.flush()
