# SPDX-License-Identifier: LicenseRef-ABPM
"""Pierwsze uruchomienie z logowaniem: konto administratora, którym da się zalogować.

Gdy żaden administrator nie ma hasła (ani nie loguje się przez domenę), konto ``admin`` dostaje hasło
z ``ABPM_ADMIN_PASSWORD`` albo losowe hasło zapisane w pliku ``<data_dir>/initial-admin-password.txt``
(tylko dla właściciela pliku). Hasło nie trafia do dziennika. Losowe hasło jest tymczasowe: pierwsze logowanie
wymaga ustawienia własnego, a zmiana hasła konta ``admin`` usuwa plik.
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from modules import identity
from modules.identity import security, sessions

log = logging.getLogger("abpm.identity")
INITIAL_FILE = sessions.INITIAL_ADMIN_FILE


async def _admin_can_log_in(s: AsyncSession) -> bool:
    found = await s.scalar(
        select(identity.User.id)
        .join(identity.UserRole, identity.UserRole.user_id == identity.User.id)
        .where(
            identity.UserRole.role == identity.Role.ADMINISTRATOR.value,
            identity.User.is_active.is_(True),
            or_(identity.User.password_hash.is_not(None), identity.User.auth_source == "domain"),
        )
        .limit(1)
    )
    return found is not None


def _write_file(path: Path, password: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(password + "\n")


async def ensure(sessionmaker: async_sessionmaker[AsyncSession], settings: Settings) -> str | None:
    """Ustawia hasło konta ``admin``, jeśli nikt nie może się zalogować jako administrator.
    Zwraca ścieżkę pliku z hasłem (``None``, gdy nic nie zmieniono albo hasło przyszło z konfiguracji)."""
    async with sessionmaker() as s:
        if await _admin_can_log_in(s):
            return None
        # konto ``admin`` z rolą administratora
        principal = await identity.service.resolve_principal(s)
        user = await s.get(identity.User, principal.user_id)
        assert user is not None
        given = settings.admin_password.get_secret_value() if settings.admin_password else ""
        password = given or security.generate_password(user.username)
        await sessions.set_password(s, user, password)
        # losowe hasło z pliku jest tymczasowe: po pierwszym logowaniu trzeba ustawić własne (plik wtedy znika)
        user.must_change_password = not given
        await s.commit()
    if given:
        log.warning(
            "Konto admin dostało hasło z ABPM_ADMIN_PASSWORD. Zmień je po pierwszym logowaniu."
        )
        return None
    path = Path(settings.data_dir) / INITIAL_FILE
    _write_file(path, password)
    log.warning(
        "Pierwsze uruchomienie z logowaniem: hasło konta admin jest w pliku %s. "
        "Zmień je po pierwszym logowaniu i usuń plik.",
        path.resolve(),
    )
    return str(path)


async def _main() -> None:
    """``python -m app.first_admin`` (instalator): hasło z ``ABPM_ADMIN_PASSWORD``, wynik w jednej linii."""
    import app.models  # noqa: F401  — rejestruje tabele modułów
    from app.wiring import build_container

    settings = get_settings()
    c = build_container(settings)
    try:
        async with c.db.sessionmaker() as s:
            had_admin = await _admin_can_log_in(s)
        path = await ensure(c.db.sessionmaker, settings)
    finally:
        await c.close()
    print("admin:exists" if had_admin else f"admin:file:{path}" if path else "admin:set")


if __name__ == "__main__":
    asyncio.run(_main())
