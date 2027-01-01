# SPDX-License-Identifier: LicenseRef-ABPM
"""Logowanie: hasła, sesje (tylko HMAC tokenu w bazie), blokada po błędnych próbach."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import maintenance
from app.core.config import Settings
from app.core.db import utcnow
from app.core.errors import DomainError
from modules.identity import security, service
from modules.identity.models import AuthSession, PasswordToken, User

BAD_LOGIN = "Nieprawidłowy login lub hasło."
#: przesunięcie końca sesji zapisujemy dopiero, gdy urosło o tyle sekund (nie przy każdym żądaniu)
IDLE_WRITE_SECONDS = 60
#: plik z losowym hasłem konta ``admin`` po pierwszym uruchomieniu (``app.first_admin``)
INITIAL_ADMIN_FILE = "initial-admin-password.txt"


def _digest(settings: Settings, token: str) -> str:
    return security.token_digest(token, settings.resolved_secret_key())


class AuthRequired(DomainError):
    status_code = 401

    def __init__(self, message: str = "Zaloguj się, aby kontynuować.") -> None:
        super().__init__("auth.required", message)


async def find_by_login(s: AsyncSession, login: str) -> User | None:
    """Login to adres e-mail albo nazwa użytkownika."""
    value = login.strip().lower()
    if "@" in value:
        by_email = await s.scalar(select(User).where(User.email == value))
        if by_email is not None:
            return by_email
    return await s.scalar(select(User).where(User.username == value))


async def login(
    s: AsyncSession, settings: Settings, username: str, password: str, *, account_factor: int = 1
) -> tuple[str, User]:
    """Zwraca token sesji i użytkownika. Błędne dane nie zdradzają, czy konto istnieje. Konto blokuje się po
    ``login_max_failures * account_factor`` błędach z dowolnych adresów (limit z jednego adresu liczy wywołujący)."""
    user = await find_by_login(s, username)
    now = utcnow()
    if user is not None and user.locked_until is not None and user.locked_until > now:
        raise DomainError(
            "auth.locked",
            f"Za dużo błędnych prób. Spróbuj za {settings.login_lock_minutes} minut.",
            status_code=429,
        )
    ok = security.verify_password(user.password_hash if user else None, password)
    if user is None or not ok or not user.is_active:
        # kont domenowych formularz lokalny nie blokuje (nie mają tu hasła)
        if user is not None and user.is_active and user.auth_source == "local":
            user.failed_logins += 1
            if user.failed_logins >= settings.login_max_failures * account_factor:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_logins = 0
            await s.flush()
        raise AuthRequired(BAD_LOGIN)
    user.failed_logins = 0
    user.locked_until = None
    return await start_session(s, settings, user), user


async def start_session(
    s: AsyncSession, settings: Settings, user: User, *, domain: bool = False
) -> str:
    token = security.new_session_token()
    s.add(
        AuthSession(
            token_digest=_digest(settings, token),
            user_id=user.id,
            expires_at=_next_expiry(settings, utcnow(), utcnow()),
            domain=domain,
        )
    )
    await s.flush()
    return token


def _next_expiry(settings: Settings, created: datetime, now: datetime) -> datetime:
    """Koniec sesji: po bezczynności (``session_idle_minutes``), najpóźniej ``session_hours`` od logowania."""
    hard = created + timedelta(hours=settings.session_hours)
    if settings.session_idle_minutes <= 0:
        return hard
    return min(hard, now + timedelta(minutes=settings.session_idle_minutes))


async def authenticate(s: AsyncSession, settings: Settings, token: str | None) -> service.Principal:
    if not token:
        raise AuthRequired()
    row = await s.get(AuthSession, _digest(settings, token))
    now = utcnow()
    if row is None or row.expires_at <= now:
        raise AuthRequired("Sesja wygasła. Zaloguj się ponownie.")
    later = _next_expiry(settings, row.created_at, now)
    # zapis najwyżej raz na minutę, a w przerwie na przeniesienie bazy wcale
    if (later - row.expires_at).total_seconds() > IDLE_WRITE_SECONDS and not maintenance.frozen():
        row.expires_at = later
        await s.commit()
    user = await s.get(User, row.user_id)
    if user is None or not user.is_active:
        raise AuthRequired("Konto jest nieaktywne.")
    principal = await service.principal_for(s, user)
    return replace(principal, must_change_password=False) if row.domain else principal


async def logout(s: AsyncSession, settings: Settings, token: str | None) -> None:
    if token:
        await s.execute(
            delete(AuthSession).where(AuthSession.token_digest == _digest(settings, token))
        )


async def end_sessions(s: AsyncSession, user_id: str) -> None:
    """Zmiana uprawnień, blokada i reset hasła kończą sesje użytkownika."""
    await s.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


async def set_password(s: AsyncSession, user: User, password: str) -> None:
    if user.auth_source == "domain":
        raise DomainError(
            "auth.domain_account",
            "To konto domenowe. Hasło zmienia się w domenie.",
            status_code=400,
        )
    problems = security.password_problems(password, user.username)
    if problems:
        raise DomainError("auth.weak_password", " ".join(problems), status_code=422)
    user.password_hash = security.hash_password(password)
    user.must_change_password = False
    user.failed_logins = 0
    user.locked_until = None
    await forget_links(s, user.id)
    await s.flush()


async def forget_links(s: AsyncSession, user_id: str) -> None:
    """Unieważnia wysłane linki do ustawienia hasła."""
    await s.execute(delete(PasswordToken).where(PasswordToken.user_id == user_id))


async def change_password(
    s: AsyncSession, user: User, current: str, new: str, keep_token: str | None, settings: Settings
) -> None:
    if user.auth_source == "local" and not security.verify_password(user.password_hash, current):
        raise DomainError("auth.bad_password", "Obecne hasło jest nieprawidłowe.", status_code=400)
    if user.must_change_password and new == current:
        raise DomainError(
            "auth.same_password", "Nowe hasło musi być inne niż dotychczasowe.", status_code=422
        )
    await set_password(s, user, new)
    if user.username == "admin":  # hasło z pliku pierwszego uruchomienia już nie działa
        await asyncio.to_thread(Path(settings.data_dir, INITIAL_ADMIN_FILE).unlink, missing_ok=True)
    # inne sesje kończymy, bieżąca zostaje
    await s.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.token_digest != (_digest(settings, keep_token) if keep_token else ""),
        )
    )


async def reset_password(s: AsyncSession, user: User) -> str:
    password = security.generate_password(user.username)
    await set_password(s, user, password)
    user.must_change_password = True
    await end_sessions(s, user.id)
    return password
